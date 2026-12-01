"""PostgreSQL model and constraint tests for Phase 2 governance tables."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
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


def _create_operator(db: Session, email: str = "m1-operator@recontact.dev") -> User:
    user = User(
        email=email,
        full_name="M1 Operator",
        hashed_password=hash_password("OperatorPass123"),
        role=UserRole.ADMIN,
    )
    db.add(user)
    db.flush()
    return user


def test_target_case_insensitive_unique_name_and_defaults(pg_session: Session) -> None:
    """Target defaults to draft/unconfirmed and enforces case-insensitive name uniqueness."""
    user = _create_operator(pg_session)

    target = Target(
        name="JuiceShop-Lab",
        target_type=TargetType.HYBRID,
        base_url="http://juice-shop:3000",
        lab_reference="docker-lab-juice-shop",
        authorization_reference="LAB-AUTH-001",
        created_by=user.id,
    )
    pg_session.add(target)
    pg_session.flush()

    assert target.id is not None
    assert target.status == TargetStatus.DRAFT
    assert target.authorization_confirmed is False
    assert target.created_at.tzinfo is not None

    duplicate = Target(
        name="juiceshop-lab",
        target_type=TargetType.WEB,
        base_url="http://juice-shop:3000",
        lab_reference="docker-lab-juice-shop",
        authorization_reference="LAB-AUTH-002",
        created_by=user.id,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(duplicate)
        pg_session.flush()


def test_scope_policy_version_rps_and_single_active_constraints(pg_session: Session) -> None:
    """ScopePolicy enforces unique (target_id, version), RPS bounds, and one active per target."""
    user = _create_operator(pg_session, "m1-scope@recontact.dev")
    target = Target(
        name="Mock-API-Lab",
        target_type=TargetType.API,
        base_url="http://mock-api:8080",
        lab_reference="docker-lab-mock-api",
        authorization_reference="LAB-AUTH-003",
        authorization_confirmed=True,
        status=TargetStatus.ACTIVE,
        created_by=user.id,
    )
    pg_session.add(target)
    pg_session.flush()

    expires = datetime.now(UTC) + timedelta(days=7)

    p1 = ScopePolicy(
        target_id=target.id,
        version=1,
        allowed_lab_identifiers=["mock-api:8080"],
        allowed_path_prefixes=["/api"],
        excluded_paths=["/api/admin/reset"],
        max_requests_per_sec=2,
        authorization_status=ScopeAuthorizationStatus.APPROVED,
        policy_status=ScopePolicyStatus.ACTIVE,
        expires_at=expires,
        created_by=user.id,
    )
    pg_session.add(p1)
    pg_session.flush()

    # Duplicate version fails
    p_dup_ver = ScopePolicy(
        target_id=target.id,
        version=1,
        allowed_lab_identifiers=["mock-api:8080"],
        expires_at=expires,
        created_by=user.id,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(p_dup_ver)
        pg_session.flush()

    # Second active policy on the same target fails partial unique index
    p_active_2 = ScopePolicy(
        target_id=target.id,
        version=2,
        allowed_lab_identifiers=["mock-api:8080"],
        policy_status=ScopePolicyStatus.ACTIVE,
        authorization_status=ScopeAuthorizationStatus.APPROVED,
        expires_at=expires,
        created_by=user.id,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(p_active_2)
        pg_session.flush()

    # Invalid RPS fails check constraint
    p_bad_rps = ScopePolicy(
        target_id=target.id,
        version=3,
        allowed_lab_identifiers=["mock-api:8080"],
        max_requests_per_sec=50,
        expires_at=expires,
        created_by=user.id,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(p_bad_rps)
        pg_session.flush()


def test_audit_log_model_persistence_without_updated_at(pg_session: Session) -> None:
    """AuditLog persists JSONB metadata and omits updated_at for append-only semantics."""
    assert not hasattr(AuditLog, "updated_at")

    user = _create_operator(pg_session, "m1-audit@recontact.dev")
    corr_id = str(uuid4())
    entry = AuditLog(
        actor_id=user.id,
        actor_email=user.email,
        event_type="target.created",
        resource_type="target",
        resource_id=str(uuid4()),
        action="create",
        outcome=AuditOutcome.SUCCESS,
        correlation_id=corr_id,
        metadata_payload={"lab_reference": "docker-lab-juice-shop"},
    )
    pg_session.add(entry)
    pg_session.flush()

    assert entry.id is not None
    assert entry.metadata_payload["lab_reference"] == "docker-lab-juice-shop"
    assert entry.created_at.tzinfo is not None
