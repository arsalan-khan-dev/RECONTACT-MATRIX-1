"""Controlled-local adapter and end-to-end execution regression tests."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import (
    Assessment,
    AssessmentAuthorization,
    AssessmentStatus,
    AssessmentType,
    AuthorizationStatus,
    Finding,
    FindingEvidence,
    OwnershipVerificationStatus,
    RunDispatchOutbox,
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
        "paths": {"/health": {"get": {"responses": {"200": {"description": "ok"}}}}},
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
        }
    )
    validated_paths: list[str] = []
    result = ControlledLocalAdapter(transport=transport).execute(
        fixture_id=LOCAL_FIXTURE_ID,
        validate_scope=validated_paths.append,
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
    assert checks["safe_http_methods"]["methods_executed"] == ["GET"]
    assert len(result["observations"]) == 3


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
        status=AuthorizationStatus.APPROVED,
        ownership_verification_status=OwnershipVerificationStatus.VERIFIED,
        created_by=analyst.id,
        reviewed_by=admin.id,
        reviewed_at=datetime.now(UTC),
    )
    db.add(authorization)
    db.flush()
    return analyst, analyst_token, admin, admin_token, assessment


def test_controlled_local_run_approval_dispatch_findings_and_snapshot(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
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
        }
    )
    summary = execute_controlled_local_run(
        pg_session,
        outbox.payload,
        adapter=ControlledLocalAdapter(transport=transport),
        commit_progress=False,
    )
    assert summary["status"] == "completed"
    assert summary["execution_mode"] == "controlled_local"
    assert summary["request_count"] == 2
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
    assert len(findings) == 3
    assert all(item.execution_mode == "controlled_local" for item in findings)
    assert len(evidence) == 3
    assert all(item.execution_mode == "controlled_local" for item in evidence)

    assessment.status = AssessmentStatus.COMPLETED
    assessment.completed_at = datetime.now(UTC)
    pg_session.flush()
    snapshot = SnapshotService(pg_session).create_completed_snapshot(assessment, admin)
    assert snapshot.aggregate_payload["execution_modes"] == {"controlled_local": 1}
    report = ReportService(pg_session)._build_document(assessment, snapshot, "technical")
    assert report["execution"]["runs"][0]["provenance"] == "controlled_local_fixture"
    assert all(item["execution_mode"] == "controlled_local" for item in report["findings"])
