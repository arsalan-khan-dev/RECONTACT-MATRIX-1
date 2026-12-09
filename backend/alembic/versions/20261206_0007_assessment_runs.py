"""Milestone B1 assessment run data and lifecycle foundation.

Revision ID: 0007_assessment_runs
Revises: 0006_milestone_a_hardening
Create Date: 2026-12-06 01:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_assessment_runs"
down_revision: str | Sequence[str] | None = "0006_milestone_a_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    run_status = postgresql.ENUM(
        "draft",
        "pending_approval",
        "approved",
        "queued",
        "dispatching",
        "running",
        "pause_requested",
        "paused",
        "resume_requested",
        "cancelling",
        "cancelled",
        "completed",
        "failed",
        "expired",
        "rejected",
        name="assessment_run_status",
        create_type=False,
    )
    approval_decision = postgresql.ENUM(
        "pending",
        "approved",
        "rejected",
        "revoked",
        name="run_approval_decision",
        create_type=False,
    )
    run_status.create(bind, checkfirst=True)
    approval_decision.create(bind, checkfirst=True)

    op.create_table(
        "assessment_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column("status", run_status, nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scope_policy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_policy_version", sa.Integer(), nullable=False),
        sa.Column("authorization_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("profile_id", sa.String(64), nullable=False),
        sa.Column("profile_version", sa.String(32), nullable=False),
        sa.Column("synthetic_fixture_id", sa.String(128), nullable=False),
        sa.Column("plan_hash", sa.String(64), nullable=False),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("current_attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelling_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id"], ["assessments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["scope_policy_id"], ["scope_policies.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["authorization_id"], ["assessment_authorizations.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("assessment_id", "run_number", name=op.f("uq_assessment_runs_number")),
        sa.UniqueConstraint(
            "idempotency_key", name=op.f("uq_assessment_runs_idempotency_key")
        ),
        sa.CheckConstraint("run_number >= 1", name=op.f("ck_assessment_runs_number_positive")),
        sa.CheckConstraint(
            "revision >= 1", name=op.f("ck_assessment_runs_revision_positive")
        ),
        sa.CheckConstraint(
            "current_attempt >= 0", name=op.f("ck_assessment_runs_attempt_nonnegative")
        ),
        sa.CheckConstraint(
            "length(plan_hash) = 64", name=op.f("ck_assessment_runs_plan_hash_length")
        ),
        sa.CheckConstraint(
            "length(idempotency_key) BETWEEN 8 AND 128",
            name=op.f("ck_assessment_runs_idempotency_key_length"),
        ),
    )
    op.create_index(
        op.f("ix_assessment_runs_assessment_id"),
        "assessment_runs",
        ["assessment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_runs_status"),
        "assessment_runs",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_runs_created_by"),
        "assessment_runs",
        ["created_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_runs_submitted_by"),
        "assessment_runs",
        ["submitted_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_runs_approved_by"),
        "assessment_runs",
        ["approved_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_runs_scope_policy_id"),
        "assessment_runs",
        ["scope_policy_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_runs_authorization_id"),
        "assessment_runs",
        ["authorization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_runs_correlation_id"),
        "assessment_runs",
        ["correlation_id"],
        unique=False,
    )

    op.create_table(
        "run_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("decision", approval_decision, nullable=False),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("plan_hash", sa.String(64), nullable=False),
        sa.Column("scope_policy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_policy_version", sa.Integer(), nullable=False),
        sa.Column("authorization_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("profile_id", sa.String(64), nullable=False),
        sa.Column("profile_version", sa.String(32), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["assessment_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["scope_policy_id"], ["scope_policies.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["authorization_id"], ["assessment_authorizations.id"], ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "run_id", "decision_number", name=op.f("uq_run_approvals_decision_number")
        ),
        sa.CheckConstraint(
            "decision_number >= 1",
            name=op.f("ck_run_approvals_decision_number_positive"),
        ),
        sa.CheckConstraint(
            "length(plan_hash) = 64", name=op.f("ck_run_approvals_plan_hash_length")
        ),
    )
    op.create_index(
        op.f("ix_run_approvals_run_id"),
        "run_approvals",
        ["run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_run_approvals_decision"),
        "run_approvals",
        ["decision"],
        unique=False,
    )
    op.create_index(
        op.f("ix_run_approvals_reviewer_id"),
        "run_approvals",
        ["reviewer_id"],
        unique=False,
    )

    op.create_table(
        "run_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("previous_status", run_status, nullable=True),
        sa.Column("new_status", run_status, nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["assessment_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint(
            "run_id", "sequence_no", name=op.f("uq_run_events_sequence")
        ),
        sa.CheckConstraint(
            "sequence_no >= 1", name=op.f("ck_run_events_sequence_positive")
        ),
    )
    op.create_index(
        op.f("ix_run_events_run_id"),
        "run_events",
        ["run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_run_events_event_type"),
        "run_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_run_events_actor_id"),
        "run_events",
        ["actor_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_run_events_correlation_id"),
        "run_events",
        ["correlation_id"],
        unique=False,
    )

    op.execute(
        """
        CREATE FUNCTION prevent_run_event_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'run_events are append-only';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER run_events_append_only
        BEFORE UPDATE OR DELETE ON run_events
        FOR EACH ROW EXECUTE FUNCTION prevent_run_event_mutation();
        """
    )

    op.execute(
        """
        CREATE FUNCTION prevent_run_approval_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'run_approvals are append-only';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER run_approvals_append_only
        BEFORE UPDATE OR DELETE ON run_approvals
        FOR EACH ROW EXECUTE FUNCTION prevent_run_approval_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS run_approvals_append_only ON run_approvals")
    op.execute("DROP FUNCTION IF EXISTS prevent_run_approval_mutation()")
    op.execute("DROP TRIGGER IF EXISTS run_events_append_only ON run_events")
    op.execute("DROP FUNCTION IF EXISTS prevent_run_event_mutation()")
    op.drop_table("run_events")
    op.drop_table("run_approvals")
    op.drop_table("assessment_runs")
    run_status = postgresql.ENUM(name="assessment_run_status")
    approval_decision = postgresql.ENUM(name="run_approval_decision")
    approval_decision.drop(bind=op.get_bind(), checkfirst=True)
    run_status.drop(bind=op.get_bind(), checkfirst=True)
