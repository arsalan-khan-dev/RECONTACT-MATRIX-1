"""Reusable, target-independent bounded HTTP/HTTPS execution engine."""

from __future__ import annotations

import ipaddress
import re
import socket
import ssl
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpcore
import httpx

from app.core.exceptions import AppError
from app.core.hostnames import normalize_exact_hostname
from app.services.assessment_adapters import AdapterCancelled, AdapterExecutionError

__all__ = [
    "DEFAULT_ALLOWED_METHODS",
    "MAX_REQUEST_TIMEOUT_SECONDS",
    "MAX_RESPONSE_BYTES_LIMIT",
    "MIN_REQUEST_INTERVAL_SECONDS",
    "HttpExecutionPolicy",
    "HttpExecutionResult",
    "HttpRequestRecord",
    "HttpResponseData",
    "UniversalHttpEngine",
]

DEFAULT_ALLOWED_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
MAX_REQUEST_TIMEOUT_SECONDS = 5.0
MAX_RESPONSE_BYTES_LIMIT = 64 * 1024
MIN_REQUEST_INTERVAL_SECONDS = 0.2
MAX_DNS_ADDRESSES = 16
_LAB_HOST_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_LINK_LOCAL_V4 = ipaddress.ip_network("169.254.0.0/16")


class ScopeCallback(Protocol):
    def __call__(self, url: str, method: str) -> None: ...


class HostnameResolver(Protocol):
    def __call__(self, hostname: str, port: int) -> Sequence[str]: ...


def _default_resolver(hostname: str, port: int) -> Sequence[str]:
    records = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(record[4][0] for record in records))


def normalize_target_hostname(hostname: str, *, allow_single_label_lab: bool = False) -> str:
    """Normalize a DNS hostname, optionally allowing single-label Docker/lab names."""
    try:
        return normalize_exact_hostname(hostname)
    except ValueError:
        if not allow_single_label_lab:
            raise
    cleaned = hostname.strip().lower()
    if (
        not cleaned
        or len(cleaned) > 253
        or any(ch.isspace() for ch in cleaned)
        or any(ch in cleaned for ch in (":", "/", "\\", "*", "@", "%", "?", "#"))
    ):
        raise ValueError("Invalid lab hostname.")
    labels = cleaned.split(".")
    if any(not _LAB_HOST_LABEL.fullmatch(label) for label in labels):
        raise ValueError("Invalid lab hostname labels.")
    return cleaned


def _validate_ip_address(address: str, *, allow_private_lab: bool) -> str:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError as exc:
        raise AdapterExecutionError("destination_rejected", "DNS returned an invalid IP.") from exc

    # Always reject link-local/metadata (169.254.0.0/16, fe80::/10), multicast, unspecified.
    if (
        parsed.is_link_local
        or parsed.is_multicast
        or parsed.is_unspecified
        or (isinstance(parsed, ipaddress.IPv4Address) and parsed in _LINK_LOCAL_V4)
    ):
        raise AdapterExecutionError(
            "destination_rejected",
            "Link-local, metadata, multicast, or unspecified IP addresses are forbidden.",
        )

    if allow_private_lab:
        if not (parsed.is_global or parsed.is_private or parsed.is_loopback):
            raise AdapterExecutionError(
                "destination_rejected",
                "IP address is not permitted for private lab targets.",
            )
    elif not parsed.is_global:
        raise AdapterExecutionError(
            "destination_rejected",
            "Only globally routable public IP addresses are allowed.",
        )

    return str(parsed)


@dataclass(frozen=True)
class HttpExecutionPolicy:
    """Bounded execution policy for live HTTP/HTTPS requests."""

    allowed_hostname: str
    allowed_port: int
    allowed_scheme: str = "https"
    allowed_path_prefixes: tuple[str, ...] = ("/",)
    excluded_paths: tuple[str, ...] = ()
    allowed_methods: frozenset[str] = DEFAULT_ALLOWED_METHODS
    allow_private_lab_hosts: bool = False
    allowed_lab_identifiers: frozenset[str] = frozenset()
    max_requests: int = 20
    max_requests_per_sec: float = 2.0
    request_timeout_seconds: float = MAX_REQUEST_TIMEOUT_SECONDS
    max_response_bytes: int = MAX_RESPONSE_BYTES_LIMIT
    follow_redirects: bool = False
    max_redirects: int = 0
    user_agent: str = "ReconTact-Authorized-Live/1.0"

    def __post_init__(self) -> None:
        scheme = self.allowed_scheme.lower()
        if scheme not in {"http", "https"}:
            raise ValueError("allowed_scheme must be 'http' or 'https'.")
        if not (1 <= self.allowed_port <= 65535):
            raise ValueError("allowed_port must be between 1 and 65535.")
        if self.follow_redirects or self.max_redirects != 0:
            raise ValueError(
                "Redirects must remain disabled (follow_redirects=False, max_redirects=0)."
            )
        if not (0 < self.request_timeout_seconds <= MAX_REQUEST_TIMEOUT_SECONDS):
            raise ValueError(
                f"request_timeout_seconds must be > 0 and <= {MAX_REQUEST_TIMEOUT_SECONDS}."
            )
        if not (0 < self.max_response_bytes <= MAX_RESPONSE_BYTES_LIMIT):
            raise ValueError(
                f"max_response_bytes must be > 0 and <= {MAX_RESPONSE_BYTES_LIMIT}."
            )
        if self.max_requests < 1:
            raise ValueError("max_requests must be >= 1.")
        if self.max_requests_per_sec <= 0:
            raise ValueError("max_requests_per_sec must be > 0.")

        normalized_host = normalize_target_hostname(
            self.allowed_hostname,
            allow_single_label_lab=self.allow_private_lab_hosts,
        )
        normalized_lab_ids = frozenset(
            item.strip().lower() for item in self.allowed_lab_identifiers if item.strip()
        )
        normalized_methods = frozenset(m.strip().upper() for m in self.allowed_methods if m.strip())
        object.__setattr__(self, "allowed_scheme", scheme)
        object.__setattr__(self, "allowed_hostname", normalized_host)
        object.__setattr__(self, "allowed_lab_identifiers", normalized_lab_ids)
        object.__setattr__(self, "allowed_methods", normalized_methods)

    @property
    def host_port_identifier(self) -> str:
        return f"{self.allowed_hostname}:{self.allowed_port}"

    @property
    def is_approved_lab_target(self) -> bool:
        return (
            self.allow_private_lab_hosts
            and self.host_port_identifier in self.allowed_lab_identifiers
        )

    @property
    def min_request_interval_seconds(self) -> float:
        return max(MIN_REQUEST_INTERVAL_SECONDS, 1.0 / self.max_requests_per_sec)

    @property
    def base_url(self) -> str:
        default_port = 443 if self.allowed_scheme == "https" else 80
        if self.allowed_port == default_port:
            return f"{self.allowed_scheme}://{self.allowed_hostname}"
        return f"{self.allowed_scheme}://{self.allowed_hostname}:{self.allowed_port}"


@dataclass(frozen=True)
class HttpRequestRecord:
    """Audit record for a single attempted, executed, or skipped HTTP request."""

    method: str
    url: str
    status_code: int | None
    outcome: str
    reason: str | None
    elapsed_ms: float
    bytes_read: int
    provenance: str = "live_observed"

    def as_dict(self) -> dict[str, object]:
        return {
            "method": self.method,
            "url": self.url,
            "status_code": self.status_code,
            "outcome": self.outcome,
            "reason": self.reason,
            "elapsed_ms": round(self.elapsed_ms, 2),
            "bytes_read": self.bytes_read,
            "provenance": self.provenance,
        }


@dataclass(frozen=True)
class HttpResponseData:
    """Bounded HTTP response data returned by UniversalHttpEngine."""

    method: str
    url: str
    status_code: int
    headers: tuple[tuple[str, str], ...]
    body: bytes
    elapsed_ms: float
    bytes_read: int
    tls_info: dict[str, object] | None = None

    def header(self, name: str) -> str | None:
        target = name.casefold()
        for key, value in self.headers:
            if key.casefold() == target:
                return value
        return None

    def header_list(self, name: str) -> list[str]:
        target = name.casefold()
        return [value for key, value in self.headers if key.casefold() == target]

    def text(self, encoding: str = "utf-8") -> str:
        return self.body.decode(encoding, errors="replace")


@dataclass
class HttpExecutionResult:
    """Aggregated counters, request audit log, and responses for an engine run."""

    actual_requests_made: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    skipped_requests: int = 0
    requests_executed: list[HttpRequestRecord] = field(default_factory=list)
    responses: dict[tuple[str, str], HttpResponseData] = field(default_factory=dict)

    def summary(self) -> dict[str, object]:
        return {
            "actual_requests_made": self.actual_requests_made,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "skipped_requests": self.skipped_requests,
            "requests_executed": [record.as_dict() for record in self.requests_executed],
        }


class _PinnedTcpBackend(httpcore.SyncBackend):
    """Socket backend that pins TCP connections to pre-validated IPs to block DNS rebinding."""

    def __init__(
        self,
        *,
        allowed_hostname: str,
        allowed_port: int,
        pinned_ips: tuple[str, ...],
        allow_private_lab: bool,
    ) -> None:
        super().__init__()
        self._allowed_hostname = allowed_hostname
        self._allowed_port = allowed_port
        self._pinned_ips = pinned_ips
        self._allow_private_lab = allow_private_lab

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Sequence[Any] | None = None,
    ) -> httpcore.NetworkStream:
        if host.lower() != self._allowed_hostname or port != self._allowed_port:
            raise AdapterExecutionError(
                "destination_rejected",
                "Connection host or port does not match the approved target.",
            )
        target_ip = self._pinned_ips[0]
        _validate_ip_address(target_ip, allow_private_lab=self._allow_private_lab)
        stream = super().connect_tcp(
            target_ip,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )
        sock = stream.get_extra_info("socket")
        if sock is not None:
            peer = sock.getpeername()
            if not peer or str(ipaddress.ip_address(peer[0])) != target_ip:
                stream.close()
                raise AdapterExecutionError(
                    "dns_rebinding_detected",
                    "Connected peer IP did not match the pre-validated pinned IP.",
                )
        return stream


class UniversalHttpEngine:
    """Bounded, scope-enforced HTTP/HTTPS execution engine."""

    def __init__(
        self,
        policy: HttpExecutionPolicy,
        *,
        validate_scope: ScopeCallback,
        is_cancelled: Callable[[], bool] | None = None,
        transport: httpx.BaseTransport | None = None,
        resolver: HostnameResolver | None = None,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._policy = policy
        self._validate_scope = validate_scope
        self._is_cancelled = is_cancelled or (lambda: False)
        self._transport = transport
        self._resolver = resolver or _default_resolver
        self._sleep = sleep or time.sleep
        self._clock = clock or time.monotonic
        self._last_request_at: float | None = None
        self._result = HttpExecutionResult()
        self._client = (
            httpx.Client(
                transport=self._transport,
                timeout=self._policy.request_timeout_seconds,
                follow_redirects=False,
                max_redirects=0,
                trust_env=False,
            )
            if self._transport is not None
            else None
        )

    def __enter__(self) -> UniversalHttpEngine:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    @property
    def policy(self) -> HttpExecutionPolicy:
        return self._policy

    @property
    def result(self) -> HttpExecutionResult:
        return self._result

    def _check_cancelled(self) -> None:
        if self._is_cancelled():
            raise AdapterCancelled()

    def _record_skip(self, method: str, url: str, reason: str, status_code: int | None = None,
                     elapsed_ms: float = 0.0, *, count_as_actual: bool = False) -> None:
        if count_as_actual:
            self._result.actual_requests_made += 1
        self._result.skipped_requests += 1
        self._result.requests_executed.append(
            HttpRequestRecord(
                method=method,
                url=url,
                status_code=status_code,
                outcome="skipped",
                reason=reason,
                elapsed_ms=elapsed_ms,
                bytes_read=0,
            )
        )

    def _record_failure(self, method: str, url: str, reason: str, status_code: int | None = None,
                        elapsed_ms: float = 0.0, bytes_read: int = 0,
                        *, count_as_actual: bool = True) -> None:
        if count_as_actual:
            self._result.actual_requests_made += 1
        self._result.failed_requests += 1
        self._result.requests_executed.append(
            HttpRequestRecord(
                method=method,
                url=url,
                status_code=status_code,
                outcome="failed",
                reason=reason,
                elapsed_ms=elapsed_ms,
                bytes_read=bytes_read,
            )
        )

    def _canonicalize_url(self, url_or_path: str) -> tuple[str, str, str, int, str]:
        if url_or_path.startswith(("http://", "https://")):
            candidate = url_or_path
        else:
            path = url_or_path if url_or_path.startswith("/") else f"/{url_or_path}"
            candidate = urljoin(f"{self._policy.base_url}/", path.lstrip("/"))
        parts = urlsplit(candidate)
        scheme = parts.scheme.lower()
        hostname = (parts.hostname or "").lower()
        default_port = 443 if scheme == "https" else 80
        port = parts.port or default_port
        path = parts.path or "/"
        canonical = urlunsplit((scheme, parts.netloc, path, parts.query, ""))
        return canonical, scheme, hostname, port, path

    def _path_allowed(self, path: str) -> bool:
        prefixes = self._policy.allowed_path_prefixes
        if prefixes and not any(
            path == prefix or path.startswith(prefix if prefix.endswith("/") else f"{prefix}/")
            or prefix == "/"
            for prefix in prefixes
        ):
            return False
        for excluded in self._policy.excluded_paths:
            norm = excluded.rstrip("/") or "/"
            if path == excluded or path == norm or (norm != "/" and path.startswith(f"{norm}/")):
                return False
        return True

    def _pace_request(self) -> None:
        if self._last_request_at is None:
            return
        interval = self._policy.min_request_interval_seconds
        remaining = interval - (self._clock() - self._last_request_at)
        while remaining > 0:
            self._check_cancelled()
            self._sleep(min(remaining, 0.1))
            remaining = interval - (self._clock() - self._last_request_at)

    def _resolve_and_validate_destination(self, hostname: str, port: int) -> tuple[str, ...]:
        addresses = self._resolver(hostname, port)
        if not addresses or len(addresses) > MAX_DNS_ADDRESSES:
            raise AdapterExecutionError(
                "destination_rejected",
                "DNS returned no addresses or exceeded the address limit.",
            )
        validated: list[str] = []
        allow_private = self._policy.is_approved_lab_target
        for addr in addresses:
            canonical = _validate_ip_address(addr, allow_private_lab=allow_private)
            if canonical not in validated:
                validated.append(canonical)
        return tuple(validated)

    def request(
        self,
        method: str,
        url_or_path: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> HttpResponseData | None:
        """Execute a single bounded HTTP/HTTPS request if permitted by policy and scope."""
        self._check_cancelled()
        normalized_method = method.strip().upper()
        canonical_url, scheme, hostname, port, path = self._canonicalize_url(url_or_path)

        if self._result.actual_requests_made >= self._policy.max_requests:
            self._record_skip(normalized_method, canonical_url, "budget_exhausted")
            return None

        if normalized_method not in self._policy.allowed_methods:
            self._record_skip(normalized_method, canonical_url, "method_not_allowed")
            return None

        if scheme == "http" and not self._policy.is_approved_lab_target:
            self._record_skip(normalized_method, canonical_url, "insecure_scheme_rejected")
            return None

        if (
            scheme != self._policy.allowed_scheme
            or hostname != self._policy.allowed_hostname
            or port != self._policy.allowed_port
        ):
            self._record_skip(normalized_method, canonical_url, "destination_out_of_scope")
            return None

        if not self._path_allowed(path):
            self._record_skip(normalized_method, canonical_url, "path_out_of_scope")
            return None

        try:
            self._validate_scope(canonical_url, normalized_method)
        except AdapterCancelled:
            raise
        except (AppError, ValueError, PermissionError, AdapterExecutionError):
            self._record_skip(normalized_method, canonical_url, "scope_callback_rejected")
            return None

        try:
            pinned_ips = self._resolve_and_validate_destination(hostname, port)
        except AdapterExecutionError as exc:
            self._record_skip(normalized_method, canonical_url, exc.code)
            return None
        except OSError:
            self._record_failure(
                normalized_method, canonical_url, "dns_resolution_failed", count_as_actual=False
            )
            return None

        self._pace_request()
        self._check_cancelled()

        # Re-verify DNS right before connecting to detect DNS rebinding.
        try:
            conn_ips = self._resolve_and_validate_destination(hostname, port)
        except AdapterExecutionError as exc:
            self._record_skip(normalized_method, canonical_url, exc.code)
            return None
        except OSError:
            self._record_failure(
                normalized_method, canonical_url, "dns_resolution_failed", count_as_actual=False
            )
            return None
        if not set(conn_ips).intersection(pinned_ips) or set(conn_ips) != set(pinned_ips):
            self._record_skip(normalized_method, canonical_url, "dns_rebinding_detected")
            return None

        req_headers = {"User-Agent": self._policy.user_agent, "Accept": "*/*"}
        if headers:
            req_headers.update(headers)

        started_at = self._clock()
        self._last_request_at = started_at
        ephemeral_client: httpx.Client | None = None
        client = self._client
        if client is None:
            pool = httpcore.ConnectionPool(
                network_backend=_PinnedTcpBackend(
                    allowed_hostname=hostname,
                    allowed_port=port,
                    pinned_ips=pinned_ips,
                    allow_private_lab=self._policy.is_approved_lab_target,
                ),
                ssl_context=ssl.create_default_context(),
            )
            ephemeral_client = httpx.Client(
                transport=httpx.HTTPTransport(),
                timeout=self._policy.request_timeout_seconds,
                follow_redirects=False,
                max_redirects=0,
                trust_env=False,
            )
            ephemeral_client._transport._pool = pool  # type: ignore[attr-defined]
            client = ephemeral_client
        try:
            with client.stream(
                normalized_method,
                canonical_url,
                headers=req_headers,
            ) as streamed:
                elapsed_ms = max(0.0, (self._clock() - started_at) * 1000.0)
                if streamed.is_redirect or 300 <= streamed.status_code < 400:
                    self._record_skip(
                        normalized_method,
                        canonical_url,
                        "redirect_rejected",
                        status_code=streamed.status_code,
                        elapsed_ms=elapsed_ms,
                        count_as_actual=True,
                    )
                    return None

                chunks: list[bytes] = []
                total_bytes = 0
                for chunk in streamed.iter_bytes():
                    total_bytes += len(chunk)
                    if total_bytes > self._policy.max_response_bytes:
                        elapsed_ms = max(0.0, (self._clock() - started_at) * 1000.0)
                        self._record_failure(
                            normalized_method,
                            canonical_url,
                            "response_too_large",
                            status_code=streamed.status_code,
                            elapsed_ms=elapsed_ms,
                            bytes_read=total_bytes,
                        )
                        return None
                    chunks.append(chunk)

                elapsed_ms = max(0.0, (self._clock() - started_at) * 1000.0)
                tls_info = _extract_tls_info(streamed)
                body = b"".join(chunks)
                response_data = HttpResponseData(
                    method=normalized_method,
                    url=canonical_url,
                    status_code=streamed.status_code,
                    headers=tuple((k.lower(), v) for k, v in streamed.headers.multi_items()),
                    body=body,
                    elapsed_ms=elapsed_ms,
                    bytes_read=total_bytes,
                    tls_info=tls_info,
                )
                self._result.actual_requests_made += 1
                self._result.successful_requests += 1
                self._result.requests_executed.append(
                    HttpRequestRecord(
                        method=normalized_method,
                        url=canonical_url,
                        status_code=streamed.status_code,
                        outcome="success",
                        reason=None,
                        elapsed_ms=elapsed_ms,
                        bytes_read=total_bytes,
                    )
                )
                self._result.responses[(normalized_method, canonical_url)] = response_data
                return response_data
        except AdapterExecutionError as exc:
            self._record_skip(normalized_method, canonical_url, exc.code, count_as_actual=False)
            return None
        except httpx.TimeoutException:
            elapsed_ms = max(0.0, (self._clock() - started_at) * 1000.0)
            self._record_failure(
                normalized_method, canonical_url, "request_timeout", elapsed_ms=elapsed_ms
            )
            return None
        except httpx.RequestError:
            elapsed_ms = max(0.0, (self._clock() - started_at) * 1000.0)
            self._record_failure(
                normalized_method, canonical_url, "request_error", elapsed_ms=elapsed_ms
            )
            return None
        finally:
            if ephemeral_client is not None:
                ephemeral_client.close()


def _extract_tls_info(streamed: httpx.Response) -> dict[str, object] | None:
    network_stream: Any = streamed.extensions.get("network_stream")
    if network_stream is None or not hasattr(network_stream, "get_extra_info"):
        return None
    ssl_obj = network_stream.get_extra_info("ssl_object")
    if ssl_obj is None:
        return None
    info: dict[str, object] = {
        "protocol": ssl_obj.version() if hasattr(ssl_obj, "version") else None,
        "cipher": ssl_obj.cipher()[0] if hasattr(ssl_obj, "cipher") and ssl_obj.cipher() else None,
    }
    cert = ssl_obj.getpeercert() if hasattr(ssl_obj, "getpeercert") else None
    if isinstance(cert, dict):
        if "notBefore" in cert:
            info["not_before"] = datetime.fromtimestamp(
                ssl.cert_time_to_seconds(cert["notBefore"]), UTC
            ).isoformat()
        if "notAfter" in cert:
            info["not_after"] = datetime.fromtimestamp(
                ssl.cert_time_to_seconds(cert["notAfter"]), UTC
            ).isoformat()
    return info
