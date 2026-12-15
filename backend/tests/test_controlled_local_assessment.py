"""Controlled-local adapter and end-to-end execution regression tests."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.fixtures.controlled_app import OPENAPI_FIXTURE
from app.models import (
    Assessment,
    AssessmentAuthorization,
    AssessmentRun,
    AssessmentRunStatus,
    AssessmentStatus,
    AssessmentType,
    AuditLog,
    AuditOutcome,
    AuthorizationStatus,
    Finding,
    FindingEvidence,
    FindingSource,
    OwnershipVerificationStatus,
    RunDispatchOutbox,
    RunEvent,
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
    Target,
    TargetStatus,
    TargetType,
    UserRole,
)
from app.models.user import User
from app.services.assessment_adapters import (
    LOCAL_ADAPTER,
    LOCAL_FIXTURE_ID,
    LOCAL_FIXTURE_PATHS,
    LOCAL_FIXTURE_SCOPE_IDENTIFIER,
    AdapterCancelled,
    AdapterExecutionError,
    ControlledLocalAdapter,
    validate_controlled_local_run_payload,
)
from app.services.controlled_local_run_executor import execute_controlled_local_run
from app.services.phase5_report_service import ReportService
from app.services.phase5_snapshot_service import SnapshotService
from app.workers.outbox_dispatcher import OutboxDispatcher
from tests.test_targets_api import _make_user_token


def _mock_fixture_transport(
    *,
    web_headers: dict[str, str] | None = None,
    openapi_document: dict[str, object] | None = None,
    response_size: int = 0,
) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    requests: list[httpx.Request] = []
    document = openapi_document or {
        "openapi": "3.1.0",
        "info": {"title": "Mock fixture", "version": "1"},
        "security": [{"FixtureBearer": []}],
        "components": {
            "securitySchemes": {
                "FixtureBearer": {"type": "http", "scheme": "bearer"},
            }
        },
        "paths": {
            "/health": {
                "get": {
                    "responses": {
                        "200": {"description": "ok"},
                        "401": {"description": "not authenticated"},
                        "403": {"description": "not authorized"},
                    }
                }
            }
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/web/config":
            content = b"x" * response_size or b"<html>fixture</html>"
            return httpx.Response(
                200,
                headers={
                    "content-type": "text/html",
                    "set-cookie": "fixture_session=not-a-secret; Path=/",
                    **(web_headers or {}),
                },
                content=content,
                request=request,
            )
        if request.url.path == "/api/openapi.json":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                content=json.dumps(document).encode(),
                request=request,
            )
        return httpx.Response(404, request=request)

    return httpx.MockTransport(handler), requests


def test_controlled_local_adapter_is_bounded_and_reports_fixture_provenance() -> None:
    transport, requests = _mock_fixture_transport(
        web_headers={
            "allow": "GET, HEAD, OPTIONS",
            "x-content-type-options": "nosniff",
            "referrer-policy": "strict-origin-when-cross-origin",
        },
        openapi_document=OPENAPI_FIXTURE,
    )
    validated_paths: list[str] = []

    def allow_fixed_only(path: str) -> None:
        if path not in LOCAL_FIXTURE_PATHS:
            raise AppError("Out of scope.", code="scope_authorization_denied", status_code=403)
        validated_paths.append(path)

    result = ControlledLocalAdapter(transport=transport).execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=allow_fixed_only,
        is_cancelled=lambda: False,
    )

    assert [request.method for request in requests] == ["GET", "GET"]
    assert [request.url.host for request in requests] == ["controlled-fixture"] * 2
    assert [request.url.path for request in requests] == list(LOCAL_FIXTURE_PATHS)
    assert validated_paths == list(LOCAL_FIXTURE_PATHS)
    assert result["execution_mode"] == "controlled_local"
    assert result["provenance"] == "controlled_local_fixture"
    assert result["request_count"] == 2
    checks = result["checks"]
    assert checks["https_enforcement"]["status"] == "not_assessed"
    assert checks["tls_certificate"]["status"] == "not_assessed"
    assert checks["hsts"]["status"] == "not_applicable"
    assert checks["openapi"]["valid"] is True
    assert checks["endpoint_inventory"][0]["method"] == "get"
    assert checks["openapi_runtime_probing"]["probed_operations"] == []
    assert [
        item["path"] for item in checks["openapi_runtime_probing"]["skipped_out_of_scope"]
    ] == ["/health", "/records/{recordId}"]
    assert checks["authentication_metadata"]["status"] == "present"
    assert checks["authentication_metadata"]["protected_operation_count"] == 1
    assert checks["access_control_metadata"]["status"] == "documented"
    assert checks["safe_http_methods"]["methods_executed"] == ["GET"]
    observation_ids = {
        item["finding_type"]
        for item in result["observations"]
    }
    assert len(result["observations"]) == 6
    assert "web.security_headers.missing" in observation_ids
    assert "rest.openapi.operation_security_unapplied" not in observation_ids
    assert any(
        str(item["affected_component"]).endswith("/api/openapi.json")
        for item in result["observations"]
    )
    assert all(
        item["check_id"] and item["check_version"] and item["observed_at"]
        for item in result["observations"]
        if item.get("check_id")
    )


def test_dispatched_controlled_local_adapter_uses_only_two_fixed_gets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport, requests = _mock_fixture_transport()
    monkeypatch.setattr(LOCAL_ADAPTER, "_transport", transport)
    validated_paths: list[str] = []

    def allow_fixed_only(path: str) -> None:
        if path not in LOCAL_FIXTURE_PATHS:
            raise AppError("Out of scope.", code="scope_authorization_denied", status_code=403)
        validated_paths.append(path)

    result = LOCAL_ADAPTER.execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=allow_fixed_only,
        is_cancelled=lambda: False,
    )

    assert [request.method for request in requests] == ["GET", "GET"]
    assert [request.url.path for request in requests] == list(LOCAL_FIXTURE_PATHS)
    assert validated_paths == list(LOCAL_FIXTURE_PATHS)
    assert result["request_count"] == 2
    assert "browser_crawl" not in result


def test_controlled_local_adapter_rejects_redirects_without_following_them() -> None:
    requests: list[httpx.Request] = []

    def redirect(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            302,
            headers={"location": "https://external.invalid/"},
            request=request,
        )

    adapter = ControlledLocalAdapter(transport=httpx.MockTransport(redirect))
    with pytest.raises(AdapterExecutionError, match="Redirects are not allowed"):
        adapter.execute(
            fixture_id=LOCAL_FIXTURE_ID,
            validate_scope=lambda _path: None,
            is_cancelled=lambda: False,
        )
    assert len(requests) == 1
    assert requests[0].url.host == "controlled-fixture"


def test_controlled_local_adapter_rejects_unallowlisted_input_and_limits_responses() -> None:
    adapter = ControlledLocalAdapter(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, request=req))
    )
    with pytest.raises(AdapterExecutionError, match="not allowlisted"):
        adapter.execute(
            fixture_id="https://external.invalid/",
            validate_scope=lambda _path: None,
            is_cancelled=lambda: False,
        )

    transport, _ = _mock_fixture_transport(response_size=64 * 1024 + 1)
    with pytest.raises(AdapterExecutionError, match="exceeded its limit"):
        ControlledLocalAdapter(transport=transport).execute(
            fixture_id=LOCAL_FIXTURE_ID,
            validate_scope=lambda _path: None,
            is_cancelled=lambda: False,
        )


def test_controlled_local_adapter_revalidates_scope_and_honors_cancellation() -> None:
    transport, requests = _mock_fixture_transport()
    adapter = ControlledLocalAdapter(transport=transport)

    def reject_path(path: str) -> None:
        if path == LOCAL_FIXTURE_PATHS[0]:
            raise AppError("Out of scope.", code="scope_authorization_denied", status_code=403)

    with pytest.raises(AppError):
        adapter.execute(
            fixture_id=LOCAL_FIXTURE_ID,
            validate_scope=reject_path,
            is_cancelled=lambda: False,
        )
    assert requests == []

    with pytest.raises(AdapterCancelled):
        adapter.execute(
            fixture_id=LOCAL_FIXTURE_ID,
            validate_scope=lambda _path: None,
            is_cancelled=lambda: True,
        )
    assert requests == []


def test_controlled_local_adapter_reports_auth_and_access_metadata_without_replay() -> None:
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Metadata-only API", "version": "1"},
        "paths": {
            "/private/{recordId}": {
                "get": {
                    "parameters": [
                        {
                            "name": "recordId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "responses": {
                        "200": {
                            "description": "response",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"id": {"type": "string"}},
                                    }
                                }
                            },
                        }
                    },
                }
            }
        },
    }
    transport, requests = _mock_fixture_transport(openapi_document=document)
    result = ControlledLocalAdapter(transport=transport).execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=lambda _path: None,
        is_cancelled=lambda: False,
    )
    checks = result["checks"]
    assert checks["authentication_metadata"]["status"] == "not_declared"
    assert checks["access_control_metadata"]["status"] == "not_documented"
    endpoint = checks["endpoint_inventory"][0]
    assert endpoint["path"] == "/private/{recordId}"
    assert endpoint["parameters"][0]["schema"] == {"type": "string"}
    assert endpoint["response_schemas"][0]["schema"]["properties"]["id"] == {
        "type": "string"
    }
    observation_types = {item["finding_type"] for item in result["observations"]}
    assert "api_auth_metadata_missing" in observation_types
    assert "api_access_control_metadata_missing" in observation_types
    assert all(
        item["metadata_only"]
        for item in result["observations"]
        if item["evidence_kind"] == "openapi_metadata"
    )
    assert [request.url.path for request in requests] == list(LOCAL_FIXTURE_PATHS)
    assert all(request.method == "GET" for request in requests)


def test_controlled_local_adapter_probes_approved_openapi_operations_safely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.services.assessment_adapters.time.sleep", lambda _seconds: None)
    requests: list[httpx.Request] = []
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Probed API", "version": "1.0.0"},
        "paths": {
            "/health": {
                "get": {"responses": {"200": {"description": "ok"}}},
                "head": {"responses": {"200": {"description": "ok"}}},
            },
            "/extra": {
                "options": {"responses": {"200": {"description": "ok"}}},
            },
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/web/config":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                content=b"<html></html>",
                request=request,
            )
        if request.url.path == "/api/openapi.json":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                content=json.dumps(document).encode(),
                request=request,
            )
        if request.url.path == "/health":
            return httpx.Response(
                200,
                headers={"content-type": "application/json", "allow": "GET, HEAD"},
                content=b'{"status":"ok"}' if request.method == "GET" else b"",
                request=request,
            )
        return httpx.Response(200, request=request)

    approved = {*LOCAL_FIXTURE_PATHS, "/health", "/extra"}

    def validate_scope(path: str) -> None:
        if path not in approved:
            raise AppError("Out of scope.", code="scope_authorization_denied", status_code=403)

    result = ControlledLocalAdapter(transport=httpx.MockTransport(handler)).execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=validate_scope,
        is_cancelled=lambda: False,
    )

    assert [(req.method, req.url.path) for req in requests] == [
        ("GET", "/web/config"),
        ("GET", "/api/openapi.json"),
        ("GET", "/health"),
        ("HEAD", "/health"),
    ]
    assert result["request_count"] == 4
    probing = result["checks"]["openapi_runtime_probing"]
    assert probing["request_budget"] == 2
    assert probing["requests_used"] == 2
    assert probing["budget_exhausted"] is True
    assert [op["method"] for op in probing["probed_operations"]] == ["GET", "HEAD"]
    assert all(op["status_code"] == 200 for op in probing["probed_operations"])
    assert result["checks"]["safe_http_methods"]["methods_executed"] == ["GET", "HEAD"]


def test_controlled_local_adapter_skips_out_of_scope_openapi_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.services.assessment_adapters.time.sleep", lambda _seconds: None)
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Scoped API", "version": "1.0.0"},
        "paths": {
            "/admin": {"get": {"responses": {"200": {"description": "admin"}}}},
            "/records/{recordId}": {
                "get": {
                    "parameters": [
                        {
                            "name": "recordId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "responses": {"200": {"description": "record"}},
                }
            },
        },
    }
    transport, requests = _mock_fixture_transport(openapi_document=document)

    def allow_fixed_only(path: str) -> None:
        if path not in LOCAL_FIXTURE_PATHS:
            raise AppError("Out of scope.", code="scope_authorization_denied", status_code=403)

    result = ControlledLocalAdapter(transport=transport).execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=allow_fixed_only,
        is_cancelled=lambda: False,
    )

    assert [req.url.path for req in requests] == list(LOCAL_FIXTURE_PATHS)
    assert result["request_count"] == 2
    probing = result["checks"]["openapi_runtime_probing"]
    assert probing["probed_operations"] == []
    assert probing["skipped_out_of_scope"] == [
        {"method": "GET", "path": "/admin", "reason": "out_of_scope"},
        {"method": "GET", "path": "/records/{recordId}", "reason": "out_of_scope"},
    ]


def test_controlled_local_adapter_never_executes_unsafe_openapi_methods(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.services.assessment_adapters.time.sleep", lambda _seconds: None)
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Unsafe Methods API", "version": "1.0.0"},
        "paths": {
            "/records": {
                "post": {"responses": {"201": {"description": "created"}}},
                "delete": {"responses": {"204": {"description": "deleted"}}},
            },
            "/health": {
                "options": {"responses": {"200": {"description": "ok"}}},
            },
        },
    }
    transport, requests = _mock_fixture_transport(openapi_document=document)
    result = ControlledLocalAdapter(transport=transport).execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=lambda _path: None,
        is_cancelled=lambda: False,
    )

    assert [(req.method, req.url.path) for req in requests] == [
        ("GET", "/web/config"),
        ("GET", "/api/openapi.json"),
        ("OPTIONS", "/health"),
    ]
    probing = result["checks"]["openapi_runtime_probing"]
    assert probing["unsupported_methods"] == [
        {"method": "POST", "path": "/records", "reason": "unsafe_http_method"},
        {"method": "DELETE", "path": "/records", "reason": "unsafe_http_method"},
    ]
    assert [op["method"] for op in probing["probed_operations"]] == ["OPTIONS"]


def test_controlled_local_adapter_rejects_redirects_during_openapi_probing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.services.assessment_adapters.time.sleep", lambda _seconds: None)
    requests: list[httpx.Request] = []
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Redirect API", "version": "1.0.0"},
        "paths": {
            "/health": {"get": {"responses": {"200": {"description": "ok"}}}},
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/web/config":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                content=b"<html></html>",
                request=request,
            )
        if request.url.path == "/api/openapi.json":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                content=json.dumps(document).encode(),
                request=request,
            )
        return httpx.Response(
            302,
            headers={"location": "https://external.invalid/"},
            request=request,
        )

    adapter = ControlledLocalAdapter(transport=httpx.MockTransport(handler))
    with pytest.raises(AdapterExecutionError, match="Redirects are not allowed"):
        adapter.execute(
            fixture_id=LOCAL_FIXTURE_ID,
            validate_scope=lambda _path: None,
            is_cancelled=lambda: False,
        )
    assert [req.url.path for req in requests] == ["/web/config", "/api/openapi.json", "/health"]


def test_local_dispatch_payload_rejects_arbitrary_destinations() -> None:
    payload = {
        "run_id": str(uuid4()),
        "plan_hash": "a" * 64,
        "fixture_id": LOCAL_FIXTURE_ID,
        "correlation_id": "correlation-123",
        "attempt_number": 1,
        "url": "https://external.invalid/",
    }
    with pytest.raises(ValueError, match="shape is invalid"):
        validate_controlled_local_run_payload(payload)


def _seed_controlled_local_assessment(
    db: Session,
) -> tuple[User, str, User, str, Assessment]:
    analyst, analyst_token = _make_user_token(
        db, email=f"local-analyst-{uuid4().hex}@recontact.dev", role=UserRole.ANALYST
    )
    admin, admin_token = _make_user_token(
        db, email=f"local-admin-{uuid4().hex}@recontact.dev", role=UserRole.ADMIN
    )
    target = Target(
        name=f"Local Fixture Target {uuid4().hex[:8]}",
        target_type=TargetType.HYBRID,
        base_url="https://not-contacted.example",
        lab_reference="controlled-local-fixture",
        authorization_reference="local-fixture-authorization",
        authorization_confirmed=True,
        status=TargetStatus.ACTIVE,
        created_by=admin.id,
    )
    db.add(target)
    db.flush()
    policy = ScopePolicy(
        target_id=target.id,
        version=1,
        allowed_lab_identifiers=[LOCAL_FIXTURE_SCOPE_IDENTIFIER],
        allowed_path_prefixes=["/web", "/api"],
        excluded_paths=[],
        max_requests_per_sec=2,
        authorization_status=ScopeAuthorizationStatus.APPROVED,
        policy_status=ScopePolicyStatus.ACTIVE,
        expires_at=datetime.now(UTC) + timedelta(days=2),
        created_by=admin.id,
    )
    db.add(policy)
    db.flush()
    assessment = Assessment(
        target_id=target.id,
        scope_policy_id=policy.id,
        name=f"Controlled Local Assessment {uuid4().hex[:8]}",
        assessment_type=AssessmentType.HYBRID,
        status=AssessmentStatus.APPROVED,
        created_by=admin.id,
        approved_by=admin.id,
        approved_at=datetime.now(UTC),
    )
    db.add(assessment)
    db.flush()
    authorization = AssessmentAuthorization(
        assessment_id=assessment.id,
        authorization_reference="LOCAL-FIXTURE-AUTH",
        evidence_reference="local-fixture-approval-001",
        authorized_party="Local Test Owner",
        purpose="Controlled-local fixture verification only",
        valid_from=datetime.now(UTC) - timedelta(minutes=5),
        valid_until=datetime.now(UTC) + timedelta(days=2),
        authorized_hostnames=["controlled-fixture"],
        evidence_metadata={"type": "local_fixture_consent"},
        status=AuthorizationStatus.APPROVED,
        ownership_verification_status=OwnershipVerificationStatus.VERIFIED,
        created_by=analyst.id,
        reviewed_by=admin.id,
        reviewed_at=datetime.now(UTC),
    )
    db.add(authorization)
    db.flush()
    return analyst, analyst_token, admin, admin_token, assessment


def test_controlled_local_run_rejects_non_fixture_authorization(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    analyst, analyst_token, _admin, _admin_token, assessment = _seed_controlled_local_assessment(
        pg_session
    )
    authorization = pg_session.scalar(
        select(AssessmentAuthorization).where(
            AssessmentAuthorization.assessment_id == assessment.id
        )
    )
    assert authorization is not None
    authorization.evidence_metadata = {"type": "authorization_letter"}
    pg_session.flush()

    response = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={
            "execution_mode": "controlled_local",
            "local_fixture_id": LOCAL_FIXTURE_ID,
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "scope_authorization_denied"


def test_controlled_local_run_approval_dispatch_findings_and_snapshot(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    (
        _analyst,
        analyst_token,
        admin,
        admin_token,
        assessment,
    ) = _seed_controlled_local_assessment(pg_session)

    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={
            "execution_mode": "controlled_local",
            "local_fixture_id": LOCAL_FIXTURE_ID,
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201, created.text
    run_id = created.json()["id"]
    assert created.json()["adapter_id"] == "controlled-local.metadata.v1"

    submitted = pg_client.post(
        f"/api/v1/runs/{run_id}/submit",
        json={"rationale": "Submit controlled fixture run"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200, submitted.text
    approved = pg_client.post(
        f"/api/v1/runs/{run_id}/approve",
        json={"decision": "approve", "rationale": "Independent fixture scope approval"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200, approved.text

    dispatched = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": f"local-dispatch-{uuid4().hex[:12]}",
            "expected_revision": approved.json()["revision"],
            "plan_hash": approved.json()["plan_hash"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dispatched.status_code == 202, dispatched.text
    assert dispatched.json()["dispatch"]["task_name"] == "controlled_local.run"
    outbox = pg_session.scalar(select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id))
    assert outbox is not None

    class Published:
        id = "controlled-local-test-message"

    class FakeCelery:
        def send_task(
            self, *, name: str, kwargs: dict[str, object], **_kwargs: object
        ) -> Published:
            assert name == "controlled_local.run"
            assert kwargs["fixture_id"] == LOCAL_FIXTURE_ID
            assert "url" not in kwargs
            return Published()

    result = OutboxDispatcher(pg_session, app=FakeCelery()).dispatch_pending()
    assert result.dispatched == 1

    transport, requests = _mock_fixture_transport(
        web_headers={
            "allow": "GET, HEAD, OPTIONS",
            "x-content-type-options": "nosniff",
            "referrer-policy": "strict-origin-when-cross-origin",
        },
        openapi_document=OPENAPI_FIXTURE,
    )

    class FixtureBrowserCrawler:
        def execute(self, *, validate_scope, is_cancelled):
            assert not is_cancelled()
            pages = ["/web/config", "/api/openapi.json"]
            for path in pages:
                validate_scope(path)
            return {
                "provenance": "controlled_local_fixture",
                "start_path": pages[0],
                "pages": [{"path": path, "title": None, "status": 200} for path in pages],
                "request_count": 2,
                "page_limit": 2,
                "request_limit": 2,
                "depth_limit": 1,
                "redirects_followed": 0,
                "external_links_followed": 0,
                "observations": [
                    {
                        "source_record_id": "browser-fixture-page",
                        "title": "Controlled-local browser inventory: /web/config",
                        "description": "Informational inventory from the local fixture.",
                        "severity": "info",
                        "category": "security_configuration",
                        "affected_component": "/web/config",
                        "confidence": "tentative",
                        "confidence_basis": "Visited by the local-fixture browser.",
                        "evidence_reference": "controlled-browser-fixture-page",
                        "evidence_description": "The browser received HTTP 200 for /web/config.",
                        "remediation_guidance": "No remediation is implied by this record.",
                    }
                ],
            }

    summary = execute_controlled_local_run(
        pg_session,
        outbox.payload,
        adapter=ControlledLocalAdapter(
            transport=transport,
            browser_crawler=FixtureBrowserCrawler(),
        ),
        commit_progress=False,
    )
    assert summary["status"] == "completed", summary
    assert summary["execution_mode"] == "controlled_local"
    assert summary["request_count"] == 4
    assert summary["checks"]["authentication_metadata"]["status"] == "present"
    assert summary["checks"]["access_control_metadata"]["status"] == "documented"
    assert any(
        endpoint["path"] == "/records/{recordId}"
        for endpoint in summary["checks"]["endpoint_inventory"]
    )
    assert [page["path"] for page in summary["browser_crawl"]["pages"]] == [
        "/web/config",
        "/api/openapi.json",
    ]
    assert {request.url.host for request in requests} == {"controlled-fixture"}

    replay = execute_controlled_local_run(
        pg_session,
        outbox.payload,
        adapter=ControlledLocalAdapter(
            transport=httpx.MockTransport(lambda req: httpx.Response(500, request=req))
        ),
        commit_progress=False,
    )
    assert replay == summary

    findings = list(
        pg_session.scalars(select(Finding).where(Finding.assessment_id == assessment.id)).all()
    )
    evidence = list(
        pg_session.scalars(
            select(FindingEvidence).where(
                FindingEvidence.finding_id.in_([item.id for item in findings])
            )
        ).all()
    )
    assert len(findings) == 7
    assert all(item.workspace_id == assessment.workspace_id for item in findings)
    assert all(item.execution_mode == "controlled_local" for item in findings)
    assert len(evidence) == 7
    assert all(item.workspace_id == assessment.workspace_id for item in evidence)
    assert all(item.execution_mode == "controlled_local" for item in evidence)
    sources = list(
        pg_session.scalars(
            select(FindingSource).where(
                FindingSource.assessment_id == assessment.id
            )
        ).all()
    )
    assert len(sources) == len(findings)
    assert all(item.workspace_id == assessment.workspace_id for item in sources)
    persisted_check_ids = {item.check_id for item in findings if item.check_id}
    assert {
        "web.security_headers.missing",
        "rest.openapi.operation_security_unapplied",
    }.issubset(persisted_check_ids)
    assert persisted_check_ids.issubset(
        {item.check_id for item in evidence if item.check_id}
    )
    assert all(
        item.check_version and item.observed_at and item.affected_url
        for item in findings
        if item.check_id
    )

    assessment.status = AssessmentStatus.COMPLETED
    assessment.completed_at = datetime.now(UTC)
    pg_session.flush()
    snapshot = SnapshotService(pg_session).create_completed_snapshot(assessment, admin)
    assert snapshot.aggregate_payload["execution_modes"] == {"controlled_local": 1}
    run_history = snapshot.aggregate_payload["execution_runs"][0]
    assert run_history["api_metadata"]["authentication_metadata"]["status"] == "present"
    assert run_history["api_metadata"]["access_control_metadata"]["status"] == "documented"
    assert run_history["api_metadata"]["endpoint_count"] == 2
    assert len(run_history["api_metadata"]["endpoints"]) == 2
    report = ReportService(pg_session)._build_document(assessment, snapshot, "technical")
    assert report["execution"]["runs"][0]["provenance"] == "controlled_local_fixture"
    assert report["execution"]["runs"][0]["api_metadata"] == run_history["api_metadata"]
    assert all(item["execution_mode"] == "controlled_local" for item in report["findings"])


def _create_stale_controlled_run(
    pg_client: TestClient,
    pg_session: Session,
) -> tuple[str, str, User, Assessment]:
    analyst, analyst_token, admin, admin_token, assessment = _seed_controlled_local_assessment(
        pg_session
    )
    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={
            "execution_mode": "controlled_local",
            "local_fixture_id": LOCAL_FIXTURE_ID,
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201, created.text
    run_id = created.json()["id"]
    run = pg_session.get(AssessmentRun, UUID(run_id))
    assert run is not None
    run.status = AssessmentRunStatus.RUNNING
    run.started_at = datetime.now(UTC) - timedelta(minutes=5)
    run.deadline_at = datetime.now(UTC) - timedelta(minutes=4)
    pg_session.flush()
    return run_id, admin_token, admin, assessment


class _IdleWorkerInspector:
    def active(self) -> dict[str, list[dict[str, object]]]:
        return {"controlled-local-test-worker": []}

    def reserved(self) -> dict[str, list[dict[str, object]]]:
        return {"controlled-local-test-worker": []}

    def scheduled(self) -> dict[str, list[dict[str, object]]]:
        return {"controlled-local-test-worker": []}


def test_admin_recovers_expired_inactive_controlled_local_run_with_audit(
    pg_client: TestClient,
    pg_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api.v1 import assessment_runs as assessment_runs_api

    run_id, admin_token, admin, _assessment = _create_stale_controlled_run(
        pg_client, pg_session
    )
    monkeypatch.setattr(
        assessment_runs_api.celery_app.control,
        "inspect",
        lambda **_kwargs: _IdleWorkerInspector(),
    )

    recovered = pg_client.post(
        f"/api/v1/runs/{run_id}/recover-stale",
        json={"reason": "Worker exited after the run deadline."},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert recovered.status_code == 200, recovered.text
    body = recovered.json()
    assert body["status"] == "failed"
    assert body["failure_code"] == "worker_lost_after_deadline"
    assert body["result_summary"]["request_count"] is None
    assert body["result_summary"]["network_interaction"] == "unknown"

    event = pg_session.scalar(
        select(RunEvent).where(
            RunEvent.run_id == UUID(run_id),
            RunEvent.event_type == "run.stale_recovered",
        )
    )
    assert event is not None
    assert event.actor_id == admin.id
    assert event.previous_status == AssessmentRunStatus.RUNNING
    assert event.new_status == AssessmentRunStatus.FAILED

    audit = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "run.stale_recovered",
            AuditLog.resource_id == run_id,
        )
    )
    assert audit is not None
    assert audit.actor_id == admin.id
    assert audit.outcome == AuditOutcome.SUCCESS


def test_admin_stale_recovery_rejects_a_worker_task_for_the_run(
    pg_client: TestClient,
    pg_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api.v1 import assessment_runs as assessment_runs_api

    run_id, admin_token, _admin, _assessment = _create_stale_controlled_run(
        pg_client, pg_session
    )

    class ActiveWorkerInspector(_IdleWorkerInspector):
        def active(self) -> dict[str, list[dict[str, object]]]:
            return {
                "controlled-local-test-worker": [
                    {
                        "name": "controlled_local.run",
                        "args": "[]",
                        "kwargs": {"run_id": run_id},
                    }
                ]
            }

    monkeypatch.setattr(
        assessment_runs_api.celery_app.control,
        "inspect",
        lambda **_kwargs: ActiveWorkerInspector(),
    )

    recovered = pg_client.post(
        f"/api/v1/runs/{run_id}/recover-stale",
        json={"reason": "Worker activity must prevent stale recovery."},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert recovered.status_code == 409, recovered.text
    assert recovered.json()["error"]["code"] == "run_worker_active"
    run = pg_session.get(AssessmentRun, UUID(run_id))
    assert run is not None
    assert run.status == AssessmentRunStatus.RUNNING
