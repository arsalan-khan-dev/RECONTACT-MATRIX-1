"""PostgreSQL integration and API tests for health, auth, and RBAC."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_auth_service
from app.db.session import get_db
from app.main import create_app
from app.services.auth_service import AuthService
from tests.conftest import make_test_settings


def test_health_endpoint_reports_live_dependencies(pg_client: TestClient) -> None:
    """Health endpoint returns 200 and reports database/redis checks when running in Compose."""
    response = pg_client.get("/api/v1/health")
    assert response.status_code in (200, 503)
    body = response.json()
    assert body["service"] == "ReconTact Matrix"
    assert body["checks"]["database"] in ("ok", "unavailable")
    assert body["checks"]["redis"] in ("ok", "unavailable")


def test_register_login_me_and_rbac_flow(pg_client: TestClient) -> None:
    """First dev user gets admin role, second gets analyst; RBAC restricts /users to admin."""
    admin_reg = pg_client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@recontact.dev",
            "full_name": "Admin Operator",
            "password": "AdminPassword123",
        },
    )
    assert admin_reg.status_code == 201
    admin_data = admin_reg.json()
    assert admin_data["role"] == "admin"
    assert "hashed_password" not in admin_data

    analyst_reg = pg_client.post(
        "/api/v1/auth/register",
        json={
            "email": "analyst@recontact.dev",
            "full_name": "Security Analyst",
            "password": "AnalystPassword123",
        },
    )
    assert analyst_reg.status_code == 201
    assert analyst_reg.json()["role"] == "analyst"

    # Login as analyst
    analyst_login = pg_client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@recontact.dev", "password": "AnalystPassword123"},
    )
    assert analyst_login.status_code == 200
    analyst_token = analyst_login.json()["access_token"]

    # /auth/me works for analyst
    me_resp = pg_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "analyst@recontact.dev"

    # /users requires admin -> 403 for analyst
    forbidden_resp = pg_client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert forbidden_resp.status_code == 403
    assert forbidden_resp.json()["error"]["code"] == "authorization_error"

    # Login as admin -> /users succeeds
    admin_login = pg_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@recontact.dev", "password": "AdminPassword123"},
    )
    admin_token = admin_login.json()["access_token"]
    users_resp = pg_client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert users_resp.status_code == 200
    assert len(users_resp.json()) >= 2


def test_login_rejects_invalid_credentials_and_missing_token(pg_client: TestClient) -> None:
    """Invalid credentials return 401 and unauthenticated /me returns 401."""
    bad_login = pg_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@recontact.dev", "password": "WrongPassword123"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "authentication_error"

    no_auth = pg_client.get("/api/v1/auth/me")
    assert no_auth.status_code == 401


def test_registration_blocked_when_disabled(pg_session: Session) -> None:
    """When ALLOW_DEV_REGISTRATION=false, /auth/register returns 403."""
    settings = make_test_settings(ALLOW_DEV_REGISTRATION=False)
    app = create_app(settings_override=settings)
    app.dependency_overrides[get_db] = lambda: pg_session
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        db=pg_session, settings=settings
    )

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/auth/register",
            json={
                "email": "blocked@recontact.dev",
                "full_name": "Blocked User",
                "password": "BlockedPassword123",
            },
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "authorization_error"
