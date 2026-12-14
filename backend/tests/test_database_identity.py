"""Tests for fail-closed isolated database startup validation."""

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import (
    ISOLATED_ACCEPTANCE_DATABASE_NAME,
    ISOLATED_TEST_DATABASE_NAME,
    Settings,
)
from app.db import verify_database
from tests.conftest import make_test_settings


class _FakeConnection:
    def __init__(self, database_name: str) -> None:
        self.database_name = database_name

    def __enter__(self) -> "_FakeConnection":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def scalar(self, _statement: object) -> str:
        return self.database_name


class _FakeEngine:
    def __init__(self, database_name: str) -> None:
        self.database_name = database_name
        self.disposed = False

    def connect(self) -> _FakeConnection:
        return _FakeConnection(self.database_name)

    def dispose(self) -> None:
        self.disposed = True


def test_test_settings_require_exact_isolated_database() -> None:
    with pytest.raises(ValueError, match="authoritative database"):
        make_test_settings(
            DATABASE_URL="postgresql+psycopg://user:pass@postgres:5432/recontact_matrix"
        )

    with pytest.raises(ValueError, match="does not match"):
        make_test_settings(
            DATABASE_URL="postgresql+psycopg://user:pass@postgres:5432/rtm_devtest"
        )


def test_test_settings_reject_acceptance_database_and_non_loopback_hosts() -> None:
    with pytest.raises(ValueError, match="TEST_DATABASE_NAME"):
        make_test_settings(
            TEST_DATABASE_NAME=ISOLATED_ACCEPTANCE_DATABASE_NAME,
            DATABASE_URL=(
                "postgresql+psycopg://user:pass@127.0.0.1:5432/"
                f"{ISOLATED_ACCEPTANCE_DATABASE_NAME}"
            ),
        )

    with pytest.raises(ValueError, match="loopback"):
        make_test_settings(
            DATABASE_URL=(
                f"postgresql+psycopg://user:pass@postgres:5432/{ISOLATED_TEST_DATABASE_NAME}"
            )
        )


def test_acceptance_settings_use_the_separate_acceptance_database() -> None:
    settings = Settings(
        _env_file=None,
        APP_ENV="acceptance",
        JWT_SECRET_KEY="test-only-signing-key-that-is-over-32-characters-long",
        DATABASE_URL=(
            "postgresql+psycopg://user:pass@acceptance-postgres:5432/"
            f"{ISOLATED_ACCEPTANCE_DATABASE_NAME}"
        ),
        TEST_DATABASE_NAME=ISOLATED_ACCEPTANCE_DATABASE_NAME,
    )

    assert make_url(settings.DATABASE_URL).database == ISOLATED_ACCEPTANCE_DATABASE_NAME


def test_runtime_identity_check_requires_exact_database(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = _FakeEngine(ISOLATED_TEST_DATABASE_NAME)
    monkeypatch.setattr(
        verify_database,
        "get_settings",
        lambda: make_test_settings(),
    )
    monkeypatch.setattr(verify_database, "create_engine", lambda *_a, **_kw: engine)

    verify_database.verify_database_identity()

    assert engine.disposed is True


def test_runtime_identity_check_rejects_mismatched_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _FakeEngine("recontact_matrix")
    monkeypatch.setattr(
        verify_database,
        "get_settings",
        lambda: make_test_settings(),
    )
    monkeypatch.setattr(verify_database, "create_engine", lambda *_a, **_kw: engine)

    with pytest.raises(RuntimeError, match="does not match"):
        verify_database.verify_database_identity()
    assert engine.disposed is True


def test_runtime_identity_check_fails_closed_when_database_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        verify_database,
        "get_settings",
        lambda: make_test_settings(),
    )

    def unavailable_engine(*_args: object, **_kwargs: object) -> _FakeEngine:
        raise SQLAlchemyError("connection unavailable")

    monkeypatch.setattr(verify_database, "create_engine", unavailable_engine)

    with pytest.raises(RuntimeError, match="Unable to verify isolated database"):
        verify_database.verify_database_identity()


def test_test_settings_url_database_name_is_explicit() -> None:
    settings = make_test_settings()

    assert make_url(settings.DATABASE_URL).database == ISOLATED_TEST_DATABASE_NAME
