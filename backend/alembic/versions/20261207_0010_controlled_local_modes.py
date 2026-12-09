"""Add execution-mode provenance and controlled-local dispatch support.

Revision ID: 0010_controlled_local_modes
Revises: 0009_synthetic_mvp
Create Date: 2026-12-07 01:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_controlled_local_modes"
down_revision: str | Sequence[str] | None = "0009_synthetic_mvp"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MODE_CHECK = (
    "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture')"
)


def upgrade() -> None:
    op.add_column(
        "assessment_runs",
        sa.Column("execution_mode", sa.String(32), nullable=False, server_default="synthetic"),
    )
    op.add_column(
        "assessment_runs",
        sa.Column(
            "adapter_id",
            sa.String(80),
            nullable=False,
            server_default="synthetic.fixture.v1",
        ),
    )
    op.add_column("assessment_runs", sa.Column("local_fixture_id", sa.String(80), nullable=True))
    op.create_check_constraint(
        op.f("ck_assessment_runs_assessment_run_execution_mode_allowed"),
        "assessment_runs",
        _MODE_CHECK,
    )
    op.create_check_constraint(
        op.f("ck_assessment_runs_assessment_run_local_fixture_required"),
        "assessment_runs",
        "execution_mode != 'controlled_local' OR local_fixture_id IS NOT NULL",
    )

    op.add_column(
        "run_approvals",
        sa.Column("execution_mode", sa.String(32), nullable=False, server_default="synthetic"),
    )
    op.add_column(
        "run_approvals",
        sa.Column(
            "adapter_id",
            sa.String(80),
            nullable=False,
            server_default="synthetic.fixture.v1",
        ),
    )
    op.create_check_constraint(
        op.f("ck_run_approvals_run_approval_execution_mode_allowed"),
        "run_approvals",
        _MODE_CHECK,
    )

    op.add_column(
        "findings",
        sa.Column("execution_mode", sa.String(32), nullable=False, server_default="synthetic"),
    )
    op.create_check_constraint(
        op.f("ck_findings_finding_execution_mode_allowed"),
        "findings",
        _MODE_CHECK,
    )
    op.add_column(
        "finding_evidence",
        sa.Column("execution_mode", sa.String(32), nullable=False, server_default="synthetic"),
    )
    op.create_check_constraint(
        op.f("ck_finding_evidence_evidence_execution_mode_allowed"),
        "finding_evidence",
        _MODE_CHECK,
    )
    op.add_column(
        "assessment_finding_snapshots",
        sa.Column("execution_mode", sa.String(32), nullable=False, server_default="synthetic"),
    )
    op.create_check_constraint(
        op.f("ck_assessment_finding_snapshots_finding_snapshot_execution_mode_allowed"),
        "assessment_finding_snapshots",
        _MODE_CHECK,
    )
    op.add_column(
        "assessment_authorizations",
        sa.Column("evidence_reference", sa.String(120), nullable=True),
    )

    op.drop_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        "task_name IN ('worker.health', 'synthetic.run', 'controlled_local.run')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        "task_name IN ('worker.health', 'synthetic.run')",
    )

    op.drop_column("assessment_authorizations", "evidence_reference")
    op.drop_constraint(
        op.f("ck_assessment_finding_snapshots_finding_snapshot_execution_mode_allowed"),
        "assessment_finding_snapshots",
        type_="check",
    )
    op.drop_column("assessment_finding_snapshots", "execution_mode")
    op.drop_constraint(
        op.f("ck_finding_evidence_evidence_execution_mode_allowed"),
        "finding_evidence",
        type_="check",
    )
    op.drop_column("finding_evidence", "execution_mode")
    op.drop_constraint(
        op.f("ck_findings_finding_execution_mode_allowed"),
        "findings",
        type_="check",
    )
    op.drop_column("findings", "execution_mode")
    op.drop_constraint(
        op.f("ck_run_approvals_run_approval_execution_mode_allowed"),
        "run_approvals",
        type_="check",
    )
    op.drop_column("run_approvals", "adapter_id")
    op.drop_column("run_approvals", "execution_mode")
    op.drop_constraint(
        op.f("ck_assessment_runs_assessment_run_local_fixture_required"),
        "assessment_runs",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_assessment_runs_assessment_run_execution_mode_allowed"),
        "assessment_runs",
        type_="check",
    )
    op.drop_column("assessment_runs", "local_fixture_id")
    op.drop_column("assessment_runs", "adapter_id")
    op.drop_column("assessment_runs", "execution_mode")
