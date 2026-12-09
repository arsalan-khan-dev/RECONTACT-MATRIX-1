"""PostgreSQL integration tests for AuditService, Auth, RBAC, and failure handling."""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import DatabaseError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.correlation import CORRELATION_HEADER
from app.core.exceptions import AuditPersistenceError
from app.models.audit_log import AuditLog, AuditOutcome
from app.repositories.audit_log_repository import AuditLogRepository
from app.services.audit_service import AuditService


def test_audit_service_actor_system_and_deduplication(pg_session: Session) -> None:
    """AuditService records system events, sanitizes metadata, and deduplicates if requested."""
    service = AuditService(pg_session)

    # System event (no actor)
    ev1 = service.record_event(
        event_type="system.startup_check",
        resource_type="system",
        action="verify",
        outcome=AuditOutcome.SUCCESS,
        correlation_id="corr-sys-0001",
        metadata={"password": "should-never-appear", "status": "ok"},
        deduplicate=True,
    )
    assert ev1 is not None
    assert ev1.actor_id is None
    assert ev1.metadata_payload["password"] == "[REDACTED]"
    assert ev1.metadata_payload["status"] == "ok"

    # Deduplicated repeat within same correlation_id
    ev2 = service.record_event(
        event_type="system.startup_check",
        resource_type="system",
        action="verify",
        outcome=AuditOutcome.SUCCESS,
        correlation_id="corr-sys-0001",
        deduplicate=True,
    )
    assert ev2 is not None
    assert ev2.id == ev1.id


def test_audit_repository_has_no_mutation_methods() -> None:
    """AuditLogRepository must not expose update or delete operations."""
    assert not hasattr(AuditLogRepository, "update")
    assert not hasattr(AuditLogRepository, "delete")


def test_audit_logs_cannot_be_updated_or_deleted(pg_session: Session) -> None:
    service = AuditService(pg_session)
    entry = service.record_event(
        event_type="audit.append_only_probe",
        resource_type="audit",
        action="create",
        outcome=AuditOutcome.SUCCESS,
    )
    assert entry is not None
    pg_session.flush()
    with pytest.raises(DatabaseError):
        pg_session.execute(
            AuditLog.__table__.update().where(AuditLog.id == entry.id).values(action="changed")
        )
        pg_session.flush()


def test_audit_service_failure_handling_strict_vs_non_strict() -> None:
    """Non-strict mode logs and returns None on DB error; strict mode raises."""
    broken_db = MagicMock(spec=Session)
    broken_db.flush.side_effect = SQLAlchemyError("db write error")
    service = AuditService(broken_db)

    res = service.record_event(
        event_type="auth.login.failed",
        resource_type="auth",
        action="login",
        outcome=AuditOutcome.FAILURE,
        strict=False,
    )
    assert res is None
    broken_db.rollback.assert_called_once()

    broken_db.reset_mock()
    broken_db.flush.side_effect = SQLAlchemyError("db write error")
    with pytest.raises(AuditPersistenceError):
        service.record_event(
            event_type="target.activated",
            resource_type="target",
            action="activate",
            outcome=AuditOutcome.SUCCESS,
            strict=True,
        )
    broken_db.rollback.assert_called_once()


def test_auth_and_rbac_audit_events_persisted(pg_client: TestClient, pg_session: Session) -> None:
    """Registration, login success/failure, token rejection, and RBAC 403 emit audit rows."""
    # 1. Register admin & analyst
    r_admin = pg_client.post(
        "/api/v1/auth/register",
        json={
            "email": "audit-admin@recontact.dev",
            "full_name": "Audit Admin",
            "password": "AdminPassword123",
        },
        headers={CORRELATION_HEADER: "corr-reg-admin-1"},
    )
    assert r_admin.status_code == 201

    r_analyst = pg_client.post(
        "/api/v1/auth/register",
        json={
            "email": "audit-analyst@recontact.dev",
            "full_name": "Audit Analyst",
            "password": "AnalystPassword123",
        },
        headers={CORRELATION_HEADER: "corr-reg-analyst-1"},
    )
    assert r_analyst.status_code == 201

    # 2. Failed login
    r_bad_login = pg_client.post(
        "/api/v1/auth/login",
        json={"email": "audit-analyst@recontact.dev", "password": "WrongPassword999"},
        headers={CORRELATION_HEADER: "corr-bad-login-1"},
    )
    assert r_bad_login.status_code == 401

    # 3. Successful login as analyst
    r_login = pg_client.post(
        "/api/v1/auth/login",
        json={"email": "audit-analyst@recontact.dev", "password": "AnalystPassword123"},
        headers={CORRELATION_HEADER: "corr-good-login-1"},
    )
    assert r_login.status_code == 200
    analyst_token = r_login.json()["access_token"]

    # 4. RBAC denial (analyst -> /api/v1/users)
    r_denied = pg_client.get(
        "/api/v1/users",
        headers={
            "Authorization": f"Bearer {analyst_token}",
            CORRELATION_HEADER: "corr-rbac-deny-1",
        },
    )
    assert r_denied.status_code == 403

    # 5. Rejected token
    r_bad_tok = pg_client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": "Bearer invalid.jwt.token",
            CORRELATION_HEADER: "corr-bad-token-1",
        },
    )
    assert r_bad_tok.status_code == 401

    events = list(pg_session.scalars(select(AuditLog).order_by(AuditLog.created_at.asc())).all())
    event_types = {e.event_type for e in events}
    assert {
        "auth.register.succeeded",
        "auth.login.failed",
        "auth.login.succeeded",
        "auth.access_denied",
        "auth.token.rejected",
    }.issubset(event_types)

    denied_row = next(e for e in events if e.event_type == "auth.access_denied")
    assert denied_row.outcome == AuditOutcome.DENIED
    assert denied_row.correlation_id == "corr-rbac-deny-1"
    assert denied_row.resource_id == "/api/v1/users"
    assert denied_row.actor_email == "audit-analyst@recontact.dev"

    # Confirm no plaintext passwords or tokens leaked into any audit metadata
    for row in events:
        serialized = str(row.metadata_payload)
        assert "AdminPassword123" not in serialized
        assert "AnalystPassword123" not in serialized
        assert "WrongPassword999" not in serialized
        assert analyst_token not in serialized
        assert "invalid.jwt.token" not in serialized
