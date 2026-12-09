"""Add exact-host authorization scope and authorized-config dispatch support.

Revision ID: 0011_auth_scope_governance
Revises: 0010_controlled_local_modes
Create Date: 2026-12-07 02:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011_auth_scope_governance"
down_revision: str | Sequence[str] | None = "0010_controlled_local_modes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EXECUTION_MODE_CHECK = (
    "execution_mode IN "
    "('synthetic', 'controlled_local', 'authorized_architecture', 'authorized_config')"
)


def _replace_execution_mode_check(table: str, constraint: str) -> None:
    op.drop_constraint(op.f(constraint), table, type_="check")
    op.create_check_constraint(op.f(constraint), table, _EXECUTION_MODE_CHECK)


def upgrade() -> None:
    ownership_status = postgresql.ENUM(
        "pending",
        "verified",
        "rejected",
        name="ownership_verification_status",
        create_type=False,
    )
    ownership_status.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "assessment_authorizations",
        sa.Column(
            "authorized_hostnames",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "assessment_authorizations",
        sa.Column("evidence_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "assessment_authorizations",
        sa.Column(
            "ownership_verification_status",
            ownership_status,
            nullable=False,
            server_default="pending",
        ),
    )
    op.create_check_constraint(
        op.f("ck_assessment_authorizations_ownership_verification_status_allowed"),
        "assessment_authorizations",
        "ownership_verification_status IN ('pending', 'verified', 'rejected')",
    )
    op.create_index(
        op.f("ix_assessment_authorizations_ownership_verification_status"),
        "assessment_authorizations",
        ["ownership_verification_status"],
        unique=False,
    )
    op.create_check_constraint(
        op.f("ck_assessment_authorizations_authorized_hostnames_array"),
        "assessment_authorizations",
        "jsonb_typeof(authorized_hostnames) = 'array'",
    )
    op.create_check_constraint(
        op.f("ck_assessment_authorizations_evidence_metadata_object"),
        "assessment_authorizations",
        "evidence_metadata IS NULL OR ("
        "jsonb_typeof(evidence_metadata) = 'object' "
        "AND evidence_metadata ? 'type' "
        "AND evidence_metadata->>'type' IN "
        "('authorization_letter', 'domain_control', 'contract') "
        "AND (evidence_metadata - ARRAY['type', 'sha256']::text[]) = '{}'::jsonb "
        "AND (NOT (evidence_metadata ? 'sha256') OR ("
        "jsonb_typeof(evidence_metadata->'sha256') = 'string' "
        "AND evidence_metadata->>'sha256' ~ '^[A-Fa-f0-9]{64}$')))",
    )

    op.add_column(
        "scope_policies",
        sa.Column(
            "allowed_hostnames",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.create_check_constraint(
        op.f("ck_scope_policies_allowed_hostnames_array"),
        "scope_policies",
        "jsonb_typeof(allowed_hostnames) = 'array'",
    )

    op.add_column("assessment_runs", sa.Column("target_hostname", sa.String(253), nullable=True))
    op.create_check_constraint(
        op.f("ck_assessment_runs_assessment_run_target_hostname_mode"),
        "assessment_runs",
        "(execution_mode = 'authorized_config' AND target_hostname IS NOT NULL "
        "AND length(target_hostname) BETWEEN 1 AND 253) OR "
        "(execution_mode != 'authorized_config' AND target_hostname IS NULL)",
    )
    op.add_column("run_approvals", sa.Column("target_hostname", sa.String(253), nullable=True))

    _replace_execution_mode_check(
        "assessment_runs",
        "ck_assessment_runs_assessment_run_execution_mode_allowed",
    )
    _replace_execution_mode_check(
        "run_approvals",
        "ck_run_approvals_run_approval_execution_mode_allowed",
    )
    _replace_execution_mode_check(
        "findings",
        "ck_findings_finding_execution_mode_allowed",
    )
    _replace_execution_mode_check(
        "finding_evidence",
        "ck_finding_evidence_evidence_execution_mode_allowed",
    )
    _replace_execution_mode_check(
        "assessment_finding_snapshots",
        "ck_assessment_finding_snapshots_finding_snapshot_execution_mode_allowed",
    )

    op.drop_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        "task_name IN "
        "('worker.health', 'synthetic.run', 'controlled_local.run', 'authorized_config.run')",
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
        "task_name IN ('worker.health', 'synthetic.run', 'controlled_local.run')",
    )

    for table, constraint in (
        (
            "assessment_finding_snapshots",
            "ck_assessment_finding_snapshots_finding_snapshot_execution_mode_allowed",
        ),
        ("finding_evidence", "ck_finding_evidence_evidence_execution_mode_allowed"),
        ("findings", "ck_findings_finding_execution_mode_allowed"),
        ("run_approvals", "ck_run_approvals_run_approval_execution_mode_allowed"),
        ("assessment_runs", "ck_assessment_runs_assessment_run_execution_mode_allowed"),
    ):
        op.drop_constraint(op.f(constraint), table, type_="check")
        op.create_check_constraint(
            op.f(constraint),
            table,
            "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture')",
        )

    op.drop_constraint(
        op.f("ck_assessment_runs_assessment_run_target_hostname_mode"),
        "assessment_runs",
        type_="check",
    )
    op.drop_column("run_approvals", "target_hostname")
    op.drop_column("assessment_runs", "target_hostname")

    op.drop_constraint(
        op.f("ck_scope_policies_allowed_hostnames_array"),
        "scope_policies",
        type_="check",
    )
    op.drop_column("scope_policies", "allowed_hostnames")
    op.drop_constraint(
        op.f("ck_assessment_authorizations_authorized_hostnames_array"),
        "assessment_authorizations",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_assessment_authorizations_evidence_metadata_object"),
        "assessment_authorizations",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_assessment_authorizations_ownership_verification_status_allowed"),
        "assessment_authorizations",
        type_="check",
    )
    op.drop_index(
        op.f("ix_assessment_authorizations_ownership_verification_status"),
        table_name="assessment_authorizations",
    )
    op.drop_column("assessment_authorizations", "ownership_verification_status")
    op.drop_column("assessment_authorizations", "evidence_metadata")
    op.drop_column("assessment_authorizations", "authorized_hostnames")
    postgresql.ENUM(name="ownership_verification_status").drop(
        op.get_bind(),
        checkfirst=True,
    )
