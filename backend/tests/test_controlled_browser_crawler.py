"""Safety checks for the fixed-fixture Playwright crawler."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import AppError
from app.fixtures.controlled_app import app as controlled_fixture_app
from app.services.assessment_adapters import (
    LOCAL_FIXTURE_ID,
    LOCAL_FIXTURE_PATHS,
    ControlledLocalAdapter,
)
from app.services.controlled_browser_crawler import (
    BROWSER_LAUNCH_TIMEOUT_MS,
    MAX_CRAWL_SECONDS,
    PAGE_TIMEOUT_MS,
    BrowserCrawlError,
    PlaywrightFixtureCrawler,
)


class _Request:
    resource_type = "document"
    method = "GET"

    def __init__(self, url: str, *, redirected_from: object | None = None) -> None:
        self.url = url
        self.redirected_from = redirected_from


class _Route:
    def __init__(self, request: _Request) -> None:
        self.request = request
        self.aborted = False
        self.continued = False

    def abort(self) -> None:
        self.aborted = True

    def continue_(self) -> None:
        self.continued = True


class _Response:
    status = 200

    def __init__(self, body: bytes = b"fixture", *, headers: dict[str, str] | None = None) -> None:
        self._body = body
        self.headers = headers or {"content-length": str(len(body))}

    def body(self) -> bytes:
        return self._body


class _Locator:
    def __init__(self, page: _Page) -> None:
        self.page = page

    def evaluate_all(self, _script: str) -> list[str]:
        if urlsplit(self.page.url).path == "/web/config":
            return ["/api/openapi.json", "https://external.invalid/not-followed"]
        return []


class _Page:
    def __init__(
        self,
        *,
        redirect: bool = False,
        unexpected_document: bool = False,
        response: _Response | None = None,
    ) -> None:
        self._handler: Callable[[_Route], None] | None = None
        self.redirect = redirect
        self.unexpected_document = unexpected_document
        self.response = response or _Response()
        self.url = ""

    def set_default_navigation_timeout(self, _timeout_ms: int) -> None:
        return None

    def route(self, _pattern: str, handler: Callable[[_Route], None]) -> None:
        self._handler = handler

    def goto(self, url: str, *, wait_until: str) -> _Response:
        assert wait_until == "domcontentloaded"
        self.url = url
        assert self._handler is not None
        request_url = (
            "http://controlled-fixture:8081/api/openapi.json"
            if self.unexpected_document
            else url
        )
        route = _Route(
            _Request(request_url, redirected_from=object() if self.redirect else None)
        )
        self._handler(route)
        if route.aborted:
            raise RuntimeError("request was blocked")
        assert route.continued
        return self.response

    def title(self) -> str:
        return "Fixture token=secret-value"

    def locator(self, _selector: str) -> _Locator:
        return _Locator(self)


class _Context:
    def __init__(self, page: _Page) -> None:
        self.page = page

    def new_page(self) -> _Page:
        return self.page

    def close(self) -> None:
        return None


class _Browser:
    def __init__(self, page: _Page) -> None:
        self.context = _Context(page)

    def new_context(self, **kwargs: object) -> _Context:
        assert kwargs["java_script_enabled"] is False
        assert kwargs["service_workers"] == "block"
        assert kwargs["accept_downloads"] is False
        return self.context

    def close(self) -> None:
        return None


class _Playwright:
    def __init__(self, page: _Page) -> None:
        self.chromium = self
        self.browser = _Browser(page)

    def __enter__(self) -> _Playwright:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def launch(self, *, headless: bool, args: list[str], timeout: int) -> _Browser:
        assert headless is True
        assert "--no-sandbox" in args
        assert timeout == BROWSER_LAUNCH_TIMEOUT_MS
        return self.browser


def _crawler(page: _Page, *, resolver: Callable[[str], tuple[str, ...]] | None = None):
    return PlaywrightFixtureCrawler(
        resolver=resolver or (lambda _host: ("172.18.0.4",)),
        playwright_factory=lambda: _Playwright(page),
    )


def test_controlled_fixture_exposes_only_its_local_crawl_link() -> None:
    with TestClient(controlled_fixture_app) as client:
        response = client.get("/web/config")
        assert response.status_code == 200
        assert 'href="/api/openapi.json"' in response.text


def test_browser_crawl_execution_bounds_remain_small() -> None:
    assert 0 < MAX_CRAWL_SECONDS <= 20.0
    assert 0 < PAGE_TIMEOUT_MS <= 2_000


def test_browser_crawler_follows_one_allowlisted_fixture_link_and_sanitizes_inventory() -> None:
    page = _Page()
    crawler = _crawler(page)
    validated_paths: list[str] = []

    result = crawler.execute(
        validate_scope=validated_paths.append,
        is_cancelled=lambda: False,
    )

    assert validated_paths == ["/web/config", "/api/openapi.json"]
    assert [item["path"] for item in result["pages"]] == [
        "/web/config",
        "/api/openapi.json",
    ]
    assert result["request_count"] == 2
    assert result["redirects_followed"] == 0
    assert result["external_links_followed"] == 0
    assert "secret-value" not in str(result)
    assert "[REDACTED]" in str(result)
    assert len(result["observations"]) == 2


def test_browser_crawler_rejects_redirects_and_public_dns() -> None:
    cancelled_crawler = _crawler(_Page())
    with pytest.raises(BrowserCrawlError, match="was cancelled"):
        cancelled_crawler.execute(
            validate_scope=lambda _path: None,
            is_cancelled=lambda: True,
        )

    redirect_crawler = _crawler(_Page(redirect=True))
    with pytest.raises(BrowserCrawlError, match="Redirects are not followed"):
        redirect_crawler.execute(validate_scope=lambda _path: None, is_cancelled=lambda: False)

    auto_navigation_crawler = _crawler(_Page(unexpected_document=True))
    with pytest.raises(BrowserCrawlError, match="Unrequested browser navigations"):
        auto_navigation_crawler.execute(
            validate_scope=lambda _path: None,
            is_cancelled=lambda: False,
        )

    public_dns_crawler = _crawler(
        _Page(),
        resolver=lambda _host: ("8.8.8.8",),
    )
    with pytest.raises(BrowserCrawlError, match="private addresses"):
        public_dns_crawler.execute(validate_scope=lambda _path: None, is_cancelled=lambda: False)


def test_browser_crawler_enforces_scope_dns_stability_and_response_budget() -> None:
    crawler = _crawler(_Page())

    def deny_scope(_path: str) -> None:
        raise AppError(
            code="scope_authorization_denied",
            message="Fixture path excluded by policy.",
            status_code=403,
        )

    with pytest.raises(AppError, match="excluded by policy"):
        crawler.execute(validate_scope=deny_scope, is_cancelled=lambda: False)

    answers = iter((("172.18.0.4",), ("172.18.0.4",), ("172.18.0.5",)))
    rebound_dns = _crawler(_Page(), resolver=lambda _host: next(answers))
    with pytest.raises(BrowserCrawlError, match="DNS answer changed"):
        rebound_dns.execute(validate_scope=lambda _path: None, is_cancelled=lambda: False)

    large_page = _Page(response=_Response(headers={"content-length": "65537"}))
    with pytest.raises(BrowserCrawlError, match="exceeded its limit"):
        _crawler(large_page).execute(
            validate_scope=lambda _path: None,
            is_cancelled=lambda: False,
        )


def test_controlled_adapter_applies_one_request_per_second_across_http_and_browser() -> None:
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Fixture", "version": "1"},
        "paths": {"/health": {"get": {"responses": {"200": {"description": "ok"}}}}},
    }

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/web/config":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                content=b"<html><title>Fixture</title></html>",
                request=request,
            )
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=json.dumps(document).encode(),
            request=request,
        )

    class FixtureCrawler:
        def execute(self, *, validate_scope, is_cancelled):
            assert not is_cancelled()
            for path in LOCAL_FIXTURE_PATHS:
                validate_scope(path)
            return {
                "request_count": 2,
                "observations": [],
                "pages": [{"path": path, "status": 200} for path in LOCAL_FIXTURE_PATHS],
            }

    request_times: list[float] = []
    adapter = ControlledLocalAdapter(
        transport=httpx.MockTransport(respond),
        browser_crawler=FixtureCrawler(),
    )
    result = adapter.execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=lambda _path: request_times.append(time.monotonic()),
        is_cancelled=lambda: False,
    )

    assert len(request_times) == 4
    assert all(
        later - earlier >= 0.99
        for earlier, later in zip(request_times, request_times[1:], strict=False)
    )
    assert result["request_count"] == 4
