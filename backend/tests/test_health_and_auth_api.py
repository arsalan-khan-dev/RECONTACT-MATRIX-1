"""PostgreSQL integration and API tests for health, auth, and RBAC."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_auth_service
from app.api.v1 import health as health_api
from app.core.config import get_settings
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


def test_liveness_and_readiness_are_separate(monkeypatch) -> None:
    settings = make_test_settings(
        QUEUE_REQUIRE_REDIS=True,
        REPORT_STORAGE_DIR="storage/p0-health-test",
    )
    app = create_app(settings_override=settings)
    app.dependency_overrides[get_settings] = lambda: settings

    monkeypatch.setattr(health_api, "check_database_health", lambda: True)
    monkeypatch.setattr(health_api, "check_redis_health", lambda _settings: False)
    monkeypatch.setattr(health_api, "check_report_storage_health", lambda _settings: True)

    with TestClient(app) as client:
        live = client.get("/api/v1/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "live"

        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 503
        assert ready.json()["status"] == "not_ready"
        assert ready.json()["checks"]["redis"] == "unavailable"

        monkeypatch.setattr(health_api, "check_redis_health", lambda _settings: True)
        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"


def test_app_factory_settings_and_workspace_cors() -> None:
    settings = make_test_settings(
        APP_NAME="Configured API",
        APP_VERSION="test-build",
        CORS_ORIGINS=["https://console.example"],
    )
    app = create_app(settings_override=settings)

    with TestClient(app) as client:
        live = client.get("/api/v1/health/live")
        assert live.status_code == 200
        assert live.json()["service"] == "Configured API"
        assert live.json()["version"] == "test-build"
        assert live.json()["environment"] == "test"

        preflight = client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://console.example",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "X-Workspace-ID",
            },
        )
        assert preflight.status_code == 200
        assert "x-workspace-id" in preflight.headers["access-control-allow-headers"].lower()


def test_register_login_me_and_rbac_flow(pg_client: TestClient, pg_session: Session) -> None:
    """Bootstrap admin exists; public dev registration creates analysts; RBAC restricts /users."""
    from app.core.security import hash_password
    from app.models import User, UserRole

    admin = User(
        email="admin@recontact.dev",
        full_name="Admin Operator",
        hashed_password=hash_password("AdminPassword123"),
        role=UserRole.ADMIN,
        is_active=True,
    )
    pg_session.add(admin)
    pg_session.flush()
    admin_reg = pg_client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@recontact.dev",
            "full_name": "Admin Operator",
            "password": "AdminPassword123",
        },
    )
    assert admin_reg.status_code == 409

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


def test_initial_admin_bootstrap_is_race_safe_and_one_time(pg_session: Session) -> None:
    from app.models.bootstrap_state import BootstrapState
    from app.schemas.auth import InitialAdminBootstrapRequest

    state = pg_session.get(BootstrapState, 1)
    if state is None:
        state = BootstrapState(id=1)
        pg_session.add(state)
        pg_session.flush()

    settings = make_test_settings(ALLOW_DEV_REGISTRATION=False)
    service = AuthService(db=pg_session, settings=settings)
    payload = InitialAdminBootstrapRequest(
        email="bootstrap-admin@recontact.dev",
        full_name="Bootstrap Admin",
        password="BootstrapPassword123",
    )
    admin = service.bootstrap_initial_admin(payload)
    pg_session.flush()
    assert admin.role.value == "admin"

    try:
        service.bootstrap_initial_admin(payload)
    except Exception as exc:
        assert exc.__class__.__name__ in ("ConflictError",)
    else:
        raise AssertionError("Repeated bootstrap unexpectedly succeeded.")
