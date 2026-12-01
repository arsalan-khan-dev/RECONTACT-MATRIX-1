"""API and RBAC tests for Target registry and lifecycle management."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models import AuditLog, User, UserRole
from tests.conftest import make_test_settings


def _make_user_token(db: Session, *, email: str, role: UserRole) -> tuple[User, str]:
    user = User(
        email=email,
        full_name=f"{role.value.title()} User",
        hashed_password=hash_password("StrongPass123"),
        role=role,
    )
    db.add(user)
    db.flush()
    token, _ = create_access_token(
        subject=user.id, role=user.role.value, settings=make_test_settings()
    )
    return user, token


def test_target_crud_uniqueness_and_lifecycle(
    pg_client: TestClient, pg_session: Session
) -> None:
    """Target creation, validation, CI uniqueness, updates, and lifecycle transitions work."""
    _, analyst_token = _make_user_token(
        pg_session, email="t-analyst@recontact.dev", role=UserRole.ANALYST
    )
    headers = {"Authorization": f"Bearer {analyst_token}"}

    # Invalid URL syntax rejected
    bad_url = pg_client.post(
        "/api/v1/targets",
        json={
            "name": "Bad-URL",
            "target_type": "web",
            "base_url": "ftp://juice-shop:3000",
            "lab_reference": "docker-lab",
            "authorization_reference": "AUTH-01",
        },
        headers=headers,
    )
    assert bad_url.status_code == 422

    # Create draft target (unconfirmed)
    created = pg_client.post(
        "/api/v1/targets",
        json={
            "name": "JuiceShop-Lab",
            "description": "Isolated OWASP Juice Shop",
            "target_type": "hybrid",
            "base_url": "http://juice-shop:3000",
            "lab_reference": "docker-lab-juice-shop",
            "authorization_reference": "LAB-AUTH-2026-01",
            "authorization_confirmed": False,
        },
        headers=headers,
    )
    assert created.status_code == 201
    target_id = created.json()["id"]
    assert created.json()["status"] == "draft"

    # Case-insensitive duplicate rejected (409)
    dup = pg_client.post(
        "/api/v1/targets",
        json={
            "name": "juiceshop-lab",
            "target_type": "web",
            "base_url": "http://juice-shop:3000",
            "lab_reference": "docker-lab",
            "authorization_reference": "LAB-AUTH-02",
        },
        headers=headers,
    )
    assert dup.status_code == 409

    # Activate blocked without authorization_confirmed
    unconfirmed_act = pg_client.post(f"/api/v1/targets/{target_id}/activate", headers=headers)
    assert unconfirmed_act.status_code == 400
    assert unconfirmed_act.json()["error"]["code"] == "authorization_not_confirmed"

    # Confirm authorization, then activate
    updated = pg_client.patch(
        f"/api/v1/targets/{target_id}",
        json={"authorization_confirmed": True},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["authorization_confirmed"] is True

    activated = pg_client.post(
        f"/api/v1/targets/{target_id}/activate",
        json={"note": "Lab verified"},
        headers=headers,
    )
    assert activated.status_code == 200
    assert activated.json()["status"] == "active"

    # Cannot archive while active
    arch_fail = pg_client.post(f"/api/v1/targets/{target_id}/archive", headers=headers)
    assert arch_fail.status_code == 409

    # Deactivate then archive
    deact = pg_client.post(f"/api/v1/targets/{target_id}/deactivate", headers=headers)
    assert deact.status_code == 200
    assert deact.json()["status"] == "inactive"

    arch = pg_client.post(f"/api/v1/targets/{target_id}/archive", headers=headers)
    assert arch.status_code == 200
    assert arch.json()["status"] == "archived"

    # Archived target cannot be updated
    upd_arch = pg_client.patch(
        f"/api/v1/targets/{target_id}",
        json={"description": "new"},
        headers=headers,
    )
    assert upd_arch.status_code == 409

    # Audit events recorded
    events = {
        row.event_type
        for row in pg_session.scalars(
            select(AuditLog).where(AuditLog.resource_id == target_id)
        ).all()
    }
    assert {
        "target.created",
        "target.updated",
        "target.activate_denied",
        "target.activated",
        "target.deactivated",
        "target.archived",
    }.issubset(events)


def test_viewer_rbac_and_missing_target(pg_client: TestClient, pg_session: Session) -> None:
    """Viewers can list/read targets but cannot create, update, or change lifecycle."""
    _, analyst_token = _make_user_token(
        pg_session, email="t-analyst2@recontact.dev", role=UserRole.ANALYST
    )
    _, viewer_token = _make_user_token(
        pg_session, email="t-viewer@recontact.dev", role=UserRole.VIEWER
    )

    created = pg_client.post(
        "/api/v1/targets",
        json={
            "name": "Viewer-Read-Target",
            "target_type": "api",
            "base_url": "http://mock-api:8080",
            "lab_reference": "docker-lab-api",
            "authorization_reference": "LAB-AUTH-03",
        },
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    target_id = created.json()["id"]

    # Viewer can read list & detail
    assert (
        pg_client.get(
            "/api/v1/targets", headers={"Authorization": f"Bearer {viewer_token}"}
        ).status_code
        == 200
    )
    assert (
        pg_client.get(
            f"/api/v1/targets/{target_id}",
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 200
    )

    # Viewer cannot mutate
    assert (
        pg_client.post(
            "/api/v1/targets",
            json={
                "name": "Denied",
                "target_type": "web",
                "base_url": "http://x:3000",
                "lab_reference": "lab",
                "authorization_reference": "auth",
            },
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 403
    )
    assert (
        pg_client.patch(
            f"/api/v1/targets/{target_id}",
            json={"description": "nope"},
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 403
    )

    # Missing target returns 404
    assert (
        pg_client.get(
            "/api/v1/targets/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {viewer_token}"},
        ).status_code
        == 404
    )
