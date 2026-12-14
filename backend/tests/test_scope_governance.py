"""Tests for centralized ScopeGovernanceService and /scope-evaluate simulation API."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    AuditLog,
    AuditOutcome,
    ScopeAuthorizationStatus,
    ScopePolicy,
    ScopePolicyStatus,
    Target,
    TargetStatus,
    TargetType,
    User,
    UserRole,
)
from app.schemas.scope_governance import ScopeEvaluationRequest
from app.services.scope_governance_service import ScopeGovernanceService
from tests.test_targets_api import _make_user_token


def _seed_active_target_and_policy(
    db: Session,
    *,
    target_status: TargetStatus = TargetStatus.ACTIVE,
    auth_confirmed: bool = True,
    policy_auth_status: ScopeAuthorizationStatus = ScopeAuthorizationStatus.APPROVED,
    policy_status: ScopePolicyStatus = ScopePolicyStatus.ACTIVE,
    expires_delta: timedelta = timedelta(days=5),
) -> tuple[User, Target, ScopePolicy]:
    user = User(
        email=f"gov-{uuid4().hex[:8]}@recontact.dev",
        full_name="Gov Tester",
        hashed_password=hash_password("StrongPass123"),
        role=UserRole.ADMIN,
    )
    db.add(user)
    db.flush()

    target = Target(
        name=f"Gov-Lab-{uuid4().hex[:8]}",
        target_type=TargetType.HYBRID,
        base_url="http://juice-shop:3000",
        lab_reference="docker-lab-juice-shop",
        authorization_reference="LAB-AUTH-GOV",
        authorization_confirmed=auth_confirmed,
        status=target_status,
        created_by=user.id,
    )
    db.add(target)
    db.flush()

    policy = ScopePolicy(
        target_id=target.id,
        version=1,
        allowed_lab_identifiers=["juice-shop:3000"],
        allowed_path_prefixes=["/rest", "/api"],
        excluded_paths=["/api/admin", "/rest/user/reset-password"],
        max_requests_per_sec=2,
        authorization_status=policy_auth_status,
        policy_status=policy_status,
        expires_at=datetime.now(UTC) + expires_delta,
        created_by=user.id,
    )
    db.add(policy)
    db.flush()
    return user, target, policy


def test_scope_governance_fail_closed_and_deny_wins(pg_session: Session) -> None:
    """ScopeGovernanceService fails closed on every invalid/expired/revoked/infra case."""
    user, target, _policy = _seed_active_target_and_policy(pg_session)
    gov = ScopeGovernanceService(
        pg_session,
        workspace_id=pg_session.info["acceptance_workspace_id"],
    )

    # 1. Valid in-scope simulated request -> ALLOWED
    ok = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(simulated_url="http://juice-shop:3000/rest/products/search"),
        actor=user,
    )
    assert ok.is_simulation is True
    assert ok.allowed is True
    assert ok.reason_code == "ALLOW_IN_SCOPE"

    # 2. Path traversal into excluded path -> DENY_PATH_EXCLUDED (deny-wins)
    trav = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(simulated_url="http://juice-shop:3000/rest/../api/admin/users"),
        actor=user,
    )
    assert trav.allowed is False
    assert trav.reason_code == "DENY_PATH_EXCLUDED"

    # 3. Path outside allowed prefixes -> DENY_PATH_NOT_PERMITTED
    outside_path = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(simulated_url="http://juice-shop:3000/metrics"),
        actor=user,
    )
    assert outside_path.allowed is False
    assert outside_path.reason_code == "DENY_PATH_NOT_PERMITTED"

    # 4. Out-of-scope host -> DENY_LAB_IDENTIFIER_OUT_OF_SCOPE
    outside_host = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(simulated_url="https://example.com/rest/products"),
        actor=user,
    )
    assert outside_host.allowed is False
    assert outside_host.reason_code == "DENY_LAB_IDENTIFIER_OUT_OF_SCOPE"

    # 5. Infrastructure denylist (postgres, redis, localhost, metadata IP, ::1)
    for infra_url in (
        "http://postgres:5432/db",
        "http://redis:6379/",
        "http://localhost:8000/api/v1/health",
        "http://127.0.0.1:8000/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]:8000/",
    ):
        infra = gov.evaluate_simulated(
            target.id,
            ScopeEvaluationRequest(simulated_url=infra_url),
            actor=user,
        )
        assert infra.allowed is False
        assert infra.reason_code == "DENY_INFRASTRUCTURE_PROTECTED"

    # 6. Simulated policy/authorization state overrides
    revoked_sim = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(
            simulated_url="http://juice-shop:3000/rest/products",
            simulated_authorization_status=ScopeAuthorizationStatus.REVOKED,
        ),
        actor=user,
    )
    assert revoked_sim.allowed is False
    assert revoked_sim.reason_code == "DENY_POLICY_REVOKED"

    pending_sim = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(
            simulated_url="http://juice-shop:3000/rest/products",
            simulated_authorization_status=ScopeAuthorizationStatus.PENDING_REVIEW,
        ),
        actor=user,
    )
    assert pending_sim.allowed is False
    assert pending_sim.reason_code == "DENY_POLICY_NOT_APPROVED"

    disabled_sim = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(
            simulated_url="http://juice-shop:3000/rest/products",
            simulated_policy_status=ScopePolicyStatus.DISABLED,
        ),
        actor=user,
    )
    assert disabled_sim.allowed is False
    assert disabled_sim.reason_code == "DENY_POLICY_INACTIVE"

    # 7. Malformed URL -> DENY_INVALID_REQUEST_METADATA
    bad_url = gov.evaluate_simulated(
        target.id,
        ScopeEvaluationRequest(simulated_url="not a valid url"),
        actor=user,
    )
    assert bad_url.allowed is False
    assert bad_url.reason_code == "DENY_INVALID_REQUEST_METADATA"

    # 8. Missing target -> DENY_TARGET_NOT_FOUND
    missing = gov.evaluate_simulated(
        uuid4(),
        ScopeEvaluationRequest(simulated_url="http://juice-shop:3000/rest/products"),
        actor=user,
    )
    assert missing.allowed is False
    assert missing.reason_code == "DENY_TARGET_NOT_FOUND"


def test_scope_governance_rejects_expired_inactive_and_unconfirmed(pg_session: Session) -> None:
    """Expired policies, inactive targets, and unconfirmed targets all fail closed."""
    u1, t_inactive, _ = _seed_active_target_and_policy(
        pg_session, target_status=TargetStatus.INACTIVE
    )
    gov = ScopeGovernanceService(
        pg_session,
        workspace_id=pg_session.info["acceptance_workspace_id"],
    )
    assert (
        gov.evaluate_simulated(
            t_inactive.id,
            ScopeEvaluationRequest(simulated_url="http://juice-shop:3000/rest/a"),
            actor=u1,
        ).reason_code
        == "DENY_TARGET_NOT_ACTIVE"
    )

    u2, t_unconf, _ = _seed_active_target_and_policy(pg_session, auth_confirmed=False)
    assert (
        gov.evaluate_simulated(
            t_unconf.id,
            ScopeEvaluationRequest(simulated_url="http://juice-shop:3000/rest/a"),
            actor=u2,
        ).reason_code
        == "DENY_TARGET_AUTHORIZATION_UNCONFIRMED"
    )

    u3, t_exp, _ = _seed_active_target_and_policy(pg_session, expires_delta=timedelta(minutes=-10))
    assert (
        gov.evaluate_simulated(
            t_exp.id,
            ScopeEvaluationRequest(simulated_url="http://juice-shop:3000/rest/a"),
            actor=u3,
        ).reason_code
        == "DENY_POLICY_EXPIRED"
    )


def test_scope_evaluate_api_endpoint_and_rbac(pg_client: TestClient, pg_session: Session) -> None:
    """POST /targets/{id}/scope-evaluate enforces RBAC, returns is_simulation=True, and audits."""
    user, target, _ = _seed_active_target_and_policy(pg_session)
    _, viewer_token = _make_user_token(
        pg_session, email="gov-viewer@recontact.dev", role=UserRole.VIEWER
    )
    _, analyst_token = _make_user_token(
        pg_session, email="gov-analyst@recontact.dev", role=UserRole.ANALYST
    )

    # Viewer blocked (403)
    assert (
        pg_client.post(
            f"/api/v1/targets/{target.id}/scope-evaluate",
            json={"simulated_url": "http://juice-shop:3000/rest/products"},
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 403
    )

    # Analyst allowed
    resp = pg_client.post(
        f"/api/v1/targets/{target.id}/scope-evaluate",
        json={"simulated_url": "http://juice-shop:3000/rest/products"},
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_simulation"] is True
    assert body["allowed"] is True
    assert body["reason_code"] == "ALLOW_IN_SCOPE"

    # Audit log entry recorded
    audit_row = pg_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "scope_governance.allowed",
            AuditLog.resource_id == str(target.id),
        )
    )
    assert audit_row is not None
    assert audit_row.outcome == AuditOutcome.SUCCESS
    assert audit_row.metadata_payload["is_simulation"] is True
