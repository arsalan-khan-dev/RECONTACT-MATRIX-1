"""Create assessments, findings, and finding_evidence tables for Phase 3.

Revision ID: 0003_assessments_findings
Revises: 0002_target_scope_audit
Create Date: 2026-12-01 23:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_assessments_findings"
down_revision: str | Sequence[str] | None = "0002_target_scope_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create Phase 3 assessment, synthetic finding, and evidence metadata tables."""
    bind = op.get_bind()

    assessment_type_enum = postgresql.ENUM(
        "web", "api", "hybrid", name="assessment_type", create_type=False
    )
    assessment_status_enum = postgresql.ENUM(
        "draft",
        "pending_approval",
        "approved",
        "in_progress",
        "completed",
        "cancelled",
        name="assessment_status",
        create_type=False,
    )
    finding_severity_enum = postgresql.ENUM(
        "critical", "high", "medium", "low", "info", name="finding_severity", create_type=False
    )
    finding_status_enum = postgresql.ENUM(
        "open",
        "triaged",
        "remediated",
        "false_positive",
        "accepted_risk",
        name="finding_status",
        create_type=False,
    )
    risk_priority_enum = postgresql.ENUM(
        "p1", "p2", "p3", "p4", name="risk_priority", create_type=False
    )
    evidence_type_enum = postgresql.ENUM(
        "synthetic_observation",
        "configuration_note",
        "header_snapshot",
        "schema_reference",
        name="evidence_type",
        create_type=False,
    )

    for enum_obj in (
        assessment_type_enum,
        assessment_status_enum,
        finding_severity_enum,
        finding_status_enum,
        risk_priority_enum,
        evidence_type_enum,
    ):
        enum_obj.create(bind, checkfirst=True)

    op.create_table(
        "assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_policy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assessment_type", assessment_type_enum, nullable=False),
        sa.Column(
            "status",
            assessment_status_enum,
            nullable=False,
            server_default=sa.text("'draft'"),
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_assessments_target_id_targets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["scope_policy_id"],
            ["scope_policies.id"],
            name=op.f("fk_assessments_scope_policy_id_scope_policies"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name=op.f("fk_assessments_approved_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_assessments_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_assessments_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessments")),
    )
    op.create_index(op.f("ix_assessments_target_id"), "assessments", ["target_id"], unique=False)
    op.create_index(
        op.f("ix_assessments_scope_policy_id"),
        "assessments",
        ["scope_policy_id"],
        unique=False,
    )
    op.create_index(op.f("ix_assessments_status"), "assessments", ["status"], unique=False)
    op.create_index(
        op.f("ix_assessments_created_by"), "assessments", ["created_by"], unique=False
    )

    op.create_table(
        "findings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("severity", finding_severity_enum, nullable=False),
        sa.Column(
            "status",
            finding_status_enum,
            nullable=False,
            server_default=sa.text("'open'"),
        ),
        sa.Column(
            "risk_priority",
            risk_priority_enum,
            nullable=False,
            server_default=sa.text("'p3'"),
        ),
        sa.Column("risk_score", sa.Numeric(precision=3, scale=1), nullable=True),
        sa.Column("affected_component", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("remediation_guidance", sa.Text(), nullable=False),
        sa.Column("risk_rationale", sa.Text(), nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 0.0 AND risk_score <= 10.0)",
            name=op.f("ck_findings_risk_score_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["assessments.id"],
            name=op.f("fk_findings_assessment_id_assessments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_findings_target_id_targets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_findings_reviewed_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_findings_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_findings_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_findings")),
    )
    op.create_index(op.f("ix_findings_assessment_id"), "findings", ["assessment_id"], unique=False)
    op.create_index(op.f("ix_findings_target_id"), "findings", ["target_id"], unique=False)
    op.create_index(op.f("ix_findings_category"), "findings", ["category"], unique=False)
    op.create_index(op.f("ix_findings_severity"), "findings", ["severity"], unique=False)
    op.create_index(op.f("ix_findings_status"), "findings", ["status"], unique=False)
    op.create_index(op.f("ix_findings_created_by"), "findings", ["created_by"], unique=False)

    op.create_table(
        "finding_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_reference", sa.String(length=64), nullable=False),
        sa.Column("evidence_type", evidence_type_enum, nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("provenance", sa.String(length=80), nullable=False),
        sa.Column("integrity_hash", sa.String(length=64), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["finding_id"],
            ["findings.id"],
            name=op.f("fk_finding_evidence_finding_id_findings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_finding_evidence_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_evidence")),
        sa.UniqueConstraint(
            "finding_id", "evidence_reference", name="uq_finding_evidence_ref"
        ),
    )
    op.create_index(
        op.f("ix_finding_evidence_finding_id"), "finding_evidence", ["finding_id"], unique=False
    )


def downgrade() -> None:
    """Drop Phase 3 tables and enums while preserving Phase 1 and Phase 2 data."""
    bind = op.get_bind()

    op.drop_index(op.f("ix_finding_evidence_finding_id"), table_name="finding_evidence")
    op.drop_table("finding_evidence")

    for idx_name in (
        op.f("ix_findings_created_by"),
        op.f("ix_findings_status"),
        op.f("ix_findings_severity"),
        op.f("ix_findings_category"),
        op.f("ix_findings_target_id"),
        op.f("ix_findings_assessment_id"),
    ):
        op.drop_index(idx_name, table_name="findings")
    op.drop_table("findings")

    for idx_name in (
        op.f("ix_assessments_created_by"),
        op.f("ix_assessments_status"),
        op.f("ix_assessments_scope_policy_id"),
        op.f("ix_assessments_target_id"),
    ):
        op.drop_index(idx_name, table_name="assessments")
    op.drop_table("assessments")

    for enum_name in (
        "evidence_type",
        "risk_priority",
        "finding_status",
        "finding_severity",
        "assessment_status",
        "assessment_type",
    ):
        postgresql.ENUM(name=enum_name).drop(bind, checkfirst=True)
