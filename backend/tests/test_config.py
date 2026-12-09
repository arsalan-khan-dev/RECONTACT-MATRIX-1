"""Configuration validation unit tests."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from tests.conftest import TEST_JWT_SECRET


def test_settings_accepts_valid_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid env settings load and parse comma-separated CORS origins."""
    monkeypatch.delenv("ALLOW_DEV_REGISTRATION", raising=False)
    settings = Settings(
        _env_file=None,
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/recontact",
        CORS_ORIGINS="http://localhost:5173, http://127.0.0.1:5173",
    )
    assert settings.CORS_ORIGINS == ["http://localhost:5173", "http://127.0.0.1:5173"]
    assert settings.ALLOW_DEV_REGISTRATION is False


def test_settings_rejects_short_jwt_secret() -> None:
    """Short JWT secrets must fail validation."""
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(
            _env_file=None,
            JWT_SECRET_KEY="too-short",
            DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/recontact",
        )


def test_settings_rejects_placeholder_values() -> None:
    """Placeholder secrets and database URLs must fail startup validation."""
    with pytest.raises(ValidationError, match="placeholder"):
        Settings(
            _env_file=None,
            JWT_SECRET_KEY="CHANGE_ME_GENERATE_RANDOM_32_PLUS_CHAR_SECRET",
            DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/recontact",
        )

    with pytest.raises(ValidationError, match="placeholder"):
        Settings(
            _env_file=None,
            JWT_SECRET_KEY=TEST_JWT_SECRET,
            DATABASE_URL="postgresql+psycopg://app:CHANGE_ME@postgres:5432/db",
        )


def test_settings_rejects_invalid_token_expiry() -> None:
    """Token expiry outside [5, 1440] minutes must fail validation."""
    with pytest.raises(ValidationError, match="between 5 and 1440"):
        Settings(
            _env_file=None,
            JWT_SECRET_KEY=TEST_JWT_SECRET,
            DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/recontact",
            JWT_ACCESS_TOKEN_EXPIRE_MINUTES=1,
        )


def test_production_settings_reject_wildcard_cors_and_relative_report_storage() -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="production-signing-key-over-32-characters-long",
            DATABASE_URL="postgresql+psycopg://user:strongpass@postgres:5432/recontact",
            ALLOW_DEV_REGISTRATION=False,
            CORS_ORIGINS=["*"],
            REDIS_URL="redis://redis:6379/0",
            REPORT_STORAGE_DIR="/app/storage/reports",
        )

    with pytest.raises(ValidationError, match="absolute path"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            JWT_SECRET_KEY="production-signing-key-over-32-characters-long",
            DATABASE_URL="postgresql+psycopg://user:strongpass@postgres:5432/recontact",
            ALLOW_DEV_REGISTRATION=False,
            CORS_ORIGINS=["https://console.example"],
            REDIS_URL="redis://redis:6379/0",
            REPORT_STORAGE_DIR="storage/reports",
        )
