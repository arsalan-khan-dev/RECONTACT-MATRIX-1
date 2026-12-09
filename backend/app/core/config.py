"""Validated application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

ISOLATED_TEST_DATABASE_NAME = "rtm_acceptance_20261207_2147"


class Settings(BaseSettings):
    """Central runtime configuration for the ReconTact Matrix backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "ReconTact Matrix"
    APP_ENV: Literal["development", "test", "production"] = "development"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Authentication & Registration
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ALLOW_DEV_REGISTRATION: bool = False

    # CORS
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Database & Cache
    DATABASE_URL: str
    REDIS_URL: str = "redis://redis:6379/0"
    REPORT_STORAGE_DIR: str = "storage/reports"
    POSTGRES_DB: str | None = None
    POSTGRES_USER: str | None = None
    POSTGRES_PASSWORD: str | None = None
    POSTGRES_HOST: str | None = None
    POSTGRES_PORT: int | None = None
    TEST_DATABASE_NAME: str | None = None

    # Celery Queue
    CELERY_BROKER_URL: str | None = None
    CELERY_RESULT_BACKEND: str | None = None
    CELERY_TASK_DEFAULT_QUEUE: str = "recontact.queue"
    CELERY_TASK_SERIALIZER: Literal["json"] = "json"
    CELERY_RESULT_SERIALIZER: Literal["json"] = "json"
    CELERY_ACCEPT_CONTENT: Literal["json"] = "json"
    CELERY_WORKER_CONCURRENCY: int = 2
    CELERY_WORKER_PREFETCH_MULTIPLIER: int = 1
    CELERY_WORKER_MAX_TASKS_PER_CHILD: int = 100
    CELERY_TASK_SOFT_TIME_LIMIT: int = 30
    CELERY_TASK_TIME_LIMIT: int = 45
    CELERY_VISIBILITY_TIMEOUT: int = 3600
    CELERY_BROKER_CONNECTION_MAX_RETRIES: int = 10
    CELERY_TASK_MAX_RETRIES: int = 3
    CELERY_TASK_ACKS_LATE: bool = True
    CELERY_TASK_REJECT_ON_WORKER_LOST: bool = True
    CELERY_OUTBOX_MAX_ATTEMPTS: int = 3
    CELERY_OUTBOX_BATCH_SIZE: int = 50
    CELERY_OUTBOX_LEASE_SECONDS: int = 300
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # Milestone B worker and queue boundaries
    WORKER_ENABLED: bool = True
    WORKER_QUEUE_NAME: str = "recontact.queue"
    WORKER_MAX_ATTEMPTS: int = 3
    OUTBOX_MAX_ATTEMPTS: int = 5
    OUTBOX_DISPATCH_TIMEOUT_SECONDS: int = 30
    QUEUE_REQUIRE_REDIS: bool = False

    @model_validator(mode="after")
    def validate_production_registration(self) -> "Settings":
        if self.APP_ENV == "production" and self.ALLOW_DEV_REGISTRATION:
            raise ValueError("ALLOW_DEV_REGISTRATION must be false when APP_ENV=production")
        return self

    @model_validator(mode="after")
    def validate_celery_limits(self) -> "Settings":
        if self.CELERY_TASK_SOFT_TIME_LIMIT >= self.CELERY_TASK_TIME_LIMIT:
            raise ValueError(
                "CELERY_TASK_SOFT_TIME_LIMIT must be less than CELERY_TASK_TIME_LIMIT."
            )
        return self

    @model_validator(mode="after")
    def validate_production_runtime(self) -> "Settings":
        if self.APP_ENV != "production":
            return self

        if "*" in self.CORS_ORIGINS:
            raise ValueError("CORS_ORIGINS must not contain '*' in production.")
        if not self.REDIS_URL or "CHANGE_ME" in self.REDIS_URL.upper():
            raise ValueError("REDIS_URL must not use a placeholder in production.")
        if not self.REDIS_URL.startswith(("redis://", "rediss://")):
            raise ValueError("REDIS_URL must use redis:// or rediss://.")
        if not self.REPORT_STORAGE_DIR.strip():
            raise ValueError("REPORT_STORAGE_DIR must be configured in production.")
        if not self.REPORT_STORAGE_DIR.replace("\\", "/").startswith("/"):
            raise ValueError("REPORT_STORAGE_DIR must be an absolute path in production.")
        if self.POSTGRES_PASSWORD and "CHANGE_ME" in self.POSTGRES_PASSWORD.upper():
            raise ValueError("POSTGRES_PASSWORD must not use a placeholder value.")
        return self

    @model_validator(mode="after")
    def validate_test_database_target(self) -> "Settings":
        if self.APP_ENV != "test":
            return self
        if self.TEST_DATABASE_NAME != ISOLATED_TEST_DATABASE_NAME:
            raise ValueError(
                f"TEST_DATABASE_NAME must be {ISOLATED_TEST_DATABASE_NAME!r} in test mode."
            )
        try:
            database_name = make_url(self.DATABASE_URL).database
        except ArgumentError:
            raise ValueError("DATABASE_URL must be valid in test mode.") from None
        if database_name == "recontact_matrix":
            raise ValueError("Test mode must not connect to the authoritative database.")
        if database_name != self.TEST_DATABASE_NAME:
            raise ValueError("DATABASE_URL does not match TEST_DATABASE_NAME.")
        return self

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        """Reject empty, short, or placeholder JWT signing keys."""
        stripped = value.strip()
        if len(stripped) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long.")
        if "CHANGE_ME" in stripped.upper():
            raise ValueError("JWT_SECRET_KEY must not use a placeholder value.")
        return stripped

    @field_validator("JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    @classmethod
    def validate_token_expiry(cls, value: int) -> int:
        """Ensure token lifetime stays within safe bounds (5 min to 24 hours)."""
        if not 5 <= value <= 1440:
            raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be between 5 and 1440.")
        return value

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        """Validate database connection URL is non-empty and free of placeholders."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("DATABASE_URL must be configured.")
        if "CHANGE_ME" in stripped.upper():
            raise ValueError("DATABASE_URL must not contain placeholder credentials.")
        return stripped

    @field_validator("REDIS_URL")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("REDIS_URL must be configured.")
        if "CHANGE_ME" in stripped.upper():
            raise ValueError("REDIS_URL must not contain placeholder credentials.")
        return stripped

    @field_validator("CELERY_BROKER_URL")
    @classmethod
    def validate_celery_broker(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if "CHANGE_ME" in stripped.upper():
            raise ValueError("CELERY_BROKER_URL must not contain placeholder credentials.")
        return stripped or None

    @field_validator("REPORT_STORAGE_DIR")
    @classmethod
    def validate_report_storage_dir(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("REPORT_STORAGE_DIR must be configured.")
        if "CHANGE_ME" in stripped.upper():
            raise ValueError("REPORT_STORAGE_DIR must not use a placeholder path.")
        return stripped

    @field_validator(
        "CELERY_WORKER_CONCURRENCY",
        "CELERY_OUTBOX_BATCH_SIZE",
        "CELERY_BROKER_CONNECTION_MAX_RETRIES",
        "CELERY_TASK_MAX_RETRIES",
        "CELERY_OUTBOX_MAX_ATTEMPTS",
        "CELERY_OUTBOX_LEASE_SECONDS",
    )
    @classmethod
    def validate_positive_queue_integer(cls, value: int) -> int:
        if value < 1:
            raise ValueError("Celery queue integer settings must be at least 1.")
        return value

    @field_validator("CELERY_WORKER_PREFETCH_MULTIPLIER")
    @classmethod
    def validate_prefetch(cls, value: int) -> int:
        if not 1 <= value <= 100:
            raise ValueError("CELERY_WORKER_PREFETCH_MULTIPLIER must be between 1 and 100.")
        return value

    @field_validator("CELERY_WORKER_MAX_TASKS_PER_CHILD")
    @classmethod
    def validate_max_tasks_per_child(cls, value: int) -> int:
        if not 1 <= value <= 10000:
            raise ValueError("CELERY_WORKER_MAX_TASKS_PER_CHILD must be between 1 and 10000.")
        return value

    @field_validator(
        "CELERY_TASK_SOFT_TIME_LIMIT",
        "CELERY_TASK_TIME_LIMIT",
        "CELERY_VISIBILITY_TIMEOUT",
    )
    @classmethod
    def validate_queue_bounds(cls, value: int) -> int:
        if not 1 <= value <= 86400:
            raise ValueError("Celery task and visibility limits must be between 1 and 86400.")
        return value

    @field_validator(
        "WORKER_MAX_ATTEMPTS",
        "OUTBOX_MAX_ATTEMPTS",
        "OUTBOX_DISPATCH_TIMEOUT_SECONDS",
    )
    @classmethod
    def validate_worker_bounds(cls, value: int) -> int:
        if not 1 <= value <= 86400:
            raise ValueError("Worker attempt and timeout settings must be between 1 and 86400.")
        return value

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Parse comma-separated CORS origins from env vars into a clean list."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached validated settings instance."""
    return Settings()
