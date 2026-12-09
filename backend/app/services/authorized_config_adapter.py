"""Passive, fixed-homepage HTTPS configuration inspection."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import ssl
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.core.hostnames import normalize_exact_hostname
from app.services.assessment_adapters import AdapterExecutionError
from app.services.authorized_config_contract import (
    AUTHORIZED_CONFIG_ADAPTER_ID,
    AUTHORIZED_CONFIG_TASK_NAME,
)

__all__ = [
    "AUTHORIZED_CONFIG_ADAPTER_ID",
    "AUTHORIZED_CONFIG_TASK_NAME",
    "AuthorizedConfigAdapter",
]

PASSIVE_HTTPS_TOTAL_TIMEOUT_SECONDS = 8.0
PASSIVE_HTTPS_CONNECT_TIMEOUT_SECONDS = 2.0
PASSIVE_HTTPS_READ_TIMEOUT_SECONDS = 2.0
PASSIVE_HTTPS_MAX_RESPONSE_BYTES = 64 * 1024
PASSIVE_HTTPS_MAX_HEADER_BYTES = 16 * 1024
PASSIVE_HTTPS_MAX_ADDRESSES = 16
_HEADER_NAME = re.compile(rb"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_SAFE_HEADERS = {
    "content-security-policy",
    "permissions-policy",
    "referrer-policy",
    "strict-transport-security",
    "x-content-type-options",
    "x-frame-options",
}


class HostnameResolver(Protocol):
    async def __call__(self, hostname: str) -> Sequence[str]: ...


@dataclass(frozen=True)
class _HttpsResponse:
    status_code: int
    headers: tuple[tuple[str, str], ...]
    certificate_not_before: str
    certificate_not_after: str


class _HttpsTransport(Protocol):
    async def request(self, hostname: str, address: str) -> _HttpsResponse: ...


async def _system_resolver(hostname: str) -> Sequence[str]:
    loop = asyncio.get_running_loop()
    records = await loop.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(record[4][0] for record in records))


def _public_addresses(addresses: Sequence[str]) -> tuple[str, ...]:
    if not addresses or len(addresses) > PASSIVE_HTTPS_MAX_ADDRESSES:
        raise AdapterExecutionError(
            "destination_rejected", "DNS returned no addresses or exceeded the address limit."
        )
    validated: list[str] = []
    for address in addresses:
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError as exc:
            raise AdapterExecutionError(
                "destination_rejected", "DNS returned an invalid address."
            ) from exc
        if not parsed.is_global:
            raise AdapterExecutionError(
                "destination_rejected", "Only globally routable public IP addresses are allowed."
            )
        canonical = str(parsed)
        if canonical not in validated:
            validated.append(canonical)
    if not validated:
        raise AdapterExecutionError("destination_rejected", "DNS returned no public addresses.")
    return tuple(validated)


def _iso_certificate_time(value: str) -> str:
    return datetime.fromtimestamp(ssl.cert_time_to_seconds(value), UTC).isoformat()


class _PinnedHttpsTransport:
    async def request(self, hostname: str, address: str) -> _HttpsResponse:
        context = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        writer: asyncio.StreamWriter | None = None
        try:
            # Connect to the checked literal IP while retaining the hostname for TLS SNI.
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(
                    host=address,
                    port=443,
                    ssl=context,
                    server_hostname=hostname,
                    limit=PASSIVE_HTTPS_MAX_HEADER_BYTES,
                ),
                timeout=PASSIVE_HTTPS_CONNECT_TIMEOUT_SECONDS,
            )
            peer = writer.get_extra_info("peername")
            if not peer or str(ipaddress.ip_address(peer[0])) != address:
                raise AdapterExecutionError(
                    "destination_rejected", "The connected peer did not match the pinned address."
                )
            tls = writer.get_extra_info("ssl_object")
            certificate = tls.getpeercert() if tls is not None else {}
            if not certificate or "notBefore" not in certificate or "notAfter" not in certificate:
                raise AdapterExecutionError(
                    "tls_certificate_unavailable",
                    "The peer did not provide verified certificate validity metadata.",
                )

            request = (
                f"GET / HTTP/1.1\r\n"
                f"Host: {hostname}\r\n"
                "User-Agent: ReconTact-Passive-Config/1.0\r\n"
                "Accept: */*\r\n"
                "Accept-Encoding: identity\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            writer.write(request)
            await asyncio.wait_for(
                writer.drain(), timeout=PASSIVE_HTTPS_CONNECT_TIMEOUT_SECONDS
            )
            status_code, headers, header_size = await _read_headers(reader)
            await _consume_body(reader, status_code, headers, header_size)
            return _HttpsResponse(
                status_code=status_code,
                headers=tuple(headers),
                certificate_not_before=_iso_certificate_time(certificate["notBefore"]),
                certificate_not_after=_iso_certificate_time(certificate["notAfter"]),
            )
        except AdapterExecutionError:
            raise
        except TimeoutError as exc:
            raise AdapterExecutionError(
                "https_timeout", "The HTTPS connection exceeded a configured timeout."
            ) from exc
        except (
            OSError,
            ssl.SSLError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ) as exc:
            raise AdapterExecutionError(
                "https_unavailable", "The HTTPS response could not be safely inspected."
            ) from exc
        finally:
            if writer is not None:
                writer.close()


async def _read_limited(reader: asyncio.StreamReader, count: int) -> bytes:
    return await asyncio.wait_for(
        reader.readexactly(count), timeout=PASSIVE_HTTPS_READ_TIMEOUT_SECONDS
    )


async def _read_line(reader: asyncio.StreamReader) -> bytes:
    return await asyncio.wait_for(
        reader.readuntil(b"\r\n"), timeout=PASSIVE_HTTPS_READ_TIMEOUT_SECONDS
    )


async def _read_headers(
    reader: asyncio.StreamReader,
) -> tuple[int, list[tuple[str, str]], int]:
    try:
        block = await asyncio.wait_for(
            reader.readuntil(b"\r\n\r\n"), timeout=PASSIVE_HTTPS_READ_TIMEOUT_SECONDS
        )
    except asyncio.LimitOverrunError as exc:
        raise AdapterExecutionError(
            "response_too_large", "The HTTPS response headers exceeded their limit."
        ) from exc
    if len(block) > PASSIVE_HTTPS_MAX_HEADER_BYTES:
        raise AdapterExecutionError(
            "response_too_large", "The HTTPS response headers exceeded their limit."
        )
    lines = block[:-4].split(b"\r\n")
    try:
        status_line = lines[0].decode("ascii")
        version, status, _reason = status_line.split(" ", 2)
        status_code = int(status)
    except (UnicodeDecodeError, ValueError) as exc:
        raise AdapterExecutionError(
            "https_response_invalid", "The HTTPS response status line was invalid."
        ) from exc
    if version not in {"HTTP/1.0", "HTTP/1.1"} or not 100 <= status_code <= 599:
        raise AdapterExecutionError(
            "https_response_invalid", "The HTTPS response status line was invalid."
        )
    headers: list[tuple[str, str]] = []
    for line in lines[1:]:
        name, separator, value = line.partition(b":")
        if not separator or not _HEADER_NAME.fullmatch(name):
            raise AdapterExecutionError(
                "https_response_invalid", "The HTTPS response contained an invalid header."
            )
        try:
            headers.append((name.decode("ascii").lower(), value.strip().decode("latin-1")))
        except UnicodeDecodeError as exc:
            raise AdapterExecutionError(
                "https_response_invalid", "The HTTPS response contained an invalid header."
            ) from exc
    return status_code, headers, len(block)


async def _consume_body(
    reader: asyncio.StreamReader,
    status_code: int,
    headers: list[tuple[str, str]],
    header_size: int,
) -> None:
    remaining_limit = PASSIVE_HTTPS_MAX_RESPONSE_BYTES - header_size
    if remaining_limit < 0:
        raise AdapterExecutionError("response_too_large", "The HTTPS response exceeded its limit.")
    transfer_encoding = [value.casefold() for name, value in headers if name == "transfer-encoding"]
    lengths = [value.strip() for name, value in headers if name == "content-length"]
    if status_code in {204, 304}:
        return
    if transfer_encoding:
        if len(transfer_encoding) != 1 or transfer_encoding[0] != "chunked" or lengths:
            raise AdapterExecutionError(
                "https_response_invalid", "The HTTPS response used unsupported body framing."
            )
        consumed = 0
        while True:
            line = await _read_line(reader)
            consumed += len(line)
            try:
                chunk_length = int(line[:-2].split(b";", 1)[0], 16)
            except ValueError as exc:
                raise AdapterExecutionError(
                    "https_response_invalid", "The HTTPS response had invalid chunk framing."
                ) from exc
            if chunk_length < 0 or consumed + chunk_length + 2 > remaining_limit:
                raise AdapterExecutionError(
                    "response_too_large", "The HTTPS response exceeded its limit."
                )
            if chunk_length == 0:
                while True:
                    trailer = await _read_line(reader)
                    consumed += len(trailer)
                    if consumed > remaining_limit:
                        raise AdapterExecutionError(
                            "response_too_large", "The HTTPS response exceeded its limit."
                        )
                    if trailer == b"\r\n":
                        return
                    if b":" not in trailer:
                        raise AdapterExecutionError(
                            "https_response_invalid", "The HTTPS response had invalid trailers."
                        )
            chunk = await _read_limited(reader, chunk_length + 2)
            if chunk[-2:] != b"\r\n":
                raise AdapterExecutionError(
                    "https_response_invalid", "The HTTPS response had invalid chunk framing."
                )
            consumed += chunk_length + 2
    if lengths:
        if len(lengths) != 1:
            raise AdapterExecutionError(
                "https_response_invalid", "The HTTPS response had ambiguous body framing."
            )
        try:
            body_length = int(lengths[0])
        except ValueError as exc:
            raise AdapterExecutionError(
                "https_response_invalid", "The HTTPS response had invalid body framing."
            ) from exc
        if body_length < 0 or body_length > remaining_limit:
            raise AdapterExecutionError(
                "response_too_large", "The HTTPS response exceeded its limit."
            )
        if body_length:
            await _read_limited(reader, body_length)
        return

    consumed = 0
    while True:
        chunk = await asyncio.wait_for(
            reader.read(min(8192, remaining_limit - consumed + 1)),
            timeout=PASSIVE_HTTPS_READ_TIMEOUT_SECONDS,
        )
        if not chunk:
            return
        consumed += len(chunk)
        if consumed > remaining_limit:
            raise AdapterExecutionError(
                "response_too_large", "The HTTPS response exceeded its limit."
            )


class AuthorizedConfigAdapter:
    """Fetch only a target's fixed HTTPS homepage and return redacted configuration metadata."""

    def __init__(
        self,
        *,
        resolver: HostnameResolver = _system_resolver,
        transport: _HttpsTransport | None = None,
    ) -> None:
        self._resolver = resolver
        self._transport = transport or _PinnedHttpsTransport()

    async def execute(
        self,
        *,
        hostname: str,
        validate_scope: Callable[[], None],
        is_cancelled: Callable[[], bool],
    ) -> dict[str, object]:
        try:
            normalized_hostname = normalize_exact_hostname(hostname)
        except ValueError as exc:
            raise AdapterExecutionError(
                "hostname_rejected", "Only a bare, valid DNS hostname is accepted."
            ) from exc
        if is_cancelled():
            raise AdapterExecutionError(
                "cancelled", "HTTPS configuration inspection was cancelled."
            )
        try:
            async with asyncio.timeout(PASSIVE_HTTPS_TOTAL_TIMEOUT_SECONDS):
                validate_scope()
                addresses = _public_addresses(await self._resolver(normalized_hostname))
                if is_cancelled():
                    raise AdapterExecutionError(
                        "cancelled", "HTTPS configuration inspection was cancelled."
                    )
                validate_scope()
                response = await self._request_with_cancellation(
                    normalized_hostname,
                    addresses[0],
                    is_cancelled=is_cancelled,
                )
        except TimeoutError as exc:
            raise AdapterExecutionError(
                "https_timeout", "HTTPS configuration inspection exceeded its total timeout."
            ) from exc
        except OSError as exc:
            raise AdapterExecutionError(
                "dns_resolution_failed", "The target hostname could not be resolved."
            ) from exc

        if 300 <= response.status_code < 400:
            raise AdapterExecutionError(
                "redirect_rejected", "Homepage redirects are not followed or inspected."
            )

        headers = _header_observations(response.headers)
        cookies = _cookie_observations(response.headers)
        return {
            "adapter_id": AUTHORIZED_CONFIG_ADAPTER_ID,
            "provenance": "passive_https_configuration",
            "hostname": normalized_hostname,
            "request_count": 1,
            "network_interaction": True,
            "observed_at": datetime.now(UTC).isoformat(),
            "observations": {
                "status": {"code": response.status_code},
                "tls_certificate": {
                    "valid": True,
                    "hostname_match": True,
                    "not_before": response.certificate_not_before,
                    "not_after": response.certificate_not_after,
                },
                "headers": headers,
                "cookies": cookies,
            },
        }

    async def _request_with_cancellation(
        self,
        hostname: str,
        address: str,
        *,
        is_cancelled: Callable[[], bool],
    ) -> _HttpsResponse:
        request = asyncio.create_task(self._transport.request(hostname, address))
        try:
            while True:
                if is_cancelled():
                    request.cancel()
                    try:
                        await request
                    except asyncio.CancelledError:
                        pass
                    raise AdapterExecutionError(
                        "cancelled", "HTTPS configuration inspection was cancelled."
                    )
                completed, _pending = await asyncio.wait({request}, timeout=0.1)
                if completed:
                    return await request
        except BaseException:
            if not request.done():
                request.cancel()
                try:
                    await request
                except asyncio.CancelledError:
                    pass
            raise


def _header_observations(headers: tuple[tuple[str, str], ...]) -> dict[str, object]:
    values = {
        name: value
        for name, value in headers
        if name in _SAFE_HEADERS
    }
    hsts = values.get("strict-transport-security")
    directives: dict[str, str | None] = {}
    if hsts is not None:
        for directive in hsts.split(";"):
            name, _, value = directive.strip().partition("=")
            directives[name.casefold()] = value.strip() if value else None
    max_age: int | None = None
    if "max-age" in directives and directives["max-age"] is not None:
        try:
            max_age = int(directives["max-age"] or "")
        except ValueError:
            max_age = None
    return {
        "content-security-policy": {"present": "content-security-policy" in values},
        "permissions-policy": {"present": "permissions-policy" in values},
        "referrer-policy": {"present": "referrer-policy" in values},
        "strict-transport-security": {
            "present": hsts is not None,
            "max_age_seconds": max_age,
            "include_subdomains": "includesubdomains" in directives,
            "preload": "preload" in directives,
        },
        "x-content-type-options": {"present": "x-content-type-options" in values},
        "x-frame-options": {"present": "x-frame-options" in values},
    }


def _cookie_observations(headers: tuple[tuple[str, str], ...]) -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for _name, cookie in headers:
        if _name != "set-cookie":
            continue
        parts = [part.strip() for part in cookie.split(";")]
        attributes = {
            part.partition("=")[0].casefold(): part.partition("=")[2].strip().casefold()
            for part in parts[1:]
            if part
        }
        same_site = attributes.get("samesite")
        result.append(
            {
                "secure": "secure" in attributes,
                "httponly": "httponly" in attributes,
                "samesite": same_site if same_site in {"strict", "lax", "none"} else None,
            }
        )
    return result
