"""Milestone B1 PostgreSQL and API tests for the assessment run foundation."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ServiceUnavailableError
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
    RunApproval,
    RunDispatchAttempt,
    RunDispatchOutbox,
    RunDispatchStatus,
    RunEvent,
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
    Target,
    TargetStatus,
    TargetType,
    UserRole,
)
from app.models.finding import Finding
from app.models.finding_evidence import FindingEvidence
from app.models.security_intelligence import OwnershipVerificationStatus
from app.schemas.run_dispatch import RunDispatchRequest
from app.services.assessment_run_service import AssessmentRunService
from app.services.authorized_config_contract import AUTHORIZED_CONFIG_ADAPTER_ID
from app.services.authorized_config_run_executor import execute_authorized_config_run
from app.services.run_dispatch_service import RunDispatchService
from app.workers.outbox_dispatcher import OutboxDispatcher
from app.workers.synthetic_tasks import synthetic_run
from tests.conftest import make_test_settings
from tests.test_targets_api import _make_user_token


def _seed_approved_assessment(db: Session) -> tuple[Target, ScopePolicy, Assessment]:
    admin, _ = _make_user_token(
        db, email=f"run-seed-{datetime.now(UTC).timestamp()}@recontact.dev", role=UserRole.ADMIN
    )
    target = Target(
        name=f"Run-Lab-{datetime.now(UTC).timestamp()}",
        target_type=TargetType.HYBRID,
        base_url="http://juice-shop:3000",
        lab_reference="docker-lab-juice-shop",
        authorization_reference="LAB-AUTH-RUN",
        authorization_confirmed=True,
        status=TargetStatus.ACTIVE,
        created_by=admin.id,
    )
    db.add(target)
    db.flush()

    policy = ScopePolicy(
        target_id=target.id,
        version=1,
        allowed_lab_identifiers=["juice-shop:3000"],
        allowed_path_prefixes=["/rest"],
        excluded_paths=[],
        max_requests_per_sec=2,
        authorization_status=ScopeAuthorizationStatus.APPROVED,
        policy_status=ScopePolicyStatus.ACTIVE,
        expires_at=datetime.now(UTC) + timedelta(days=7),
        created_by=admin.id,
    )
    db.add(policy)
    db.flush()

    assessment = Assessment(
        target_id=target.id,
        scope_policy_id=policy.id,
        name=f"Run Assessment {datetime.now(UTC).timestamp()}",
        assessment_type=AssessmentType.API,
        status=AssessmentStatus.APPROVED,
        created_by=admin.id,
        approved_by=admin.id,
        approved_at=datetime.now(UTC),
    )
    db.add(assessment)
    db.flush()
    authorization = AssessmentAuthorization(
        assessment_id=assessment.id,
        authorization_reference=f"SYNTH-AUTH-{datetime.now(UTC).timestamp()}",
        authorized_party="Synthetic Verification Team",
        purpose="Synthetic lifecycle verification only",
        valid_from=datetime.now(UTC) - timedelta(minutes=5),
        valid_until=datetime.now(UTC) + timedelta(days=7),
        status=AuthorizationStatus.APPROVED,
        created_by=admin.id,
        reviewed_by=admin.id,
        reviewed_at=datetime.now(UTC),
    )
    db.add(authorization)
    db.flush()
    return target, policy, assessment


def _seed_authorized_config_assessment(
    db: Session,
) -> tuple[Target, ScopePolicy, Assessment, str, str]:
    suffix = uuid4().hex
    analyst, analyst_token = _make_user_token(
        db, email=f"config-maker-{suffix}@recontact.dev", role=UserRole.ANALYST
    )
    admin, admin_token = _make_user_token(
        db, email=f"config-checker-{suffix}@recontact.dev", role=UserRole.ADMIN
    )
    hostname = "authorized-example.test"
    target = Target(
        name=f"Authorized Config Target {suffix}",
        target_type=TargetType.WEB,
        base_url=f"https://{hostname}/",
        lab_reference="",
        authorization_reference="AUTH-CONFIG-TEST",
        authorization_confirmed=True,
        status=TargetStatus.ACTIVE,
        created_by=analyst.id,
    )
    db.add(target)
    db.flush()
    policy = ScopePolicy(
        target_id=target.id,
        version=1,
        allowed_lab_identifiers=[],
        allowed_hostnames=[hostname],
        allowed_path_prefixes=["/"],
        excluded_paths=[],
        max_requests_per_sec=1,
        authorization_status=ScopeAuthorizationStatus.APPROVED,
        policy_status=ScopePolicyStatus.ACTIVE,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        created_by=analyst.id,
    )
    db.add(policy)
    db.flush()
    assessment = Assessment(
        target_id=target.id,
        scope_policy_id=policy.id,
        name=f"Authorized Config Assessment {suffix}",
        assessment_type=AssessmentType.WEB,
        status=AssessmentStatus.APPROVED,
        created_by=analyst.id,
        approved_by=admin.id,
        approved_at=datetime.now(UTC),
    )
    db.add(assessment)
    db.flush()
    db.add(
        AssessmentAuthorization(
            assessment_id=assessment.id,
            authorization_reference=f"AUTH-CONFIG-{suffix}",
            evidence_reference=f"evidence-{suffix[:20]}",
            authorized_hostnames=[hostname],
            evidence_metadata={"type": "domain_control"},
            authorized_party="Authorized Test Organization",
            purpose="Passive HTTPS configuration verification test",
            valid_from=datetime.now(UTC) - timedelta(minutes=1),
            valid_until=datetime.now(UTC) + timedelta(hours=1),
            status=AuthorizationStatus.APPROVED,
            ownership_verification_status=OwnershipVerificationStatus.VERIFIED,
            created_by=analyst.id,
            reviewed_by=admin.id,
            reviewed_at=datetime.now(UTC),
        )
    )
    db.flush()
    return target, policy, assessment, analyst_token, admin_token


def test_run_create_submit_approval_lifecycle_idempotency_and_audit(
    pg_client: TestClient, pg_session: Session
) -> None:
    _, analyst_token = _make_user_token(
        pg_session, email="run-analyst@recontact.dev", role=UserRole.ANALYST
    )
    _, admin_token = _make_user_token(
        pg_session, email="run-admin@recontact.dev", role=UserRole.ADMIN
    )
    target, policy, assessment = _seed_approved_assessment(pg_session)

    payload = {
        "profile_id": "synthetic_api",
        "profile_version": "1",
        "synthetic_fixture_id": "fixture-001",
        "idempotency_key": "run-idempotency-001",
    }
    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json=payload,
        headers={
            "Authorization": f"Bearer {analyst_token}",
            "X-Request-ID": "run-correlation-001",
        },
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    assert created.json()["status"] == "draft"
    assert created.json()["revision"] == 1
    assert len(created.json()["plan_hash"]) == 64
    assert created.json()["correlation_id"] == "run-correlation-001"

    repeated = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json=payload,
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == run_id

    submitted = pg_client.post(
        f"/api/v1/runs/{run_id}/submit",
        json={"rationale": "Synthetic lifecycle test"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "pending_approval"
    assert submitted.json()["revision"] == 2

    stale = pg_client.post(
        f"/api/v1/runs/{run_id}/submit",
        json={"rationale": "Stale test"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "invalid_run_transition"

    approved = pg_client.post(
        f"/api/v1/runs/{run_id}/approval",
        json={
            "decision": "approve",
            "rationale": "Independent synthetic approval",
            "plan_hash": created.json()["plan_hash"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["revision"] == 3

    detail = pg_client.get(
        f"/api/v1/runs/{run_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["assessment_name"] == assessment.name
    assert detail.json()["target_name"] == target.name
    assert detail.json()["latest_approval"]["decision"] == "approved"

    events = pg_client.get(
        f"/api/v1/runs/{run_id}/events",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert events.status_code == 200
    assert [item["event_type"] for item in events.json()["items"]] == [
        "run.created",
        "run.submitted",
        "run.approved",
    ]

    listed = pg_client.get(
        f"/api/v1/runs?assessment_id={assessment.id}&status=approved",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    assert run.scope_policy_id == policy.id
    assert pg_session.scalar(select(RunApproval).where(RunApproval.run_id == run_id)) is not None
    assert pg_session.scalar(select(RunEvent).where(RunEvent.run_id == run_id)) is not None
    audit_events = {
        row.event_type
        for row in pg_session.scalars(select(AuditLog).where(AuditLog.resource_id == run_id)).all()
    }
    assert {"run.created", "run.submitted", "run.approved"}.issubset(audit_events)


def test_run_maker_checker_stale_rejection_and_scope_expiry(
    pg_client: TestClient, pg_session: Session
) -> None:
    _, analyst_token = _make_user_token(
        pg_session, email="maker-analyst@recontact.dev", role=UserRole.ANALYST
    )
    _, admin_token = _make_user_token(
        pg_session, email="maker-admin@recontact.dev", role=UserRole.ADMIN
    )
    target, policy, assessment = _seed_approved_assessment(pg_session)

    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={"idempotency_key": "maker-checker-key-001"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201
    run_id = created.json()["id"]

    submitted = pg_client.post(
        f"/api/v1/runs/{run_id}/submit",
        json={"rationale": "Submit by maker"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200

    stale = pg_client.post(
        f"/api/v1/runs/{run_id}/approval",
        json={
            "decision": "approve",
            "rationale": "Stale plan approval",
            "expected_revision": 1,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "stale_resource"

    rejected = pg_client.post(
        f"/api/v1/runs/{run_id}/approval",
        json={"decision": "reject", "rationale": "Reject for synthetic review"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    assert run.status == AssessmentRunStatus.REJECTED

    policy.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    pg_session.flush()
    expired_assessment_payload = {
        "idempotency_key": "expired-run-key-001",
    }
    expired = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json=expired_assessment_payload,
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert expired.status_code == 409


def _create_approved_run_for_dispatch(
    pg_client: TestClient,
    pg_session: Session,
) -> tuple[str, str, str]:
    _, analyst_token = _make_user_token(
        pg_session, email="dispatch-analyst@recontact.dev", role=UserRole.ANALYST
    )
    _, admin_token = _make_user_token(
        pg_session, email="dispatch-admin@recontact.dev", role=UserRole.ADMIN
    )
    _, _, assessment = _seed_approved_assessment(pg_session)
    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={"idempotency_key": "dispatch-run-key-001"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    submitted = pg_client.post(
        f"/api/v1/runs/{run_id}/submit",
        json={"rationale": "Submit synthetic dispatch plan"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200
    approved = pg_client.post(
        f"/api/v1/runs/{run_id}/approval",
        json={
            "decision": "approve",
            "rationale": "Independent synthetic dispatch approval",
            "plan_hash": created.json()["plan_hash"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200
    return run_id, admin_token, created.json()["plan_hash"]


def test_approved_run_dispatch_is_transactional_and_idempotent(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    _, viewer_token = _make_user_token(
        pg_session, email="dispatch-viewer@recontact.dev", role=UserRole.VIEWER
    )
    denied = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "dispatch-denied-key",
            "expected_revision": 3,
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert denied.status_code == 403
    assert pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "auth.workspace_access_denied",
            AuditLog.resource_id == str(pg_session.info["acceptance_workspace_id"]),
        )
    ) is not None

    payload = {
        "idempotency_key": "dispatch-initial-key-001",
        "expected_revision": 3,
        "plan_hash": plan_hash,
    }
    headers = {"Authorization": f"Bearer {admin_token}"}
    queued = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json=payload,
        headers=headers,
    )
    assert queued.status_code == 202
    body = queued.json()
    assert body["run_status"] == "queued"
    assert body["run_revision"] == 4
    assert body["dispatch"]["status"] == "pending"
    assert body["dispatch"]["attempt_count"] == 1
    assert body["dispatch"]["attempts"][0]["idempotency_key"] == payload["idempotency_key"]

    repeated = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json=payload,
        headers=headers,
    )
    assert repeated.status_code == 202
    assert repeated.json()["dispatch"]["id"] == body["dispatch"]["id"]
    assert len(repeated.json()["dispatch"]["attempts"]) == 1

    run = pg_session.scalar(select(AssessmentRun).where(AssessmentRun.id == run_id))
    outbox = pg_session.scalar(
        select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
    )
    assert run is not None
    assert outbox is not None
    assert run.current_attempt == 0
    assert run.started_at is None
    assert set(outbox.payload) == {
        "run_id",
        "workspace_id",
        "plan_hash",
        "profile_id",
        "profile_version",
        "correlation_id",
        "attempt_number",
    }
    assert "base_url" not in outbox.payload
    assert "target_id" not in outbox.payload
    assert outbox.task_name == "synthetic.run"
    assert pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "run.dispatch.queued",
            AuditLog.resource_id == run_id,
            AuditLog.outcome == AuditOutcome.SUCCESS,
        )
    ) is not None


def test_synthetic_worker_persists_run_events_and_bounded_result(
    pg_client: TestClient,
    pg_session: Session,
    monkeypatch,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    dispatched = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "synthetic-worker-dispatch",
            "expected_revision": 3,
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dispatched.status_code == 202
    outbox = pg_session.scalar(
        select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
    )
    assert outbox is not None

    class FakePublisher:
        def __init__(self) -> None:
            self.calls = []

        def send_task(self, **kwargs):
            self.calls.append(kwargs)
            return type("Published", (), {"id": kwargs["task_id"]})()

    publisher = FakePublisher()
    dispatch_result = OutboxDispatcher(pg_session, app=publisher).dispatch_pending()
    assert dispatch_result.dispatched == 1
    assert publisher.calls[0]["name"] == "synthetic.run"
    assert publisher.calls[0]["kwargs"] == outbox.payload

    monkeypatch.setattr(pg_session, "close", lambda: None)
    monkeypatch.setattr(
        "app.workers.synthetic_tasks.get_session_factory",
        lambda: lambda: pg_session,
    )
    result = synthetic_run.run(**outbox.payload)

    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    assert run.status == AssessmentRunStatus.COMPLETED
    assert run.result_summary == result
    assert result["target_interaction"] is False
    assert result["findings_created"] == 0
    events = list(
        pg_session.scalars(
            select(RunEvent)
            .where(RunEvent.run_id == run_id)
            .order_by(RunEvent.sequence_no.asc())
        ).all()
    )
    assert [event.event_type for event in events[-3:]] == [
        "run.started",
        "run.progress",
        "run.completed",
    ]
    assert events[-1].payload["result_summary"] == result


def test_synthetic_worker_honors_pause_and_resume(
    pg_client: TestClient,
    pg_session: Session,
    monkeypatch,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    dispatched = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "synthetic-pause-worker-dispatch",
            "expected_revision": 3,
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dispatched.status_code == 202
    outbox = pg_session.scalar(
        select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
    )
    assert outbox is not None
    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    run.status = AssessmentRunStatus.PAUSED
    pg_session.flush()

    def resume_during_sleep(_seconds: float) -> None:
        run.status = AssessmentRunStatus.RUNNING
        pg_session.flush()

    monkeypatch.setattr("app.workers.synthetic_tasks.time.sleep", resume_during_sleep)
    monkeypatch.setattr(pg_session, "close", lambda: None)
    monkeypatch.setattr(
        "app.workers.synthetic_tasks.get_session_factory",
        lambda: lambda: pg_session,
    )

    result = synthetic_run.run(**outbox.payload)
    assert result["status"] == "completed", result
    pg_session.refresh(run)
    assert run.status == AssessmentRunStatus.COMPLETED
    event_types = [
        event.event_type
        for event in pg_session.scalars(
            select(RunEvent)
            .where(RunEvent.run_id == run_id)
            .order_by(RunEvent.sequence_no.asc())
        ).all()
    ]
    assert "run.started" in event_types
    assert "run.completed" in event_types


def test_synthetic_worker_honors_cancellation(
    pg_client: TestClient,
    pg_session: Session,
    monkeypatch,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    dispatched = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "synthetic-cancel-worker-dispatch",
            "expected_revision": 3,
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dispatched.status_code == 202
    outbox = pg_session.scalar(
        select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
    )
    assert outbox is not None
    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    run.status = AssessmentRunStatus.CANCELLING
    pg_session.flush()

    monkeypatch.setattr(pg_session, "close", lambda: None)
    monkeypatch.setattr(
        "app.workers.synthetic_tasks.get_session_factory",
        lambda: lambda: pg_session,
    )

    result = synthetic_run.run(**outbox.payload)
    assert result["status"] == "cancelled"
    pg_session.refresh(run)
    assert run.status == AssessmentRunStatus.CANCELLED


def test_synthetic_worker_rechecks_cancellation_before_completion(
    pg_client: TestClient,
    pg_session: Session,
    monkeypatch,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    dispatched = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "synthetic-race-worker-dispatch",
            "expected_revision": 3,
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dispatched.status_code == 202
    outbox = pg_session.scalar(
        select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
    )
    assert outbox is not None
    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None

    original_revalidate = AssessmentRunService.revalidate_run

    def cancel_during_revalidation(self, current_run):
        original_revalidate(self, current_run)
        current_run.status = AssessmentRunStatus.CANCELLING
        pg_session.flush()

    monkeypatch.setattr(
        AssessmentRunService,
        "revalidate_run",
        cancel_during_revalidation,
    )
    monkeypatch.setattr(pg_session, "close", lambda: None)
    monkeypatch.setattr(
        "app.workers.synthetic_tasks.get_session_factory",
        lambda: lambda: pg_session,
    )

    result = synthetic_run.run(**outbox.payload)
    assert result["status"] == "cancelled"
    pg_session.refresh(run)
    assert run.status == AssessmentRunStatus.CANCELLED


def test_dispatch_recovery_is_bounded_revalidated_and_audited(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    headers = {"Authorization": f"Bearer {admin_token}"}
    initial = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "dispatch-retry-initial",
            "expected_revision": 3,
            "plan_hash": plan_hash,
        },
        headers=headers,
    )
    assert initial.status_code == 202
    dispatch_id = initial.json()["dispatch"]["id"]
    service = RunDispatchService(
        pg_session,
        workspace_id=pg_session.info["acceptance_workspace_id"],
    )
    failed = service.record_delivery_failure(
        dispatch_id,
        failure_code="broker_unavailable",
        retryable=True,
    )
    assert failed.status == RunDispatchStatus.RETRY_WAIT

    outbox = pg_session.get(RunDispatchOutbox, dispatch_id)
    run = pg_session.get(AssessmentRun, run_id)
    assert outbox is not None
    assert run is not None
    outbox.available_at = datetime.now(UTC) - timedelta(seconds=1)
    pg_session.flush()

    payload = {
        "idempotency_key": "dispatch-recovery-key-001",
        "expected_revision": run.revision,
        "plan_hash": plan_hash,
        "reason": "Retry after transient queue transport failure",
    }
    policy = pg_session.get(ScopePolicy, run.scope_policy_id)
    assert policy is not None
    policy.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    pg_session.flush()
    blocked = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch/recover",
        json=payload,
        headers=headers,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "scope_authorization_denied"
    outbox = pg_session.get(RunDispatchOutbox, dispatch_id)
    run = pg_session.get(AssessmentRun, run_id)
    assert outbox is not None
    assert run is not None
    assert outbox.status == RunDispatchStatus.BLOCKED
    policy.expires_at = datetime.now(UTC) + timedelta(days=7)
    payload["expected_revision"] = run.revision
    pg_session.flush()

    recovered = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch/recover",
        json=payload,
        headers=headers,
    )
    assert recovered.status_code == 202
    body = recovered.json()
    assert body["run_status"] == "queued"
    assert body["dispatch"]["status"] == "pending"
    assert body["dispatch"]["attempt_count"] == 2
    assert body["dispatch"]["attempts"][1]["request_type"] == "retry"
    assert body["dispatch"]["attempts"][1]["retry_of_attempt_id"] == body["dispatch"][
        "attempts"
    ][0]["id"]

    repeated = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch/recover",
        json=payload,
        headers=headers,
    )
    assert repeated.status_code == 202
    assert len(repeated.json()["dispatch"]["attempts"]) == 2
    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    assert run.current_attempt == 0
    assert pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "run.dispatch.retry_queued",
            AuditLog.resource_id == run_id,
            AuditLog.outcome == AuditOutcome.SUCCESS,
        )
    ) is not None
    assert len(
        pg_session.scalars(
            select(RunDispatchAttempt).where(
                RunDispatchAttempt.outbox_id == dispatch_id
            )
        ).all()
    ) == 2


def test_dispatch_denies_stale_scope_and_persists_strict_audit(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    run = pg_session.scalar(select(AssessmentRun).where(AssessmentRun.id == run_id))
    assert run is not None
    policy = pg_session.get(ScopePolicy, run.scope_policy_id)
    assert policy is not None
    policy.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    pg_session.flush()

    denied = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "dispatch-expired-scope",
            "expected_revision": run.revision,
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "scope_authorization_denied"
    assert pg_session.scalar(
        select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
    ) is None
    assert pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "run.dispatch.denied",
            AuditLog.resource_id == run_id,
            AuditLog.outcome == AuditOutcome.DENIED,
        )
    ) is not None


def test_dispatch_rejects_extra_queue_payload_fields(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    denied = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "dispatch-extra-field",
            "expected_revision": 3,
            "plan_hash": plan_hash,
            "target_url": "http://unapproved.example",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert denied.status_code == 422
    assert pg_session.scalar(
        select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
    ) is None


def test_dispatch_worker_disabled_and_redis_unavailable_boundaries(
    pg_client: TestClient,
    pg_session: Session,
    monkeypatch,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    actor, _ = _make_user_token(
        pg_session,
        email="dispatch-boundary-admin@recontact.dev",
        role=UserRole.ADMIN,
    )
    payload = {
        "idempotency_key": "dispatch-worker-disabled",
        "expected_revision": run.revision,
        "plan_hash": plan_hash,
    }
    worker_disabled = RunDispatchService(
        pg_session,
        settings=make_test_settings(WORKER_ENABLED=False),
        workspace_id=pg_session.info["acceptance_workspace_id"],
    )
    try:
        worker_disabled.dispatch(UUID(run_id), payload=RunDispatchRequest(**payload), actor=actor)
    except ServiceUnavailableError as exc:
        assert exc.code == "service_unavailable"
    else:
        raise AssertionError("Worker-disabled dispatch unexpectedly succeeded.")

    monkeypatch.setattr(
        "app.services.run_dispatch_service.check_redis_health",
        lambda _settings=None: False,
    )
    redis_disabled = RunDispatchService(
        pg_session,
        settings=make_test_settings(
            WORKER_ENABLED=True,
            QUEUE_REQUIRE_REDIS=True,
        ),
        workspace_id=pg_session.info["acceptance_workspace_id"],
    )
    try:
        redis_disabled.dispatch(
            UUID(run_id),
            payload=RunDispatchRequest(
                idempotency_key="dispatch-redis-unavailable",
                expected_revision=run.revision,
                plan_hash=plan_hash,
            ),
            actor=actor,
        )
    except ServiceUnavailableError as exc:
        assert exc.code == "service_unavailable"
    else:
        raise AssertionError("Redis-unavailable dispatch unexpectedly succeeded.")


def test_dispatch_denies_revoked_authorization_and_duplicate_delivery_is_stable(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    run_id, admin_token, plan_hash = _create_approved_run_for_dispatch(
        pg_client, pg_session
    )
    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    authorization = pg_session.scalar(
        select(AssessmentAuthorization).where(
            AssessmentAuthorization.assessment_id == run.assessment_id
        )
    )
    assert authorization is not None
    authorization.status = AuthorizationStatus.REVOKED
    pg_session.flush()

    denied = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": "dispatch-revoked-auth",
            "expected_revision": run.revision,
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "scope_authorization_denied"

    authorization.status = AuthorizationStatus.APPROVED
    pg_session.flush()
    payload = {
        "idempotency_key": "dispatch-duplicate-terminal",
        "expected_revision": run.revision,
        "plan_hash": plan_hash,
    }
    queued = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert queued.status_code == 202
    dispatch_id = queued.json()["dispatch"]["id"]
    service = RunDispatchService(
        pg_session,
        workspace_id=pg_session.info["acceptance_workspace_id"],
    )
    first = service.record_delivery_success(dispatch_id)
    repeated = service.record_delivery_success(dispatch_id)
    assert first.status == RunDispatchStatus.DELIVERED
    assert repeated.status == RunDispatchStatus.DELIVERED
    assert len(repeated.attempts) == 1


def test_maker_checker_repeated_review_is_terminal_and_audited(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    run_id, analyst_token = _make_user_token(
        pg_session,
        email="race-maker@recontact.dev",
        role=UserRole.ANALYST,
    )
    admin_one, admin_one_token = _make_user_token(
        pg_session,
        email="race-checker-one@recontact.dev",
        role=UserRole.ADMIN,
    )
    admin_two, admin_two_token = _make_user_token(
        pg_session,
        email="race-checker-two@recontact.dev",
        role=UserRole.ADMIN,
    )
    _, _, assessment = _seed_approved_assessment(pg_session)
    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={"idempotency_key": "maker-checker-race-key"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    submitted = pg_client.post(
        f"/api/v1/runs/{run_id}/submit",
        json={"rationale": "Race approval submission"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200
    plan_hash = created.json()["plan_hash"]

    first = pg_client.post(
        f"/api/v1/runs/{run_id}/approval",
        json={
            "decision": "approve",
            "rationale": "First independent checker approves",
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_one_token}"},
    )
    assert first.status_code == 200
    assert first.json()["status"] == "approved"

    second = pg_client.post(
        f"/api/v1/runs/{run_id}/approval",
        json={
            "decision": "approve",
            "rationale": "Second checker racing first approval",
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_two_token}"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "invalid_run_transition"
    run = pg_session.get(AssessmentRun, run_id)
    assert run is not None
    assert run.status == AssessmentRunStatus.APPROVED
    assert run.approved_by == admin_one.id


def test_authorized_config_run_pins_scope_dispatches_and_is_idempotent(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    target, policy, assessment, analyst_token, admin_token = (
        _seed_authorized_config_assessment(pg_session)
    )
    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={
            "execution_mode": "authorized_config",
            "idempotency_key": f"authorized-config-{uuid4().hex[:16]}",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    plan_hash = created.json()["plan_hash"]
    assert created.json()["target_hostname"] == "authorized-example.test"
    assert created.json()["adapter_id"] == AUTHORIZED_CONFIG_ADAPTER_ID

    submitted = pg_client.post(
        f"/api/v1/runs/{run_id}/submit",
        json={"rationale": "Submit approved homepage configuration inspection"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200
    approved = pg_client.post(
        f"/api/v1/runs/{run_id}/approval",
        json={
            "decision": "approve",
            "rationale": "Independently approve the exact authorized homepage",
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200
    approval = pg_session.scalar(
        select(RunApproval).where(RunApproval.run_id == run_id)
    )
    assert approval is not None
    assert approval.target_hostname == "authorized-example.test"

    queued = pg_client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={
            "idempotency_key": f"authorized-config-dispatch-{uuid4().hex[:12]}",
            "expected_revision": approved.json()["revision"],
            "plan_hash": plan_hash,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert queued.status_code == 202
    outbox = pg_session.scalar(select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id))
    assert outbox is not None
    assert outbox.task_name == "authorized_config.run"
    assert outbox.payload["hostname"] == "authorized-example.test"
    assert set(outbox.payload) == {
        "run_id",
        "plan_hash",
        "hostname",
        "correlation_id",
        "attempt_number",
        "workspace_id",
    }

    class MockAdapter:
        calls = 0

        async def execute(self, *, hostname, validate_scope, is_cancelled):
            assert hostname == "authorized-example.test"
            assert not is_cancelled()
            validate_scope()
            validate_scope()
            self.calls += 1
            return {
                "adapter_id": AUTHORIZED_CONFIG_ADAPTER_ID,
                "provenance": "passive_https_configuration",
                "hostname": hostname,
                "request_count": 1,
                "network_interaction": True,
                "observed_at": "2026-12-07T10:00:00+00:00",
                "observations": {
                    "status": {"code": 200},
                    "tls_certificate": {
                        "valid": True,
                        "hostname_match": True,
                        "not_before": "2026-01-01T00:00:00+00:00",
                        "not_after": "2027-01-01T00:00:00+00:00",
                    },
                    "headers": {
                        "content-security-policy": {"present": True},
                        "strict-transport-security": {
                            "present": True,
                            "max_age_seconds": 31536000,
                            "include_subdomains": True,
                            "preload": False,
                        },
                        "permissions-policy": {"present": True},
                        "referrer-policy": {"present": True},
                        "x-content-type-options": {"present": True},
                        "x-frame-options": {"present": True},
                    },
                    "cookies": [],
                },
            }

    adapter = MockAdapter()
    result = execute_authorized_config_run(
        pg_session,
        outbox.payload,
        adapter=adapter,
    )
    assert result["status"] == "completed", result
    assert result["provenance"] == "passive_https_configuration"
    assert result["request_count"] == 1
    assert result["findings_created"] == 1
    assert result["unverified_properties"]

    finding = pg_session.scalar(
        select(Finding).where(
            Finding.assessment_id == assessment.id,
            Finding.execution_mode == "authorized_config",
        )
    )
    assert finding is not None
    evidence = pg_session.scalar(
        select(FindingEvidence).where(FindingEvidence.finding_id == finding.id)
    )
    assert evidence is not None
    assert evidence.execution_mode == "authorized_config"
    assert "Set-Cookie" not in evidence.description

    replay = execute_authorized_config_run(pg_session, outbox.payload, adapter=adapter)
    assert replay == result
    assert adapter.calls == 1
    assert target.base_url == "https://authorized-example.test/"
    assert policy.allowed_hostnames == ["authorized-example.test"]


def test_authorized_config_rejects_expired_or_mismatched_host_scope(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    target, policy, assessment, analyst_token, _admin_token = (
        _seed_authorized_config_assessment(pg_session)
    )
    authorization = pg_session.scalar(
        select(AssessmentAuthorization).where(
            AssessmentAuthorization.assessment_id == assessment.id
        )
    )
    assert authorization is not None
    headers = {"Authorization": f"Bearer {analyst_token}"}

    def create_run(key: str):
        return pg_client.post(
            f"/api/v1/assessments/{assessment.id}/runs",
            json={"execution_mode": "authorized_config", "idempotency_key": key},
            headers=headers,
        )

    authorization.valid_until = datetime.now(UTC) - timedelta(seconds=1)
    pg_session.flush()
    expired = create_run(f"expired-auth-{uuid4().hex[:16]}")
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "scope_authorization_denied"

    authorization.valid_until = datetime.now(UTC) + timedelta(hours=1)
    authorization.authorized_hostnames = ["different-example.test"]
    pg_session.flush()
    mismatched_authorization = create_run(f"mismatched-auth-{uuid4().hex[:16]}")
    assert mismatched_authorization.status_code == 409
    assert mismatched_authorization.json()["error"]["code"] == "scope_authorization_denied"

    authorization.authorized_hostnames = ["authorized-example.test"]
    policy.allowed_hostnames = []
    pg_session.flush()
    mismatched_scope = create_run(f"mismatched-scope-{uuid4().hex[:16]}")
    assert mismatched_scope.status_code == 409
    assert mismatched_scope.json()["error"]["code"] == "scope_authorization_denied"

    policy.allowed_hostnames = ["authorized-example.test"]
    target.base_url = "https://different-example.test/"
    pg_session.flush()
    changed_target = create_run(f"changed-target-{uuid4().hex[:16]}")
    assert changed_target.status_code == 409
    assert changed_target.json()["error"]["code"] == "scope_authorization_denied"

    assert not pg_session.scalars(
        select(AssessmentRun).where(
            AssessmentRun.assessment_id == assessment.id,
            AssessmentRun.execution_mode == "authorized_config",
        )
    ).all()


def test_run_pause_resume_and_audit(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    _target, _policy, assessment = _seed_approved_assessment(pg_session)
    _analyst, analyst_token = _make_user_token(
        pg_session,
        email=f"pause-analyst-{uuid4().hex}@recontact.dev",
        role=UserRole.ANALYST,
    )
    created = pg_client.post(
        f"/api/v1/assessments/{assessment.id}/runs",
        json={
            "execution_mode": "synthetic",
            "profile_id": "synthetic_only",
            "profile_version": "1",
            "idempotency_key": f"pause-run-{uuid4().hex}",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    run = pg_session.scalar(select(AssessmentRun).where(AssessmentRun.id == UUID(run_id)))
    assert run is not None
    run.status = AssessmentRunStatus.RUNNING
    pg_session.flush()

    paused = pg_client.post(
        f"/api/v1/runs/{run_id}/pause",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    paused_run = pg_session.scalar(select(AssessmentRun).where(AssessmentRun.id == UUID(run_id)))
    assert paused_run is not None
    assert paused_run.paused_at is not None

    resumed = pg_client.post(
        f"/api/v1/runs/{run_id}/resume",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "running"

    events = pg_client.get(
        f"/api/v1/runs/{run_id}/events",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert events.status_code == 200
    event_types = [item["event_type"] for item in events.json()["items"]]
    assert "run.paused" in event_types
    assert "run.resumed" in event_types
