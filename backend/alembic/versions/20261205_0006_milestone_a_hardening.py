"""Milestone A: bootstrap state, assessment review attribution, and append-only audit.

Revision ID: 0006_milestone_a_hardening
Revises: 0005_dashboard_history_reports
Create Date: 2026-12-05 12:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_milestone_a_hardening"
down_revision: str | Sequence[str] | None = "0005_dashboard_history_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    op.create_table(
        "bootstrap_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("initial_admin_id", sa.UUID(), nullable=True),
        sa.Column("bootstrapped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["initial_admin_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("initial_admin_id", name=op.f("uq_bootstrap_state_initial_admin_id")),
        sa.CheckConstraint("id = 1", name=op.f("ck_bootstrap_state_bootstrap_state_single_row")),
    )
    bind.execute(
        sa.text(
            "INSERT INTO bootstrap_state "
            "(id, initial_admin_id, bootstrapped_at, created_at, updated_at) "
            "VALUES (1, NULL, NULL, now(), now())"
        )
    )
    bind.execute(
        sa.text(
            """
            WITH oldest_admin AS (
                SELECT id, created_at
                FROM users
                WHERE role = 'admin' AND is_active = true
                ORDER BY created_at ASC, id ASC
                LIMIT 1
            )
            UPDATE bootstrap_state
            SET initial_admin_id = oldest_admin.id,
                bootstrapped_at = oldest_admin.created_at,
                updated_at = now()
            FROM oldest_admin
            WHERE bootstrap_state.id = 1
            """
        )
    )

    op.add_column(
        "assessments",
        sa.Column("submitted_by", sa.UUID(), nullable=True),
    )
    op.add_column(
        "assessments",
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "assessments",
        sa.Column("reviewed_by", sa.UUID(), nullable=True),
    )
    op.add_column(
        "assessments",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "assessments",
        sa.Column("review_note", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_assessments_submitted_by_users"),
        "assessments",
        "users",
        ["submitted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_assessments_reviewed_by_users"),
        "assessments",
        "users",
        ["reviewed_by"],
        ["id"],
        ondelete="SET NULL",
    )
    bind.execute(
        sa.text(
            """
            UPDATE assessments
            SET submitted_by = created_by,
                submitted_at = CASE
                    WHEN status IN ('pending_approval', 'approved', 'in_progress', 'completed')
                    THEN updated_at
                    ELSE NULL
                END,
                reviewed_by = approved_by,
                reviewed_at = approved_at
            WHERE status IN ('pending_approval', 'approved', 'in_progress', 'completed')
               OR approved_by IS NOT NULL
            """
        )
    )

    op.execute(
        """
        CREATE FUNCTION prevent_audit_log_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs are append-only';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_logs_append_only
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()")
    op.drop_constraint(
        op.f("fk_assessments_reviewed_by_users"),
        "assessments",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_assessments_submitted_by_users"),
        "assessments",
        type_="foreignkey",
    )
    op.drop_column("assessments", "review_note")
    op.drop_column("assessments", "reviewed_at")
    op.drop_column("assessments", "reviewed_by")
    op.drop_column("assessments", "submitted_at")
    op.drop_column("assessments", "submitted_by")
    op.drop_table("bootstrap_state")
