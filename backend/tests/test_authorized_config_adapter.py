"""Focused tests for the isolated passive HTTPS configuration adapter."""

import asyncio

import pytest

from app.services.assessment_adapters import AdapterExecutionError
from app.services.authorized_config_adapter import (
    AUTHORIZED_CONFIG_ADAPTER_ID,
    AUTHORIZED_CONFIG_TASK_NAME,
    PASSIVE_HTTPS_MAX_RESPONSE_BYTES,
    AuthorizedConfigAdapter,
    _consume_body,
    _HttpsResponse,
)
from app.services.authorized_config_contract import (
    AUTHORIZED_CONFIG_ADAPTER_ID as CONTRACT_ADAPTER_ID,
)
from app.services.authorized_config_contract import (
    AUTHORIZED_CONFIG_TASK_NAME as CONTRACT_TASK_NAME,
)


class MockResolver:
    def __init__(self, addresses: tuple[str, ...]) -> None:
        self.addresses = addresses
        self.hostnames: list[str] = []

    async def __call__(self, hostname: str) -> tuple[str, ...]:
        self.hostnames.append(hostname)
        return self.addresses


class MockTransport:
    def __init__(self, response: _HttpsResponse) -> None:
        self.response = response
        self.requests: list[tuple[str, str]] = []

    async def request(self, hostname: str, address: str) -> _HttpsResponse:
        self.requests.append((hostname, address))
        return self.response


def _response(
    *,
    status_code: int = 200,
    headers: tuple[tuple[str, str], ...] = (),
) -> _HttpsResponse:
    return _HttpsResponse(
        status_code=status_code,
        headers=headers,
        certificate_not_before="2026-01-01T00:00:00+00:00",
        certificate_not_after="2027-01-01T00:00:00+00:00",
    )


def _run(adapter: AuthorizedConfigAdapter, hostname: str = "EXAMPLE.COM") -> dict[str, object]:
    return asyncio.run(
        adapter.execute(
            hostname=hostname,
            validate_scope=lambda: None,
            is_cancelled=lambda: False,
        )
    )


def test_adapter_reexports_canonical_contract_identifiers() -> None:
    assert AUTHORIZED_CONFIG_ADAPTER_ID == CONTRACT_ADAPTER_ID
    assert AUTHORIZED_CONFIG_TASK_NAME == CONTRACT_TASK_NAME


def test_inspects_one_fixed_homepage_and_redacts_sensitive_response_headers() -> None:
    resolver = MockResolver(("1.1.1.1",))
    transport = MockTransport(
        _response(
            headers=(
                ("strict-transport-security", "max-age=31536000; includeSubDomains; preload"),
                ("content-security-policy", "default-src 'self'"),
                ("set-cookie", "session=secret-cookie-value; Secure; HttpOnly; SameSite=Lax"),
                ("set-cookie", "analytics=secret-analytics-value; Path=/"),
                ("authorization", "Bearer secret-header-value"),
            )
        )
    )
    result = _run(AuthorizedConfigAdapter(resolver=resolver, transport=transport))

    assert resolver.hostnames == ["example.com"]
    assert transport.requests == [("example.com", "1.1.1.1")]
    assert result["hostname"] == "example.com"
    assert result["request_count"] == 1
    observations = result["observations"]
    assert observations["status"] == {"code": 200}
    assert observations["tls_certificate"] == {
        "valid": True,
        "hostname_match": True,
        "not_before": "2026-01-01T00:00:00+00:00",
        "not_after": "2027-01-01T00:00:00+00:00",
    }
    assert observations["headers"]["strict-transport-security"] == {
        "present": True,
        "max_age_seconds": 31536000,
        "include_subdomains": True,
        "preload": True,
    }
    assert observations["headers"]["content-security-policy"] == {"present": True}
    assert observations["cookies"] == [
        {"secure": True, "httponly": True, "samesite": "lax"},
        {"secure": False, "httponly": False, "samesite": None},
    ]
    serialized = repr(result)
    assert "secret-cookie-value" not in serialized
    assert "secret-analytics-value" not in serialized
    assert "secret-header-value" not in serialized
    assert "authorization" not in serialized.casefold()
    assert "set-cookie" not in serialized.casefold()
    assert "observed_at" in result


def test_scope_is_revalidated_immediately_before_the_single_request() -> None:
    events: list[str] = []

    async def resolver(hostname: str) -> tuple[str, ...]:
        events.append(f"resolve:{hostname}")
        return ("1.1.1.1",)

    class OrderedTransport(MockTransport):
        async def request(self, hostname: str, address: str) -> _HttpsResponse:
            events.append(f"request:{hostname}:{address}")
            return self.response

    async def inspect() -> dict[str, object]:
        return await AuthorizedConfigAdapter(
            resolver=resolver,
            transport=OrderedTransport(_response()),
        ).execute(
            hostname="example.com",
            validate_scope=lambda: events.append("validate_scope"),
            is_cancelled=lambda: False,
        )

    asyncio.run(inspect())

    assert events == [
        "validate_scope",
        "resolve:example.com",
        "validate_scope",
        "request:example.com:1.1.1.1",
    ]


@pytest.mark.parametrize(
    "hostname",
    [
        "https://example.com/",
        "example.com/private",
        "example.com:443",
        "127.0.0.1",
        "localhost",
        "example.com.",
    ],
)
def test_rejects_non_hostname_input_before_resolution(hostname: str) -> None:
    resolver = MockResolver(("1.1.1.1",))
    transport = MockTransport(_response())
    adapter = AuthorizedConfigAdapter(resolver=resolver, transport=transport)

    with pytest.raises(AdapterExecutionError) as error:
        _run(adapter, hostname)

    assert error.value.code == "hostname_rejected"
    assert resolver.hostnames == []
    assert transport.requests == []


@pytest.mark.parametrize("addresses", [("127.0.0.1",), ("1.1.1.1", "10.0.0.1")])
def test_rejects_non_public_dns_answers_before_connecting(addresses: tuple[str, ...]) -> None:
    resolver = MockResolver(addresses)
    transport = MockTransport(_response())
    adapter = AuthorizedConfigAdapter(resolver=resolver, transport=transport)

    with pytest.raises(AdapterExecutionError) as error:
        _run(adapter)

    assert error.value.code == "destination_rejected"
    assert transport.requests == []


def test_rejects_redirect_without_following_or_reporting_response_headers() -> None:
    resolver = MockResolver(("1.1.1.1",))
    transport = MockTransport(
        _response(
            status_code=302,
            headers=(("location", "https://other.example/"), ("set-cookie", "secret=value")),
        )
    )
    adapter = AuthorizedConfigAdapter(resolver=resolver, transport=transport)

    with pytest.raises(AdapterExecutionError) as error:
        _run(adapter)

    assert error.value.code == "redirect_rejected"
    assert transport.requests == [("example.com", "1.1.1.1")]


def test_rejects_response_larger_than_limit_before_reading_body() -> None:
    content_length = PASSIVE_HTTPS_MAX_RESPONSE_BYTES

    async def consume() -> None:
        reader = asyncio.StreamReader()
        await _consume_body(
            reader,
            200,
            [("content-length", str(content_length))],
            header_size=64,
        )

    with pytest.raises(AdapterExecutionError) as error:
        asyncio.run(consume())

    assert error.value.code == "response_too_large"


def test_total_timeout_includes_hostname_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow_resolver(_hostname: str) -> tuple[str, ...]:
        await asyncio.sleep(0.05)
        return ("1.1.1.1",)

    monkeypatch.setattr(
        "app.services.authorized_config_adapter.PASSIVE_HTTPS_TOTAL_TIMEOUT_SECONDS", 0.01
    )
    transport = MockTransport(_response())
    adapter = AuthorizedConfigAdapter(resolver=slow_resolver, transport=transport)

    with pytest.raises(AdapterExecutionError) as error:
        _run(adapter)

    assert error.value.code == "https_timeout"
    assert transport.requests == []


def test_cancellation_interrupts_an_in_flight_homepage_request() -> None:
    class SlowTransport(MockTransport):
        def __init__(self) -> None:
            super().__init__(_response())
            self.cancelled = False

        async def request(self, hostname: str, address: str) -> _HttpsResponse:
            self.requests.append((hostname, address))
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise

    transport = SlowTransport()
    checks = 0

    def is_cancelled() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 4

    adapter = AuthorizedConfigAdapter(
        resolver=MockResolver(("1.1.1.1",)),
        transport=transport,
    )
    with pytest.raises(AdapterExecutionError) as error:
        asyncio.run(
            adapter.execute(
                hostname="example.com",
                validate_scope=lambda: None,
                is_cancelled=is_cancelled,
            )
        )

    assert error.value.code == "cancelled"
    assert transport.requests == [("example.com", "1.1.1.1")]
    assert transport.cancelled
