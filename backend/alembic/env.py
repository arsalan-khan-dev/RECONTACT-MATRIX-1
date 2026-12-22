"""Alembic migration environment reading database URL from Pydantic settings."""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.db.base import Base
from app.models import (  # noqa: F401 — register ORM models
    ApiOperation,
    Assessment,
    AssessmentComparison,
    AssessmentFindingSnapshot,
    AssessmentRun,
    AssessmentSnapshot,
    AssetImportBatch,
    AuditLog,
    BootstrapState,
    DiscoveredAsset,
    Finding,
    FindingEvidence,
    OpenApiImportBatch,
    ProtocolInventoryImport,
    ReportArtifact,
    ReportRecord,
    RunApproval,
    RunDispatchAttempt,
    RunDispatchOutbox,
    RunEvent,
    ScopePolicy,
    Target,
    TargetCredential,
    User,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_url() -> str:
    return get_settings().DATABASE_URL


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without a live DB connection."""
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using the configured PostgreSQL engine."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _get_url()

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
