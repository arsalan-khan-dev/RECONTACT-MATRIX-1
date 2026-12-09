"""Shared pytest fixtures for unit and PostgreSQL integration tests."""

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_auth_service
from app.core.config import ISOLATED_TEST_DATABASE_NAME, Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.services.auth_service import AuthService

TEST_JWT_SECRET = "test-only-signing-key-that-is-over-32-characters-long"


def make_test_settings(**overrides: object) -> Settings:
    """Build deterministic Settings for tests without reading host .env files."""
    defaults: dict[str, object] = {
        "APP_ENV": "test",
        "JWT_SECRET_KEY": TEST_JWT_SECRET,
        "JWT_ALGORITHM": "HS256",
        "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": 30,
        "ALLOW_DEV_REGISTRATION": True,
        "CORS_ORIGINS": ["http://localhost:5173"],
        "WORKER_ENABLED": True,
        "QUEUE_REQUIRE_REDIS": False,
        "TEST_DATABASE_NAME": ISOLATED_TEST_DATABASE_NAME,
        "DATABASE_URL": os.environ.get(
            "TEST_DATABASE_URL",
            f"postgresql+psycopg://recontact_app:test@postgres:5432/"
            f"{ISOLATED_TEST_DATABASE_NAME}",
        ),
        "REDIS_URL": os.environ.get("REDIS_URL", "redis://redis:6379/0"),
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


@pytest.fixture()
def pg_session() -> Generator[Session, None, None]:
    """Provide an isolated PostgreSQL session wrapped in a rolled-back transaction."""
    db_url = os.environ.get("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("TEST_DATABASE_URL not set; skipping live PostgreSQL integration test.")

    from sqlalchemy.engine import make_url

    if make_url(db_url).database != ISOLATED_TEST_DATABASE_NAME:
        pytest.fail(
            "TEST_DATABASE_URL must target the isolated acceptance database.",
            pytrace=False,
        )

    engine = create_engine(db_url, pool_pre_ping=True, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - skips cleanly if PG unavailable
        pytest.skip(f"PostgreSQL unavailable for integration test: {exc}")

    Base.metadata.create_all(bind=engine)
    connection = engine.connect()
    transaction = connection.begin()
    testing_session = sessionmaker(bind=connection, autoflush=False, expire_on_commit=False)()

    # Override commit inside test transaction with flush so rollback keeps DB spotless.
    testing_session.commit = testing_session.flush  # type: ignore[method-assign]

    try:
        yield testing_session
    finally:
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

    with TestClient(app) as client:
        yield client
