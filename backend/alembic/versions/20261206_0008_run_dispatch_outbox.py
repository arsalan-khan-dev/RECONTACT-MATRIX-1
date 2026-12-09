"""Transactional outbox and run dispatch attempt history.

Revision ID: 0008_run_dispatch_outbox
Revises: 0007_assessment_runs
Create Date: 2026-12-06 02:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_run_dispatch_outbox"
down_revision: str | Sequence[str] | None = "0007_assessment_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    dispatch_status = postgresql.ENUM(
        "pending",
        "retry_wait",
        "delivered",
        "blocked",
        "failed",
        name="run_dispatch_status",
        create_type=False,
    )
    attempt_status = postgresql.ENUM(
        "pending",
        "retry_scheduled",
        "delivered",
        "blocked",
        "failed",
        name="run_dispatch_attempt_status",
        create_type=False,
    )
    request_type = postgresql.ENUM(
        "initial",
        "retry",
        name="run_dispatch_request_type",
        create_type=False,
    )
    dispatch_status.create(bind, checkfirst=True)
    attempt_status.create(bind, checkfirst=True)
    request_type.create(bind, checkfirst=True)

    op.create_table(
        "run_dispatch_outbox",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_name", sa.String(64), nullable=False),
        sa.Column("plan_hash", sa.String(64), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(), nullable=False),
        sa.Column("status", dispatch_status, nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("request_correlation_id", sa.String(64), nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"], ["assessment_runs.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("run_id", name=op.f("uq_run_dispatch_outbox_run")),
        sa.CheckConstraint(
            "attempt_count BETWEEN 1 AND 5",
            name=op.f("ck_run_dispatch_outbox_attempt_count_bounds"),
        ),
        sa.CheckConstraint(
            "length(plan_hash) = 64",
            name=op.f("ck_run_dispatch_outbox_plan_hash_length"),
        ),
        sa.CheckConstraint(
            "task_name IN ('worker.health', 'synthetic.run')",
            name=op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        ),
    )
    op.create_index(
        op.f("ix_run_dispatch_outbox_status"),
        "run_dispatch_outbox",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_run_dispatch_outbox_correlation_id"),
        "run_dispatch_outbox",
        ["correlation_id"],
        unique=False,
    )
    op.create_index(
        "ix_run_dispatch_outbox_status_available_at",
        "run_dispatch_outbox",
        ["status", "available_at"],
        unique=False,
    )

    op.create_table(
        "run_dispatch_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("outbox_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("request_type", request_type, nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("status", attempt_status, nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("request_correlation_id", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("retry_of_attempt_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["outbox_id"], ["run_dispatch_outbox.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["retry_of_attempt_id"], ["run_dispatch_attempts.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "outbox_id",
            "attempt_number",
            name=op.f("uq_run_dispatch_attempts_number"),
        ),
        sa.UniqueConstraint(
            "idempotency_key",
            name=op.f("uq_run_dispatch_attempts_idempotency_key"),
        ),
        sa.CheckConstraint(
            "attempt_number BETWEEN 1 AND 5",
            name=op.f("ck_run_dispatch_attempts_attempt_number_bounds"),
        ),
        sa.CheckConstraint(
            "length(idempotency_key) BETWEEN 8 AND 128",
            name=op.f("ck_run_dispatch_attempts_idempotency_key_length"),
        ),
        sa.CheckConstraint(
            "length(correlation_id) BETWEEN 8 AND 64",
            name=op.f("ck_run_dispatch_attempts_correlation_length"),
        ),
        sa.CheckConstraint(
            "length(request_correlation_id) BETWEEN 8 AND 64",
            name=op.f("ck_run_dispatch_attempts_request_correlation_length"),
        ),
        sa.CheckConstraint(
            "(request_type = 'initial' AND attempt_number = 1 "
            "AND retry_of_attempt_id IS NULL) OR "
            "(request_type = 'retry' AND attempt_number > 1 "
            "AND retry_of_attempt_id IS NOT NULL)",
            name=op.f("ck_run_dispatch_attempts_retry_attempt_link"),
        ),
    )
    op.create_index(
        op.f("ix_run_dispatch_attempts_outbox_id"),
        "run_dispatch_attempts",
        ["outbox_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_run_dispatch_attempts_status"),
        "run_dispatch_attempts",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("run_dispatch_attempts")
    op.drop_table("run_dispatch_outbox")
    postgresql.ENUM(name="run_dispatch_request_type").drop(
        bind=op.get_bind(),
        checkfirst=True,
    )
    postgresql.ENUM(name="run_dispatch_attempt_status").drop(
        bind=op.get_bind(),
        checkfirst=True,
    )
    postgresql.ENUM(name="run_dispatch_status").drop(
        bind=op.get_bind(),
        checkfirst=True,
    )
