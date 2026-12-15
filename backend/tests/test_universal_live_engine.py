"""Unit and integration-style tests for UniversalHttpEngine, modules, and AuthorizedLiveAdapter.

All network I/O is intercepted via httpx.MockTransport with injectable DNS resolver
and deterministic fake clock/sleep; zero real external network calls are made.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.services.assessment_adapters import AdapterExecutionError
from app.services.authorized_live_adapter import LIVE_ADAPTER_ID, AuthorizedLiveAdapter
from app.services.universal_assessment_modules import UNIVERSAL_MODULES
from app.services.universal_http_engine import HttpExecutionPolicy, UniversalHttpEngine


class _FakeClock:
    """Deterministic monotonic clock + sleep recorder for pacing tests."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.sleep_calls: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleep_calls.append(seconds)
        self.now += seconds


def _public_resolver(_hostname: str, _port: int) -> tuple[str, ...]:
    return ("93.184.216.34",)


def _lab_resolver(_hostname: str, _port: int) -> tuple[str, ...]:
    return ("10.10.0.25",)


def _allow_all_scope(_url: str, _method: str) -> None:
    return None


def _make_openapi_31_spec() -> str:
    return json.dumps(
        {
            "openapi": "3.1.0",
            "info": {"title": "Alpha Lab API", "version": "1.0.0"},
            "components": {
                "securitySchemes": {
                    "bearerAuth": {"type": "http", "scheme": "bearer"},
                }
            },
            "paths": {
                "/api/v1/health": {
                    "get": {"responses": {"200": {"description": "OK"}}},
                },
                "/api/v1/items": {
                    "get": {
                        "security": [{"bearerAuth": []}],
                        "responses": {"200": {"description": "OK"}},
                    },
                    "post": {
                        "security": [{"bearerAuth": []}],
                        "responses": {"201": {"description": "Created"}},
                    },
                },
                "/api/v1/items/{item_id}": {
                    "get": {"responses": {"200": {"description": "OK"}}},
                },
            },
        }
    )


def _make_swagger_20_spec() -> str:
    return json.dumps(
        {
            "swagger": "2.0",
            "info": {"title": "Beta Lab Service", "version": "2.0.0"},
            "paths": {
                "/v2/status": {
                    "get": {"responses": {"200": {"description": "OK"}}},
                },
                "/v2/records": {
                    "post": {"responses": {"201": {"description": "Created"}}},
                },
            },
        }
    )


def test_multiple_hostnames_and_specs_openapi31_and_swagger20() -> None:
    """Adapter runs against an HTTPS public host (OpenAPI 3.1) and HTTP lab host (Swagger 2.0)."""
    alpha_requests: list[tuple[str, str]] = []
    beta_requests: list[tuple[str, str]] = []

    def alpha_handler(request: httpx.Request) -> httpx.Response:
        alpha_requests.append((request.method, str(request.url)))
        if request.url.path == "/openapi.json":
            return httpx.Response(
                200,
                text=_make_openapi_31_spec(),
                headers={"Content-Type": "application/json", "Server": "AlphaGW/1.2"},
            )
        if request.url.path in {"/api/v1/health", "/api/v1/items"}:
            return httpx.Response(
                200,
                json={"ok": True},
                headers={
                    "Content-Type": "application/json",
                    "X-Content-Type-Options": "nosniff",
                    "RateLimit-Limit": "100",
                },
            )
        return httpx.Response(404, json={"detail": "not found"})

    def beta_handler(request: httpx.Request) -> httpx.Response:
        beta_requests.append((request.method, str(request.url)))
        if request.url.path == "/swagger.json":
            return httpx.Response(
                200,
                text=_make_swagger_20_spec(),
                headers={"Content-Type": "application/json"},
            )
        if request.url.path == "/v2/status":
            return httpx.Response(
                200,
                json={"status": "healthy"},
                headers={"Content-Type": "application/json"},
            )
        return httpx.Response(404, json={"detail": "not found"})

    alpha_clock = _FakeClock()
    alpha_adapter = AuthorizedLiveAdapter(
        transport=httpx.MockTransport(alpha_handler),
        resolver=_public_resolver,
        sleep=alpha_clock.sleep,
        clock=alpha_clock.clock,
    )
    alpha_result = alpha_adapter.execute(
        target_url="https://api.alpha-lab.test",
        validate_scope=_allow_all_scope,
        entry_paths=("/api/v1/health",),
        allowed_path_prefixes=("/api/v1", "/openapi.json"),
        max_requests=10,
        max_requests_per_sec=5.0,
    )

    assert alpha_result["adapter_id"] == LIVE_ADAPTER_ID
    assert alpha_result["target_url"] == "https://api.alpha-lab.test"
    assert alpha_result["actual_requests_made"] > 0
    assert alpha_result["checks"]["openapi_discovery"]["status"] == "discovered"
    assert alpha_result["checks"]["openapi_discovery"]["spec_version"] == "3.1.0"
    assert alpha_result["checks"]["api_auth_metadata"]["status"] == "present"
    assert alpha_result["checks"]["api_auth_metadata"]["protected_operation_count"] == 2
    safe_alpha = alpha_result["checks"]["safe_endpoint_discovery"]
    assert any(
        op["path"] == "/api/v1/items" and op["method"] == "GET"
        for op in safe_alpha["probed_operations"]
    )
    assert any(
        op["path"] == "/api/v1/items"
        and op["method"] == "POST"
        and op["reason"] == "unsafe_http_method"
        for op in safe_alpha["rejected_unsafe_methods"]
    )
    assert any(
        op["path"] == "/api/v1/items/{item_id}" and op["reason"] == "unresolved_path_parameters"
        for op in safe_alpha["skipped_out_of_scope"]
    )
    assert alpha_requests

    beta_clock = _FakeClock()
    beta_adapter = AuthorizedLiveAdapter(
        transport=httpx.MockTransport(beta_handler),
        resolver=_lab_resolver,
        sleep=beta_clock.sleep,
        clock=beta_clock.clock,
    )
    beta_result = beta_adapter.execute(
        target_url="http://service.beta-lab.local:8081",
        validate_scope=_allow_all_scope,
        allow_private_lab_hosts=True,
        allowed_lab_identifiers=frozenset({"service.beta-lab.local:8081"}),
        entry_paths=("/v2/status",),
        allowed_path_prefixes=("/v2", "/swagger.json", "/openapi.json"),
        max_requests=10,
        max_requests_per_sec=5.0,
    )

    assert beta_result["target_url"] == "http://service.beta-lab.local:8081"
    assert beta_result["checks"]["tls_configuration"]["status"] == "not_applicable"
    assert beta_result["checks"]["openapi_discovery"]["status"] == "discovered"
    assert beta_result["checks"]["openapi_discovery"]["spec_version"] == "2.0"
    assert beta_result["checks"]["api_auth_metadata"]["status"] == "not_declared"
    safe_beta = beta_result["checks"]["safe_endpoint_discovery"]
    assert any(
        op["path"] == "/v2/status" and op["method"] == "GET"
        for op in safe_beta["probed_operations"]
    )
    assert any(
        op["path"] == "/v2/records" and op["method"] == "POST"
        for op in safe_beta["rejected_unsafe_methods"]
    )
    assert beta_requests


def test_scope_enforcement_and_excluded_paths_deny_wins() -> None:
    """allowed_path_prefixes and excluded_paths (deny-wins) block out-of-scope URLs pre-flight."""
    transport_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        transport_calls.append(str(request.url))
        return httpx.Response(200, json={"ok": True})

    policy = HttpExecutionPolicy(
        allowed_hostname="api.alpha-lab.test",
        allowed_port=443,
        allowed_scheme="https",
        allowed_path_prefixes=("/api/v1",),
        excluded_paths=("/api/v1/admin",),
        max_requests=10,
    )

    with UniversalHttpEngine(
        policy,
        validate_scope=_allow_all_scope,
        transport=httpx.MockTransport(handler),
        resolver=_public_resolver,
    ) as engine:
        # Allowed
        ok_resp = engine.request("GET", "/api/v1/health")
        # Excluded (deny-wins even though it matches /api/v1)
        admin_exact = engine.request("GET", "/api/v1/admin")
        admin_child = engine.request("GET", "/api/v1/admin/users")
        # Outside allowed prefix
        other_prefix = engine.request("GET", "/public/info")
        # Different host
        other_host = engine.request("GET", "https://other.example.com/api/v1/health")

        assert ok_resp is not None and ok_resp.status_code == 200
        assert admin_exact is None
        assert admin_child is None
        assert other_prefix is None
        assert other_host is None
        assert engine.result.actual_requests_made == 1
        assert engine.result.successful_requests == 1
        assert engine.result.skipped_requests == 4
        assert transport_calls == ["https://api.alpha-lab.test/api/v1/health"]
        reasons = [r.reason for r in engine.result.requests_executed if r.outcome == "skipped"]
        assert reasons == [
            "path_out_of_scope",
            "path_out_of_scope",
            "path_out_of_scope",
            "destination_out_of_scope",
        ]


def test_zero_requests_when_all_candidate_urls_out_of_scope_or_excluded() -> None:
    """actual_requests_made == 0 and transport is never called when all URLs are out-of-scope."""
    transport_calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal transport_calls
        transport_calls += 1
        return httpx.Response(200, text="unexpected")

    adapter = AuthorizedLiveAdapter(
        transport=httpx.MockTransport(handler),
        resolver=_public_resolver,
    )
    result = adapter.execute(
        target_url="https://api.alpha-lab.test",
        validate_scope=_allow_all_scope,
        selected_modules=["http_security_headers"],
        allowed_path_prefixes=("/api/v1",),
        excluded_paths=("/api/v1/internal",),
        entry_paths=("/outside", "/api/v1/internal", "/api/v1/internal/debug"),
    )

    assert transport_calls == 0
    assert result["actual_requests_made"] == 0
    assert result["successful_requests"] == 0
    assert result["skipped_requests"] == 3
    assert result["checks"]["http_security_headers"]["status"] == "not_observed"


def test_redirect_rejection_records_skipped_and_never_follows() -> None:
    """301/302 responses are rejected as redirect_rejected in skipped_requests."""
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        if request.url.path == "/moved":
            return httpx.Response(301, headers={"Location": "https://evil.example/target"})
        return httpx.Response(302, headers={"Location": "https://api.alpha-lab.test/next"})

    policy = HttpExecutionPolicy(
        allowed_hostname="api.alpha-lab.test",
        allowed_port=443,
        allowed_scheme="https",
        max_requests=10,
    )
    clock = _FakeClock()

    with UniversalHttpEngine(
        policy,
        validate_scope=_allow_all_scope,
        transport=httpx.MockTransport(handler),
        resolver=_public_resolver,
        sleep=clock.sleep,
        clock=clock.clock,
    ) as engine:
        r1 = engine.request("GET", "/moved")
        r2 = engine.request("GET", "/login")

        assert r1 is None
        assert r2 is None
        assert engine.result.actual_requests_made == 2
        assert engine.result.successful_requests == 0
        assert engine.result.skipped_requests == 2
        assert seen_urls == [
            "https://api.alpha-lab.test/moved",
            "https://api.alpha-lab.test/login",
        ]
        assert [rec.reason for rec in engine.result.requests_executed] == [
            "redirect_rejected",
            "redirect_rejected",
        ]
        assert [rec.status_code for rec in engine.result.requests_executed] == [301, 302]


def test_rate_limiting_pacing_via_injectable_sleep() -> None:
    """Consecutive requests are paced according to max_requests_per_sec via injectable sleep."""
    clock = _FakeClock(start=500.0)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="ok")

    policy = HttpExecutionPolicy(
        allowed_hostname="api.alpha-lab.test",
        allowed_port=443,
        allowed_scheme="https",
        max_requests=5,
        max_requests_per_sec=2.0,  # min interval = 0.5s
    )

    with UniversalHttpEngine(
        policy,
        validate_scope=_allow_all_scope,
        transport=httpx.MockTransport(handler),
        resolver=_public_resolver,
        sleep=clock.sleep,
        clock=clock.clock,
    ) as engine:
        engine.request("GET", "/one")
        assert clock.sleep_calls == []  # first request has no prior wait

        engine.request("GET", "/two")
        assert len(clock.sleep_calls) >= 1
        assert sum(clock.sleep_calls) == pytest.approx(0.5, abs=1e-6)

        before_third = len(clock.sleep_calls)
        engine.request("GET", "/three")
        third_sleep = sum(clock.sleep_calls[before_third:])
        assert third_sleep == pytest.approx(0.5, abs=1e-6)


def test_http_errors_and_timeouts_recorded_accurately() -> None:
    """404/500 responses record status codes; TimeoutException increments failed_requests."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/missing":
            return httpx.Response(404, text="not found")
        if request.url.path == "/error":
            return httpx.Response(500, text="internal error")
        if request.url.path == "/slow":
            raise httpx.ReadTimeout("simulated read timeout", request=request)
        return httpx.Response(200, text="ok")

    clock = _FakeClock()
    policy = HttpExecutionPolicy(
        allowed_hostname="api.alpha-lab.test",
        allowed_port=443,
        allowed_scheme="https",
        max_requests=10,
        max_requests_per_sec=5.0,
    )

    with UniversalHttpEngine(
        policy,
        validate_scope=_allow_all_scope,
        transport=httpx.MockTransport(handler),
        resolver=_public_resolver,
        sleep=clock.sleep,
        clock=clock.clock,
    ) as engine:
        r_404 = engine.request("GET", "/missing")
        r_500 = engine.request("GET", "/error")
        r_timeout = engine.request("GET", "/slow")

        assert r_404 is not None and r_404.status_code == 404
        assert r_500 is not None and r_500.status_code == 500
        assert r_timeout is None

        assert engine.result.actual_requests_made == 3
        assert engine.result.successful_requests == 2
        assert engine.result.failed_requests == 1
        failed = [rec for rec in engine.result.requests_executed if rec.outcome == "failed"]
        assert len(failed) == 1
        assert failed[0].reason == "request_timeout"
        assert failed[0].url == "https://api.alpha-lab.test/slow"


def test_evidence_provenance_separation_live_inferred_and_fixture_only() -> None:
    """Observations cleanly separate live_observed, inferred, and fixture_only provenance."""

    def live_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(
                200,
                json={"service": "alpha"},
                headers={
                    "Content-Type": "application/json",
                    "Access-Control-Allow-Origin": "*",
                    "Server": "CustomAPI/1.0",
                },
            )
        return httpx.Response(404, text="not found")

    clock = _FakeClock()
    adapter = AuthorizedLiveAdapter(
        transport=httpx.MockTransport(live_handler),
        resolver=_public_resolver,
        sleep=clock.sleep,
        clock=clock.clock,
    )

    result = adapter.execute(
        target_url="https://api.alpha-lab.test",
        validate_scope=_allow_all_scope,
        selected_modules=[
            "http_security_headers",
            "cors_configuration",
            "openapi_discovery",
            "api_auth_metadata",
            "api_response_configuration",
            "rate_limit_observation",
        ],
        openapi_fixture=_make_swagger_20_spec(),
        max_requests=10,
        max_requests_per_sec=5.0,
    )

    provenances = {obs["evidence_provenance"] for obs in result["observations"]}
    assert provenances == {"live_observed", "inferred", "fixture_only"}
    assert result["live_evidence_count"] >= 1
    assert result["inferred_count"] >= 1
    assert result["fixture_only_count"] >= 1

    for obs in result["observations"]:
        expected_metadata_only = obs["evidence_provenance"] != "live_observed"
        assert obs["metadata_only"] is expected_metadata_only

    # Verify unknown module raises AdapterExecutionError
    with pytest.raises(AdapterExecutionError, match="Unknown assessment module"):
        adapter.execute(
            target_url="https://api.alpha-lab.test",
            validate_scope=_allow_all_scope,
            selected_modules=["nonexistent_module"],
        )

    assert set(UNIVERSAL_MODULES.keys()) >= {
        "http_security_headers",
        "tls_configuration",
        "cors_configuration",
        "openapi_discovery",
        "api_auth_metadata",
        "api_response_configuration",
        "rate_limit_observation",
        "safe_endpoint_discovery",
    }


def test_rejects_private_loopback_link_local_and_metadata_ips() -> None:
    """Private, loopback, link-local, and metadata IPs are rejected for external targets."""
    transport_calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal transport_calls
        transport_calls += 1
        return httpx.Response(200, text="unexpected")

    policy = HttpExecutionPolicy(
        allowed_hostname="auttokeys.com",
        allowed_port=443,
        allowed_scheme="https",
        allow_private_lab_hosts=False,
    )
    for bad_ip in ("127.0.0.1", "10.0.0.1", "172.16.0.5", "192.168.1.10", "169.254.169.254"):
        clock = _FakeClock()
        with UniversalHttpEngine(
            policy,
            validate_scope=_allow_all_scope,
            transport=httpx.MockTransport(handler),
            resolver=lambda _h, _p, ip=bad_ip: (ip,),
            sleep=clock.sleep,
            clock=clock.clock,
        ) as engine:
            resp = engine.request("GET", "/")
            assert resp is None
            assert engine.result.actual_requests_made == 0
            assert engine.result.skipped_requests == 1
            assert engine.result.requests_executed[0].reason == "destination_rejected"

    # Link-local/metadata IP is rejected even when allow_private_lab_hosts=True
    lab_policy = HttpExecutionPolicy(
        allowed_hostname="controlled-fixture",
        allowed_port=8081,
        allowed_scheme="http",
        allow_private_lab_hosts=True,
        allowed_lab_identifiers=frozenset({"controlled-fixture:8081"}),
    )
    clock = _FakeClock()
    with UniversalHttpEngine(
        lab_policy,
        validate_scope=_allow_all_scope,
        transport=httpx.MockTransport(handler),
        resolver=lambda _h, _p: ("169.254.169.254",),
        sleep=clock.sleep,
        clock=clock.clock,
    ) as engine:
        assert engine.request("GET", "/") is None
        assert engine.result.requests_executed[0].reason == "destination_rejected"

    assert transport_calls == 0


def test_dns_rebinding_detected_between_validation_and_connection() -> None:
    """DNS resolution changing between validation and connect aborts with dns_rebinding_detected."""
    transport_calls = 0
    resolve_count = 0

    def rebinding_resolver(_hostname: str, _port: int) -> tuple[str, ...]:
        nonlocal resolve_count
        resolve_count += 1
        if resolve_count == 1:
            return ("93.184.216.34",)
        return ("93.184.216.35",)

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal transport_calls
        transport_calls += 1
        return httpx.Response(200, text="unexpected")

    policy = HttpExecutionPolicy(
        allowed_hostname="auttokeys.com",
        allowed_port=443,
        allowed_scheme="https",
    )
    clock = _FakeClock()
    with UniversalHttpEngine(
        policy,
        validate_scope=_allow_all_scope,
        transport=httpx.MockTransport(handler),
        resolver=rebinding_resolver,
        sleep=clock.sleep,
        clock=clock.clock,
    ) as engine:
        resp = engine.request("GET", "/")
        assert resp is None
        assert transport_calls == 0
        assert engine.result.actual_requests_made == 0
        assert engine.result.skipped_requests == 1
        assert engine.result.requests_executed[0].reason == "dns_rebinding_detected"


def test_pinned_tcp_backend_rejects_unapproved_host_or_port() -> None:
    """_PinnedTcpBackend rejects any connection attempt to an unapproved host or port."""
    from app.services.universal_http_engine import _PinnedTcpBackend

    backend = _PinnedTcpBackend(
        allowed_hostname="auttokeys.com",
        allowed_port=443,
        pinned_ips=("93.184.216.34",),
        allow_private_lab=False,
    )
    with pytest.raises(AdapterExecutionError, match="approved target"):
        backend.connect_tcp("evil.example", 443)
    with pytest.raises(AdapterExecutionError, match="approved target"):
        backend.connect_tcp("auttokeys.com", 80)


def test_auttokeys_excluded_paths_and_read_only_methods_enforced() -> None:
    """Autto keys excluded paths and non-safe methods are rejected with zero live requests."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(f"{request.method} {request.url}")
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html></html>")

    adapter = AuthorizedLiveAdapter(
        transport=httpx.MockTransport(handler),
        resolver=_public_resolver,
    )
    result = adapter.execute(
        target_url="https://auttokeys.com",
        validate_scope=_allow_all_scope,
        selected_modules=list(UNIVERSAL_MODULES.keys()),
        allowed_path_prefixes=("/",),
        excluded_paths=("/admin/", "/login/", "/account/", "/checkout/", "/payment/"),
        entry_paths=("/", "/admin/", "/login/", "/account/", "/checkout/", "/payment/"),
        max_requests=10,
        max_requests_per_sec=2.0,
    )

    assert "GET https://auttokeys.com/" in seen
    assert all(item.split()[0] in {"GET", "HEAD", "OPTIONS"} for item in seen)
    assert not any(
        excl in item
        for item in seen
        for excl in ("/admin", "/login", "/account", "/checkout", "/payment")
    )
    assert result["skipped_requests"] == 5


def test_unauthorized_dispatch_and_worker_disabled_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """RunDispatchService rejects dispatch when WORKER_ENABLED=False or run is unapproved."""
    from types import SimpleNamespace
    from uuid import uuid4

    from app.core.exceptions import ConflictError, ServiceUnavailableError
    from app.models.assessment_run import AssessmentRunStatus
    from app.schemas.run_dispatch import RunDispatchRequest
    from app.services.run_dispatch_service import RunDispatchService
    from tests.conftest import make_test_settings

    run_id = uuid4()
    fake_run = SimpleNamespace(
        id=run_id,
        workspace_id=None,
        status=AssessmentRunStatus.PENDING_APPROVAL,
        revision=1,
        plan_hash="a" * 64,
        execution_mode="authorized_live",
        adapter_id="authorized.live-http.v1",
        target_hostname="auttokeys.com",
        correlation_id="corr-test-1234",
    )

    class _NoopSession:
        def flush(self) -> None:
            return None

    class _NoopAudit:
        def record_event(self, *_args: object, **_kwargs: object) -> None:
            return None

    disabled_service = RunDispatchService(
        _NoopSession(),  # type: ignore[arg-type]
        audit_service=_NoopAudit(),  # type: ignore[arg-type]
        settings=make_test_settings(WORKER_ENABLED=False),
    )
    monkeypatch.setattr(
        disabled_service.runs, "get_by_id_for_update", lambda *_a, **_kw: fake_run
    )
    admin_user = SimpleNamespace(id=uuid4(), email="admin@test.local", role="admin")
    req = RunDispatchRequest(
        idempotency_key="dispatch-test-1234",
        expected_revision=1,
        plan_hash="a" * 64,
    )
    with pytest.raises(ServiceUnavailableError, match="Worker dispatch is disabled"):
        disabled_service.dispatch(
            run_id,
            payload=req,
            actor=admin_user,  # type: ignore[arg-type]
        )

    enabled_service = RunDispatchService(
        _NoopSession(),  # type: ignore[arg-type]
        audit_service=_NoopAudit(),  # type: ignore[arg-type]
        settings=make_test_settings(WORKER_ENABLED=True, QUEUE_REQUIRE_REDIS=False),
    )
    monkeypatch.setattr(
        enabled_service.runs, "get_by_id_for_update", lambda *_a, **_kw: fake_run
    )
    with pytest.raises(ConflictError, match="approved"):
        enabled_service.dispatch(
            run_id,
            payload=req,
            actor=admin_user,  # type: ignore[arg-type]
        )


def test_worker_egress_compose_and_firewall_fail_closed() -> None:
    """Egress Compose override, Dockerfile, and firewall script enforce fail-closed startup."""
    import subprocess
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    dockerfile = repo / "backend" / "Dockerfile"
    egress_compose = repo / "deploy" / "docker-compose.secondpc.egress.yml"
    fw_script = repo / "deploy" / "scripts" / "worker-egress-firewall.sh"
    assert dockerfile.exists()
    assert egress_compose.exists()
    assert fw_script.exists()

    assert "iptables" in dockerfile.read_text(encoding="utf-8")

    compose_text = egress_compose.read_text(encoding="utf-8")
    assert "/usr/local/bin/worker-egress-firewall.sh:ro" in compose_text
    assert "/usr/local/bin/worker-egress-firewall.sh && exec su -s /bin/sh appuser" in compose_text
    assert '-- sh \\"$@\\"' in compose_text
    assert 'user: "0:0"' in compose_text

    fw_text = fw_script.read_text(encoding="utf-8")
    assert "ip6tables -P OUTPUT DROP" in fw_text
    assert "iptables -P OUTPUT DROP" in fw_text
    assert "169.254.0.0/16" in fw_text
    assert 'iptables -S OUTPUT | grep -q "^-P OUTPUT DROP$"' in fw_text
    assert 'ip6tables -S OUTPUT | grep -q "^-P OUTPUT DROP$"' in fw_text

    # Verify fail-closed exit when ALLOWED_EGRESS_IPS is empty, invalid, or non-public
    if Path("/bin/sh").exists():
        import tempfile

        res = subprocess.run(
            ["/bin/sh", str(fw_script)],
            env={"PATH": "/usr/bin:/bin", "ALLOWED_EGRESS_IPS": ""},
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode != 0

        with tempfile.TemporaryDirectory() as tmpdir:
            for bin_name in ("iptables", "ip6tables"):
                stub = Path(tmpdir) / bin_name
                stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                stub.chmod(0o755)
            stub_path = f"{tmpdir}:/usr/bin:/bin"
            bad_values = (
                "",
                "   ",
                "auttokeys.com",
                "10.0.0.0/8",
                "127.0.0.1",
                "10.0.0.1",
                "169.254.169.254",
                "192.168.1.1",
            )
            for bad_val in bad_values:
                bad_res = subprocess.run(
                    ["/bin/sh", str(fw_script)],
                    env={"PATH": stub_path, "ALLOWED_EGRESS_IPS": bad_val},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                assert bad_res.returncode != 0, (
                    f"Expected fail-closed for ALLOWED_EGRESS_IPS={bad_val!r}"
                )


def test_authorized_live_run_repository_accepts_selected_modules_and_target_hostname() -> None:
    """Draft creation for authorized_live persists selected_modules + target_hostname cleanly."""
    from datetime import UTC, datetime
    from pathlib import Path
    from uuid import uuid4

    from sqlalchemy import CheckConstraint

    from app.models.assessment_run import AssessmentRun, AssessmentRunStatus
    from app.repositories.assessment_run_repository import AssessmentRunRepository
    from app.schemas.assessment_run import AssessmentRunCreate

    # Schema accepts authorized_live + selected_modules without dispatching
    payload = AssessmentRunCreate(
        execution_mode="authorized_live",
        selected_modules=["http_security_headers", "tls_configuration"],
    )
    assert payload.execution_mode == "authorized_live"
    assert payload.selected_modules == ["http_security_headers", "tls_configuration"]

    class _FakeDb:
        def __init__(self) -> None:
            self.added: list[object] = []
            self.flushed = False

        def add(self, obj: object) -> None:
            self.added.append(obj)

        def flush(self) -> None:
            self.flushed = True

    db = _FakeDb()
    repo = AssessmentRunRepository(db)  # type: ignore[arg-type]
    run = repo.create(
        workspace_id=uuid4(),
        assessment_id=uuid4(),
        run_number=1,
        created_by=uuid4(),
        submitted_by=uuid4(),
        scope_policy_id=uuid4(),
        scope_policy_version=1,
        authorization_id=uuid4(),
        target_hostname="auttokeys.com",
        execution_mode="authorized_live",
        adapter_id="universal.live.v1",
        local_fixture_id=None,
        selected_modules=payload.selected_modules,
        profile_id="authorized_live",
        profile_version="1",
        synthetic_fixture_id="not_applicable",
        plan_hash="a" * 64,
        correlation_id="corr-test-1",
        idempotency_key="idem-test-1234",
        requested_at=datetime.now(UTC),
    )
    assert db.flushed is True
    assert db.added == [run]
    assert run.status == AssessmentRunStatus.DRAFT
    assert run.execution_mode == "authorized_live"
    assert run.target_hostname == "auttokeys.com"
    assert run.selected_modules == ["http_security_headers", "tls_configuration"]

    # Model CheckConstraint and migration 0018 both allow authorized_live target_hostname
    mode_sql = next(
        str(c.sqltext)
        for c in AssessmentRun.__table__.constraints
        if isinstance(c, CheckConstraint)
        and "assessment_run_target_hostname_mode" in (c.name or "")
    )
    assert "'authorized_live'" in mode_sql
    assert "'authorized_config'" in mode_sql

    mig = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "20261215_0018_authorized_live_target_hostname.py"
    )
    assert mig.exists()
    assert "authorized_live" in mig.read_text(encoding="utf-8")

    # RunApproval CheckConstraint and migration 0019 allow authorized_live
    from app.models.assessment_run import RunApproval

    approval_mode_sql = next(
        str(c.sqltext)
        for c in RunApproval.__table__.constraints
        if isinstance(c, CheckConstraint)
        and "run_approval_execution_mode_allowed" in (c.name or "")
    )
    assert "'authorized_live'" in approval_mode_sql
    mig_0019 = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "20261215_0019_run_approval_authorized_live.py"
    )
    assert mig_0019.exists()
    assert "authorized_live" in mig_0019.read_text(encoding="utf-8")


def test_authorization_is_scoped_strictly_to_its_own_assessment() -> None:
    """Authorizations belong to one assessment_id and cannot be reused across assessments."""
    from types import SimpleNamespace
    from uuid import uuid4

    from app.core.exceptions import ConflictError
    from app.services.assessment_run_service import AssessmentRunService

    class _QueryCaptureDb:
        def __init__(self) -> None:
            self.statements: list[object] = []

        def scalars(self, stmt: object):
            self.statements.append(stmt)
            return SimpleNamespace(all=lambda: [])

    db = _QueryCaptureDb()
    svc = AssessmentRunService(
        db,  # type: ignore[arg-type]
        audit_service=SimpleNamespace(record_event=lambda **_kw: None),  # type: ignore[arg-type]
    )
    other_assessment = SimpleNamespace(id=uuid4(), target_id=uuid4())
    selected = svc._resolve_authorization(other_assessment, target_hostname="auttokeys.com")  # type: ignore[arg-type]
    assert selected is None
    assert "assessment_authorizations.assessment_id" in str(db.statements[0])

    with pytest.raises(ConflictError, match="approved authorization"):
        svc._validate_execution_mode_context(
            execution_mode="authorized_live",
            adapter_id="authorized.live-http.v1",
            local_fixture_id=None,
            target_hostname="auttokeys.com",
            policy=SimpleNamespace(allowed_hostnames=["auttokeys.com"]),  # type: ignore[arg-type]
            authorization=None,
        )


def test_approved_authorized_live_dispatch_rejected_when_worker_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rejects approved authorized_live dispatch with audit log and 0 outbox rows."""
    from types import SimpleNamespace
    from uuid import uuid4

    from app.core.exceptions import ServiceUnavailableError
    from app.models.assessment_run import AssessmentRunStatus
    from app.models.audit_log import AuditOutcome
    from app.schemas.run_dispatch import RunDispatchRequest
    from app.services.run_dispatch_service import RunDispatchService
    from tests.conftest import make_test_settings

    recorded_audits: list[dict[str, object]] = []
    outbox_calls = 0

    class _AuditRecorder:
        def record_event(self, **kwargs: object) -> None:
            recorded_audits.append(kwargs)

    class _NoopDb:
        def scalar(self, *_a: object, **_kw: object) -> None:
            return None

        def flush(self) -> None:
            return None

    run_id = uuid4()
    approved_run = SimpleNamespace(
        id=run_id,
        workspace_id=uuid4(),
        status=AssessmentRunStatus.APPROVED,
        revision=3,
        plan_hash="c" * 64,
        correlation_id="corr-live-1",
        execution_mode="authorized_live",
        adapter_id="authorized.live-http.v1",
        target_hostname="auttokeys.com",
    )

    svc = RunDispatchService(
        _NoopDb(),  # type: ignore[arg-type]
        audit_service=_AuditRecorder(),  # type: ignore[arg-type]
        settings=make_test_settings(WORKER_ENABLED=False, QUEUE_REQUIRE_REDIS=False),
    )
    monkeypatch.setattr(svc.runs, "get_by_id_for_update", lambda *_a, **_kw: approved_run)

    def _fail_outbox(*_a: object, **_kw: object) -> None:
        nonlocal outbox_calls
        outbox_calls += 1

    monkeypatch.setattr(svc.dispatches, "create_outbox", _fail_outbox)

    admin_user = SimpleNamespace(id=uuid4(), email="admin@example.com")
    req = RunDispatchRequest(
        idempotency_key="dispatch-live-1234",
        expected_revision=3,
        plan_hash="c" * 64,
    )
    with pytest.raises(ServiceUnavailableError, match="Worker dispatch is disabled"):
        svc.dispatch(run_id, payload=req, actor=admin_user)  # type: ignore[arg-type]

    assert outbox_calls == 0
    assert len(recorded_audits) == 1
    assert recorded_audits[0]["event_type"] == "run.dispatch.denied"
    assert recorded_audits[0]["outcome"] == AuditOutcome.DENIED


def test_outbox_dispatcher_validates_authorized_live_task_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OutboxDispatcher publishes valid authorized_live.run payloads and rejects mismatches."""
    from types import SimpleNamespace
    from uuid import uuid4

    from app.models.run_dispatch import RunDispatchStatus
    from app.services.authorized_live_contract import (
        AUTHORIZED_LIVE_ADAPTER_ID,
        AUTHORIZED_LIVE_MODE,
        AUTHORIZED_LIVE_TASK_NAME,
        authorized_live_run_payload,
    )
    from app.workers.outbox_dispatcher import OutboxDispatcher

    ws_id = uuid4()
    run_id = uuid4()
    plan_hash = "d" * 64
    valid_payload = authorized_live_run_payload(
        run_id=run_id,
        workspace_id=ws_id,
        plan_hash=plan_hash,
        hostname="auttokeys.com",
        correlation_id="corr-live-2",
        attempt_number=1,
    )
    row = SimpleNamespace(
        id=uuid4(),
        run_id=run_id,
        workspace_id=ws_id,
        task_name=AUTHORIZED_LIVE_TASK_NAME,
        plan_hash=plan_hash,
        correlation_id="corr-live-2",
        payload=valid_payload,
        attempt_count=1,
        status=RunDispatchStatus.PENDING,
    )
    run = SimpleNamespace(
        id=run_id,
        workspace_id=ws_id,
        plan_hash=plan_hash,
        execution_mode=AUTHORIZED_LIVE_MODE,
        adapter_id=AUTHORIZED_LIVE_ADAPTER_ID,
        target_hostname="auttokeys.com",
        correlation_id="corr-live-2",
        status="queued",
    )

    sent_tasks: list[dict[str, object]] = []
    deliveries: list[object] = []
    failures: list[dict[str, object]] = []

    class _FakeCelery:
        def send_task(self, name: str, **kwargs: object) -> SimpleNamespace:
            sent_tasks.append({"name": name, **kwargs})
            return SimpleNamespace(id="celery-msg-1")

    class _FakeDb:
        def __init__(self, rows: list[object]) -> None:
            self.rows = rows

        def scalars(self, _stmt: object) -> SimpleNamespace:
            return SimpleNamespace(all=lambda: self.rows)

        def get(self, _model: object, key: object) -> object:
            return run if key == run_id else None

        def commit(self) -> None:
            return None

    fake_gov = SimpleNamespace(
        record_delivery_success=lambda oid: deliveries.append(oid),
        record_delivery_failure=lambda oid, **kw: failures.append({"id": oid, **kw}),
    )
    monkeypatch.setattr(
        "app.workers.outbox_dispatcher.RunDispatchService", lambda *_a, **_kw: fake_gov
    )

    dispatcher = OutboxDispatcher(_FakeDb([row]), app=_FakeCelery())  # type: ignore[arg-type]
    summary = dispatcher.dispatch_pending(limit=5)
    assert summary.dispatched == 1
    assert summary.failed == 0
    assert deliveries == [row.id]
    assert sent_tasks[0]["name"] == AUTHORIZED_LIVE_TASK_NAME
    assert sent_tasks[0]["queue"] == "recontact.queue"

    bad_row = SimpleNamespace(
        **{
            **row.__dict__,
            "status": RunDispatchStatus.PENDING,
            "payload": {**valid_payload, "hostname": "evil.example"},
        }
    )
    bad_dispatcher = OutboxDispatcher(
        _FakeDb([bad_row]),  # type: ignore[arg-type]
        app=_FakeCelery(),  # type: ignore[arg-type]
    )
    bad_summary = bad_dispatcher.dispatch_pending(limit=5)
    assert bad_summary.dispatched == 0
    assert bad_summary.failed == 1
    assert failures == [
        {"id": bad_row.id, "failure_code": "invalid_dispatch_payload", "retryable": False}
    ]
