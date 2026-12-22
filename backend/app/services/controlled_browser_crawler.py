"""Playwright crawler restricted to the built-in local fixture."""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Callable, Sequence
from hashlib import sha256
from typing import Any
from urllib.parse import urljoin, urlsplit

from app.core.exceptions import AppError
from app.core.sanitization import sanitize_string

FIXTURE_BASE_URL = "http://controlled-fixture:8081"
FIXTURE_HOST = "controlled-fixture"
FIXTURE_PORT = 8081
FIXTURE_PATHS = frozenset({"/web/config", "/api/openapi.json"})
MAX_CRAWL_PAGES = 2
MAX_CRAWL_REQUESTS = 2
MAX_PAGE_BYTES = 64 * 1024
MAX_CRAWL_SECONDS = 20.0
PAGE_TIMEOUT_MS = 2_000
BROWSER_LAUNCH_TIMEOUT_MS = 12_000


class BrowserCrawlError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class BrowserCrawlCancelled(BrowserCrawlError):
    def __init__(self) -> None:
        super().__init__("cancelled", "Controlled-local browser crawling was cancelled.")


Resolver = Callable[[str], Sequence[str]]


def _resolve_fixture(hostname: str) -> tuple[str, ...]:
    records = socket.getaddrinfo(hostname, FIXTURE_PORT, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(record[4][0] for record in records))


def _validated_private_addresses(addresses: Sequence[str]) -> tuple[str, ...]:
    if not addresses or len(addresses) > 16:
        raise BrowserCrawlError(
            "destination_rejected", "Fixture DNS returned no addresses or exceeded its limit."
        )
    validated: list[str] = []
    for address in addresses:
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError as exc:
            raise BrowserCrawlError(
                "destination_rejected", "Fixture DNS returned an invalid address."
            ) from exc
        if (
            parsed.is_global
            or parsed.is_link_local
            or parsed.is_multicast
            or parsed.is_unspecified
            or parsed.is_reserved
        ):
            raise BrowserCrawlError(
                "destination_rejected",
                "The controlled fixture must resolve only to private addresses.",
            )
        canonical = str(parsed)
        if canonical not in validated:
            validated.append(canonical)
    if not validated:
        raise BrowserCrawlError("destination_rejected", "Fixture DNS returned no addresses.")
    return tuple(validated)


def _fixture_path(url: str) -> str:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise BrowserCrawlError(
            "scope_authorization_denied", "Browser navigation is outside the fixed fixture scope."
        ) from exc
    if (
        parsed.scheme.casefold() != "http"
        or parsed.hostname != FIXTURE_HOST
        or port != FIXTURE_PORT
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in FIXTURE_PATHS
    ):
        raise BrowserCrawlError(
            "scope_authorization_denied", "Browser navigation is outside the fixed fixture scope."
        )
    return parsed.path


def _allowed_link(base_url: str, href: str) -> tuple[str, str] | None:
    try:
        candidate = urljoin(base_url, href)
        path = _fixture_path(candidate)
    except (BrowserCrawlError, ValueError):
        return None
    return candidate, path


class PlaywrightFixtureCrawler:
    """Fetch at most two same-origin fixture documents without executing site scripts."""

    def __init__(
        self,
        *,
        resolver: Resolver = _resolve_fixture,
        playwright_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._resolver = resolver
        self._playwright_factory = playwright_factory

    def execute(
        self,
        *,
        validate_scope: Callable[[str], None],
        is_cancelled: Callable[[], bool],
    ) -> dict[str, object]:
        try:
            return self._execute(validate_scope=validate_scope, is_cancelled=is_cancelled)
        except (AppError, BrowserCrawlError):
            raise
        except Exception as exc:
            raise BrowserCrawlError(
                "browser_execution_failed", "The controlled browser could not complete its crawl."
            ) from exc

    def _execute(
        self,
        *,
        validate_scope: Callable[[str], None],
        is_cancelled: Callable[[], bool],
    ) -> dict[str, object]:
        if is_cancelled():
            raise BrowserCrawlCancelled()
        try:
            initial_addresses = _validated_private_addresses(self._resolver(FIXTURE_HOST))
        except BrowserCrawlError:
            raise
        except OSError as exc:
            raise BrowserCrawlError(
                "dns_resolution_failed", "The controlled fixture hostname could not be resolved."
            ) from exc

        if self._playwright_factory is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as exc:
                raise BrowserCrawlError(
                    "browser_unavailable", "The controlled browser runtime is unavailable."
                ) from exc
            playwright_factory = sync_playwright
        else:
            playwright_factory = self._playwright_factory

        started = time.monotonic()
        visited: set[str] = set()
        pending: list[tuple[str, int]] = [(f"{FIXTURE_BASE_URL}/web/config", 0)]
        pages: list[dict[str, object]] = []
        observations: list[dict[str, object]] = []
        request_count = 0
        blocked_error: list[Exception] = []
        document_requests = 0
        expected_path: str | None = None

        with playwright_factory() as playwright:
            browser = playwright.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-background-networking",
                    "--disable-component-update",
                    "--disable-default-apps",
                    "--disable-extensions",
                    "--disable-sync",
                    "--no-proxy-server",
                    "--no-first-run",
                ],
                timeout=BROWSER_LAUNCH_TIMEOUT_MS,
            )
            try:
                context = browser.new_context(
                    java_script_enabled=False,
                    service_workers="block",
                    accept_downloads=False,
                    ignore_https_errors=False,
                )
                page = context.new_page()
                page.set_default_navigation_timeout(PAGE_TIMEOUT_MS)

                def guard_request(route: Any) -> None:
                    nonlocal document_requests
                    request = route.request
                    if request.resource_type != "document":
                        route.abort()
                        return
                    if request.redirected_from is not None:
                        blocked_error.append(
                            BrowserCrawlError(
                                "redirect_rejected",
                                "Redirects are not followed by the controlled browser.",
                            )
                        )
                        route.abort()
                        return
                    try:
                        request_path = _fixture_path(request.url)
                        if request_path != expected_path:
                            raise BrowserCrawlError(
                                "redirect_rejected",
                                "Unrequested browser navigations are not followed.",
                            )
                        if request.method != "GET":
                            raise BrowserCrawlError(
                                "method_rejected", "Only browser GET navigation is allowed."
                            )
                        if is_cancelled():
                            raise BrowserCrawlCancelled()
                        document_requests += 1
                        if document_requests > MAX_CRAWL_REQUESTS:
                            raise BrowserCrawlError(
                                "request_budget_exceeded",
                                "The controlled browser request budget was exceeded.",
                            )
                    except Exception as exc:
                        blocked_error.append(exc)
                        route.abort()
                        return
                    route.continue_()

                page.route("**/*", guard_request)

                def check_dns() -> None:
                    try:
                        current = _validated_private_addresses(self._resolver(FIXTURE_HOST))
                    except BrowserCrawlError:
                        raise
                    except OSError as exc:
                        raise BrowserCrawlError(
                            "dns_resolution_failed",
                            "The controlled fixture hostname could not be resolved.",
                        ) from exc
                    if current != initial_addresses:
                        raise BrowserCrawlError(
                            "destination_rejected",
                            "The controlled fixture DNS answer changed during the crawl.",
                        )

                while pending and len(pages) < MAX_CRAWL_PAGES:
                    if is_cancelled():
                        raise BrowserCrawlCancelled()
                    if time.monotonic() - started >= MAX_CRAWL_SECONDS:
                        raise BrowserCrawlError(
                            "execution_deadline_exceeded",
                            "The controlled browser crawl exceeded its time budget.",
                        )
                    url, depth = pending.pop(0)
                    path = _fixture_path(url)
                    if path in visited:
                        continue
                    check_dns()
                    validate_scope(path)
                    expected_path = path
                    try:
                        response = page.goto(url, wait_until="domcontentloaded")
                    except Exception as exc:
                        expected_path = None
                        if blocked_error:
                            raise blocked_error[-1] from exc
                        raise BrowserCrawlError(
                            "browser_navigation_failed",
                            "The controlled fixture page could not be loaded.",
                        ) from exc
                    expected_path = None
                    if blocked_error:
                        raise blocked_error[-1]
                    if response is None or response.status != 200:
                        raise BrowserCrawlError(
                            "fixture_response_invalid",
                            "The controlled fixture returned an unexpected browser response.",
                        )
                    content_length = response.headers.get("content-length")
                    if content_length is not None:
                        try:
                            declared_size = int(content_length)
                        except ValueError as exc:
                            raise BrowserCrawlError(
                                "fixture_response_invalid",
                                "The controlled fixture returned invalid size metadata.",
                            ) from exc
                        if declared_size < 0 or declared_size > MAX_PAGE_BYTES:
                            raise BrowserCrawlError(
                                "response_too_large",
                                "The controlled fixture browser response exceeded its limit.",
                            )
                    body = response.body()
                    if len(body) > MAX_PAGE_BYTES:
                        raise BrowserCrawlError(
                            "response_too_large",
                            "The controlled fixture browser response exceeded its limit.",
                        )
                    title = sanitize_string(page.title(), max_length=120).strip()
                    visited.add(path)
                    pages.append({"path": path, "title": title or None, "status": response.status})
                    digest = sha256(path.encode("utf-8")).hexdigest()[:20]
                    observations.append(
                        {
                            "source_record_id": f"browser-page-{digest}",
                            "title": f"Controlled-local browser inventory: {path}",
                            "description": (
                                "Informational inventory from the built-in local fixture; "
                                "this is not a vulnerability finding."
                            ),
                            "severity": "info",
                            "category": "security_configuration",
                            "affected_component": path,
                            "confidence": "tentative",
                            "confidence_basis": "Visited by the bounded local-fixture browser.",
                            "evidence_reference": f"controlled-browser-{digest}",
                            "evidence_description": (
                                f"The controlled browser received HTTP 200 for {path}."
                            ),
                            "remediation_guidance": (
                                "No remediation is implied by this fixture-only inventory record."
                            ),
                        }
                    )
                    request_count += 1
                    if depth == 0:
                        try:
                            links = page.locator("a[href]").evaluate_all(
                                "(elements) => elements.map("
                                "(element) => element.getAttribute('href'))"
                            )
                        except Exception:
                            links = []
                        for href in links[:MAX_CRAWL_PAGES]:
                            if not isinstance(href, str):
                                continue
                            allowed = _allowed_link(url, href)
                            if allowed is not None and allowed[1] not in visited:
                                pending.append((allowed[0], depth + 1))
                context.close()
            finally:
                browser.close()

        return {
            "provenance": "controlled_local_fixture",
            "start_path": "/web/config",
            "pages": pages,
            "request_count": request_count,
            "page_limit": MAX_CRAWL_PAGES,
            "request_limit": MAX_CRAWL_REQUESTS,
            "depth_limit": 1,
            "redirects_followed": 0,
            "external_links_followed": 0,
            "observations": observations,
        }
