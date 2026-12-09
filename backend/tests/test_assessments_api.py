"""PostgreSQL API, lifecycle, RBAC, and scope-pinning tests for Assessments."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AssessmentSnapshot,
    AuditLog,
    AuditOutcome,
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
    Target,
    TargetStatus,
    TargetType,
    UserRole,
)
from tests.test_targets_api import _make_user_token


def _seed_ready_target_and_policy(
    db: Session, *, name: str = "Assess-Lab"
) -> tuple[Target, ScopePolicy]:
    admin, _ = _make_user_token(db, email=f"seed-{name.lower()}@recontact.dev", role=UserRole.ADMIN)
    target = Target(
        name=name,
        target_type=TargetType.HYBRID,
        base_url="http://juice-shop:3000",
        lab_reference="docker-lab-juice-shop",
        authorization_reference="LAB-AUTH-P3M2",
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
    return target, policy


def test_assessment_full_lifecycle_pinning_and_audit(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Verify draft -> submit -> reject -> resubmit -> approve -> start -> complete."""
    _, admin_token = _make_user_token(
        pg_session, email="a-admin@recontact.dev", role=UserRole.ADMIN
    )
    _, analyst_token = _make_user_token(
        pg_session, email="a-analyst@recontact.dev", role=UserRole.ANALYST
    )
    _, viewer_token = _make_user_token(
        pg_session, email="a-viewer@recontact.dev", role=UserRole.VIEWER
    )
    target, policy_v1 = _seed_ready_target_and_policy(pg_session, name="Assess-Lifecycle")

    # Viewer cannot create (403)
    assert (
        pg_client.post(
            "/api/v1/assessments",
            json={
                "target_id": str(target.id),
                "name": "Denied Viewer",
                "assessment_type": "api",
            },
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 403
    )

    # Analyst creates draft assessment pinned to policy_v1
    created = pg_client.post(
        "/api/v1/assessments",
        json={
            "target_id": str(target.id),
            "name": "JuiceShop API Record #1",
            "description": "Synthetic record-management assessment",
            "assessment_type": "api",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201
    assess_id = created.json()["id"]
    assert created.json()["status"] == "draft"
    assert created.json()["scope_policy_id"] == str(policy_v1.id)

    # Draft update succeeds
    patched = pg_client.patch(
        f"/api/v1/assessments/{assess_id}",
        json={"notes": "Updated draft notes"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert patched.status_code == 200
    assert patched.json()["notes"] == "Updated draft notes"

    # Submit draft -> pending_approval
    submitted = pg_client.post(
        f"/api/v1/assessments/{assess_id}/submit",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "pending_approval"

    # Non-draft cannot be patched (409)
    assert (
        pg_client.patch(
            f"/api/v1/assessments/{assess_id}",
            json={"notes": "Blocked"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 409
    )

    # Analyst cannot approve/review (403)
    assert (
        pg_client.post(
            f"/api/v1/assessments/{assess_id}/review",
            json={"decision": "approve", "review_note": "Approved for record tracking"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 403
    )

    # Admin reject without review_note fails (422); with review_note returns to draft
    assert (
        pg_client.post(
            f"/api/v1/assessments/{assess_id}/review",
            json={"decision": "reject"},
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 422
    )
    rejected = pg_client.post(
        f"/api/v1/assessments/{assess_id}/review",
        json={"decision": "reject", "review_note": "Clarify scope notes"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "draft"

    # Resubmit and Admin approve
    assert (
        pg_client.post(
            f"/api/v1/assessments/{assess_id}/submit",
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )
    approved = pg_client.post(
        f"/api/v1/assessments/{assess_id}/review",
        json={"decision": "approve", "review_note": "Approved for record tracking"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_by"] is not None

    # Start -> Complete
    started = pg_client.post(
        f"/api/v1/assessments/{assess_id}/start",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"

    completed = pg_client.post(
        f"/api/v1/assessments/{assess_id}/complete",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    snapshot = pg_session.scalar(
        select(AssessmentSnapshot).where(AssessmentSnapshot.assessment_id == completed.json()["id"])
    )
    assert snapshot is not None
    assert len(snapshot.source_hash) == 64

    # Terminal completed cannot be cancelled (409)
    assert (
        pg_client.post(
            f"/api/v1/assessments/{assess_id}/cancel",
            json={"reason": "Too late"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 409
    )

    # Detail & Summary & List with filter
    detail = pg_client.get(
        f"/api/v1/assessments/{assess_id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["target_name"] == "Assess-Lifecycle"
    assert detail.json()["pinned_scope_policy"]["version"] == 1

    summary = pg_client.get(
        f"/api/v1/assessments/{assess_id}/summary",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert summary.status_code == 200
    assert summary.json()["total_findings"] == 0
    assert summary.json()["total_evidence"] == 0

    listed = pg_client.get(
        f"/api/v1/assessments?status=completed&target_id={target.id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # Audit events recorded
    events = {
        row.event_type
        for row in pg_session.scalars(
            select(AuditLog).where(AuditLog.resource_id == assess_id)
        ).all()
    }
    assert {
        "assessment.created",
        "assessment.updated",
        "assessment.submitted",
        "assessment.rejected",
        "assessment.approved",
        "assessment.started",
        "assessment.completed",
    }.issubset(events)


def test_assessment_pinning_blocks_revoked_policy_and_supports_cancel(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Revoking the pinned policy after submission blocks admin approval and audits denial."""
    _, admin_token = _make_user_token(
        pg_session, email="pin-admin@recontact.dev", role=UserRole.ADMIN
    )
    _, analyst_token = _make_user_token(
        pg_session, email="pin-analyst@recontact.dev", role=UserRole.ANALYST
    )
    target, policy = _seed_ready_target_and_policy(pg_session, name="Assess-Pinning")

    created = pg_client.post(
        "/api/v1/assessments",
        json={
            "target_id": str(target.id),
            "name": "Pinned Policy Check",
            "assessment_type": "web",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assess_id = created.json()["id"]

    assert (
        pg_client.post(
            f"/api/v1/assessments/{assess_id}/submit",
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )

    # Revoke pinned policy
    assert (
        pg_client.post(
            f"/api/v1/scope-policies/{policy.id}/revoke",
            json={"reason": "Revoked before assessment approval"},
            headers={"Authorization": f"Bearer {analyst_token}"},
        ).status_code
        == 200
    )

    # Admin approval must fail (409) and emit assessment.approve_denied
    approve_fail = pg_client.post(
        f"/api/v1/assessments/{assess_id}/review",
        json={"decision": "approve", "review_note": "Approved after scope revalidation"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approve_fail.status_code == 409

    denied_audit = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "assessment.approve_denied",
            AuditLog.resource_id == assess_id,
        )
    )
    assert denied_audit is not None
    assert denied_audit.outcome == AuditOutcome.DENIED

    # Analyst can cancel pending_approval assessment
    cancelled = pg_client.post(
        f"/api/v1/assessments/{assess_id}/cancel",
        json={"reason": "Policy was revoked"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancellation_reason"] == "Policy was revoked"


def test_start_revalidation_denial_is_audited(pg_client: TestClient, pg_session: Session) -> None:
    """A revoked pinned policy blocks start and records a denial audit event."""
    _, admin_token = _make_user_token(
        pg_session, email="start-denied-admin@recontact.dev", role=UserRole.ADMIN
    )
    _, analyst_token = _make_user_token(
        pg_session, email="start-denied-analyst@recontact.dev", role=UserRole.ANALYST
    )
    target, policy = _seed_ready_target_and_policy(pg_session, name="Assess-Start-Denied")

    created = pg_client.post(
        "/api/v1/assessments",
        json={
            "target_id": str(target.id),
            "name": "Start Denial Audit",
            "assessment_type": "web",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert created.status_code == 201
    assess_id = created.json()["id"]

    submitted = pg_client.post(
        f"/api/v1/assessments/{assess_id}/submit",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert submitted.status_code == 200
    approved = pg_client.post(
        f"/api/v1/assessments/{assess_id}/review",
        json={"decision": "approve", "review_note": "Approved for lifecycle testing"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200

    revoked = pg_client.post(
        f"/api/v1/scope-policies/{policy.id}/revoke",
        json={"reason": "Authorization revoked before start"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert revoked.status_code == 200

    start_denied = pg_client.post(
        f"/api/v1/assessments/{assess_id}/start",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert start_denied.status_code == 409

    denied_audit = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "assessment.start_denied",
            AuditLog.resource_id == assess_id,
        )
    )
    assert denied_audit is not None
    assert denied_audit.outcome == AuditOutcome.DENIED
