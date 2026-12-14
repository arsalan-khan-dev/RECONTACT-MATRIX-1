"""Shared pytest fixtures for unit and PostgreSQL integration tests."""

import os
from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.config import (
    ISOLATED_TEST_DATABASE_NAME,
    Settings,
    get_settings,
)

TEST_JWT_SECRET = "test-only-signing-key-that-is-over-32-characters-long"
TEST_CREDENTIALS_KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


def _configure_isolated_test_environment() -> None:
    """Prevent host dotenv and runtime values from targeting non-test services."""
    database_url = os.environ.get(
        "TEST_DATABASE_URL",
        f"postgresql+psycopg://rtm_test@127.0.0.1:55432/{ISOLATED_TEST_DATABASE_NAME}",
    )
    try:
        parsed_url = make_url(database_url)
    except ArgumentError as exc:
        raise RuntimeError("TEST_DATABASE_URL is invalid; refusing to load the test app.") from exc
    if (
        parsed_url.database != ISOLATED_TEST_DATABASE_NAME
        or parsed_url.host not in {"localhost", "127.0.0.1", "::1"}
    ):
        raise RuntimeError(
            "TEST_DATABASE_URL must target the dedicated loopback-only test database."
        )

    os.environ.update(
        {
            "APP_ENV": "test",
            "DATABASE_URL": database_url,
            "TEST_DATABASE_NAME": ISOLATED_TEST_DATABASE_NAME,
            "JWT_SECRET_KEY": TEST_JWT_SECRET,
            "REDIS_URL": "redis://127.0.0.1:56379/0",
            "CELERY_BROKER_URL": "redis://127.0.0.1:56379/1",
            "CELERY_RESULT_BACKEND": "redis://127.0.0.1:56379/2",
            "WORKER_ENABLED": "false",
            "QUEUE_REQUIRE_REDIS": "false",
        }
    )
    for name in tuple(os.environ):
        if name in {"GEMINI_API_KEYS", "TARGET_CREDENTIALS_ENCRYPTION_KEY"} or name.startswith(
            "GEMINI_API_KEY_"
        ):
            os.environ.pop(name, None)


_configure_isolated_test_environment()

from app.api.deps import get_auth_service  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402
from app.models.workspace import (  # noqa: E402
    Workspace,
    WorkspaceMembership,
    WorkspaceMembershipStatus,
)
from app.services.auth_service import AuthService  # noqa: E402


class AcceptanceWorkspaceClient(TestClient):
    """Provide an explicit active workspace for authenticated integration requests."""

    def __init__(self, app, *, db: Session) -> None:
        self._acceptance_db = db
        super().__init__(app)

    def request(self, method: str, url: str, **kwargs):
        headers = dict(kwargs.get("headers") or {})
        workspace_id = self._acceptance_db.info.get("acceptance_workspace_id")
        if workspace_id is not None and not any(
            name.lower() == "x-workspace-id" for name in headers
        ):
            headers["X-Workspace-ID"] = str(workspace_id)
        kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


def make_test_settings(**overrides: object) -> Settings:
    """Build deterministic Settings for tests without reading host .env files."""
    defaults: dict[str, object] = {
        "APP_ENV": "test",
        "JWT_SECRET_KEY": TEST_JWT_SECRET,
        "TARGET_CREDENTIALS_ENCRYPTION_KEY": TEST_CREDENTIALS_KEY,
        "JWT_ALGORITHM": "HS256",
        "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": 30,
        "ALLOW_DEV_REGISTRATION": True,
        "CORS_ORIGINS": ["http://localhost:5173"],
        "WORKER_ENABLED": True,
        "QUEUE_REQUIRE_REDIS": False,
        "TEST_DATABASE_NAME": ISOLATED_TEST_DATABASE_NAME,
        "DATABASE_URL": os.environ.get(
            "TEST_DATABASE_URL",
            f"postgresql+psycopg://rtm_test@127.0.0.1:55432/{ISOLATED_TEST_DATABASE_NAME}",
        ),
        "REDIS_URL": "redis://127.0.0.1:56379/0",
        "CELERY_BROKER_URL": "redis://127.0.0.1:56379/1",
        "CELERY_RESULT_BACKEND": "redis://127.0.0.1:56379/2",
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


@pytest.fixture(scope="session")
def migrated_pg_database() -> Generator[None, None, None]:
    """Apply the real migration chain to the dedicated disposable test database."""
    db_url = os.environ.get("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("TEST_DATABASE_URL not set; skipping live PostgreSQL integration test.")

    config = AlembicConfig(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    yield


@pytest.fixture()
def pg_session(migrated_pg_database: None) -> Generator[Session, None, None]:
    """Provide an isolated PostgreSQL session wrapped in a rolled-back transaction."""
    db_url = os.environ.get("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("TEST_DATABASE_URL not set; skipping live PostgreSQL integration test.")

    parsed_url = make_url(db_url)
    if (
        parsed_url.database != ISOLATED_TEST_DATABASE_NAME
        or parsed_url.host not in {"localhost", "127.0.0.1", "::1"}
    ):
        pytest.fail(
            "TEST_DATABASE_URL must target the dedicated loopback-only test database.",
            pytrace=False,
        )

    engine = create_engine(db_url, pool_pre_ping=True, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - configured integration DB must be available
        pytest.fail(
            "The configured dedicated PostgreSQL test database is unavailable "
            f"({type(exc).__name__}).",
            pytrace=False,
        )

    connection = engine.connect()
    transaction = connection.begin()
    testing_session = sessionmaker(bind=connection, autoflush=False, expire_on_commit=False)()

    # Override commit inside test transaction with flush so rollback keeps DB spotless.
    testing_session.commit = testing_session.flush  # type: ignore[method-assign]

    def assign_acceptance_workspace(
        session: Session,
        _flush_context: object,
        _instances: object,
    ) -> None:
        users = [obj for obj in session.new if isinstance(obj, User)]
        workspace_id = session.info.get("acceptance_workspace_id")
        if workspace_id is None and not users:
            return
        if workspace_id is None:
            owner = users[0]
            owner.id = owner.id or uuid4()
            workspace_id = uuid4()
            session.info["acceptance_workspace_id"] = workspace_id
            session.add(
                Workspace(
                    id=workspace_id,
                    name="Acceptance Test Workspace",
                    slug=f"acceptance-{uuid4().hex}",
                    created_by=owner.id,
                )
            )
        for user in users:
            user.id = user.id or uuid4()
            session.add(
                WorkspaceMembership(
                    workspace_id=workspace_id,
                    user_id=user.id,
                    role=user.role or UserRole.VIEWER,
                    status=WorkspaceMembershipStatus.ACTIVE,
                    is_active=True,
                )
            )
        for obj in session.new:
            if hasattr(obj, "workspace_id") and obj.workspace_id is None:
                obj.workspace_id = workspace_id

    event.listen(testing_session, "before_flush", assign_acceptance_workspace)

    try:
        yield testing_session
    finally:
        event.remove(testing_session, "before_flush", assign_acceptance_workspace)
        testing_session.close()
        transaction.rollback()
        connection.close()
        engine.dispose()


@pytest.fixture()
def pg_client(pg_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to an isolated PostgreSQL transaction."""
    settings = make_test_settings()
    app = create_app(settings_override=settings)

    def _override_db() -> Generator[Session, None, None]:
        yield pg_session

    def _override_auth_service() -> AuthService:
        return AuthService(db=pg_session, settings=settings)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_auth_service] = _override_auth_service
    app.dependency_overrides[get_settings] = lambda: settings

    with AcceptanceWorkspaceClient(app, db=pg_session) as client:
        yield client
