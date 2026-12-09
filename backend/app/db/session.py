"""Database and Redis session/health utilities."""

from collections.abc import Generator
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.exceptions import AppError, AuditPersistenceError


@lru_cache
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine from validated settings."""
    settings = get_settings()
    return create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return a cached SQLAlchemy session factory."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    session = get_session_factory()()
    try:
        yield session
    except AuditPersistenceError:
        session.rollback()
        raise
    except AppError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise
    else:
        session.commit()
    finally:
        session.close()


def check_database_health() -> bool:
    """Execute a lightweight query to verify PostgreSQL connectivity."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def check_redis_health(settings_override=None) -> bool:
    """Ping Redis to verify broker/cache connectivity."""
    settings = settings_override or get_settings()
    client: Redis | None = None
    try:
        client = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)
        return bool(client.ping())
    except (RedisError, ValueError):
        return False
    finally:
        if client is not None:
            client.close()


def check_report_storage_health(settings_override=None) -> bool:
    """Verify the configured report artifact root is writable."""
    settings = settings_override or get_settings()
    try:
        root = Path(settings.REPORT_STORAGE_DIR).resolve()
        root.mkdir(parents=True, exist_ok=True)
        probe = root / f".healthcheck-{uuid4().hex}"
        probe.write_bytes(b"health")
        probe.unlink()
        return True
    except (OSError, ValueError):
        return False
