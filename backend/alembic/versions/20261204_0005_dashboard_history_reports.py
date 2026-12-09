"""Add immutable assessment snapshots, comparisons, and report artifacts.

Revision ID: 0005_dashboard_history_reports
Revises: 0004_security_intelligence
Create Date: 2026-12-04 21:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_dashboard_history_reports"
down_revision: str | Sequence[str] | None = "0004_security_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assessment_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("snapshot_version", sa.Integer(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assessment_status", sa.String(32), nullable=False),
        sa.Column("assessment_type", sa.String(32), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_policy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_policy_version", sa.Integer(), nullable=False),
        sa.Column("aggregate_payload", postgresql.JSONB(), nullable=False),
        sa.Column("timeline_payload", postgresql.JSONB(), nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scope_policy_id"], ["scope_policies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "assessment_id", "snapshot_version", name=op.f("uq_assessment_snapshot_version")
        ),
        sa.CheckConstraint(
            "snapshot_version >= 1", name=op.f("ck_assessment_snapshots_snapshot_version_positive")
        ),
        sa.CheckConstraint(
            "length(source_hash) = 64",
            name=op.f("ck_assessment_snapshots_snapshot_source_hash_length"),
        ),
    )
    op.create_index(
        op.f("ix_assessment_snapshots_assessment_id"), "assessment_snapshots", ["assessment_id"]
    )
    op.create_index(
        op.f("ix_assessment_snapshots_captured_at"), "assessment_snapshots", ["captured_at"]
    )

    op.create_table(
        "assessment_finding_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_snapshot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("affected_component", sa.String(255), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("risk_priority", sa.String(8), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=True),
        sa.Column("origin", sa.String(32), nullable=False),
        sa.Column("cvss_vector", sa.String(100), nullable=True),
        sa.Column("cvss_score", sa.Float(), nullable=True),
        sa.Column("cvss_severity", sa.String(16), nullable=True),
        sa.Column("cvss_version", sa.String(8), nullable=True),
        sa.Column("confidence", sa.String(16), nullable=True),
        sa.Column("confidence_basis", sa.String(1000), nullable=True),
        sa.Column("remediation_guidance", sa.String(4000), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_snapshot_id"], ["assessment_snapshots.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "length(fingerprint) = 64",
            name=op.f("ck_assessment_finding_snapshots_finding_snapshot_fingerprint_length"),
        ),
        sa.CheckConstraint(
            "origin IN ('synthetic_fixture', 'authorized_import', 'unknown', 'legacy')",
            name=op.f("ck_assessment_finding_snapshots_finding_snapshot_origin_allowed"),
        ),
    )
    op.create_index(
        op.f("ix_assessment_finding_snapshots_assessment_snapshot_id"),
        "assessment_finding_snapshots",
        ["assessment_snapshot_id"],
    )
    op.create_index(
        op.f("ix_assessment_finding_snapshots_fingerprint"),
        "assessment_finding_snapshots",
        ["fingerprint"],
    )

    op.create_table(
        "assessment_comparisons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("baseline_assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("current_assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("baseline_snapshot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("current_snapshot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("result_payload", postgresql.JSONB(), nullable=False),
        sa.Column("result_hash", sa.String(64), nullable=False),
        sa.Column("calculated_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["baseline_assessment_id"], ["assessments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["current_assessment_id"], ["assessments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["baseline_snapshot_id"], ["assessment_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["current_snapshot_id"], ["assessment_snapshots.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["calculated_by"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "length(result_hash) = 64",
            name=op.f("ck_assessment_comparisons_comparison_result_hash_length"),
        ),
    )

    op.create_table(
        "report_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("report_type", sa.String(16), nullable=False),
        sa.Column("format", sa.String(16), nullable=False),
        sa.Column("template_version", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="generating"),
        sa.Column("parameters_payload", postgresql.JSONB(), nullable=False),
        sa.Column("canonical_payload_hash", sa.String(64), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["assessment_snapshots.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "report_type IN ('technical', 'executive', 'remediation', 'full')",
            name=op.f("ck_report_records_report_type_allowed"),
        ),
        sa.CheckConstraint(
            "format IN ('pdf', 'html', 'json', 'markdown')",
            name=op.f("ck_report_records_report_format_allowed"),
        ),
        sa.CheckConstraint(
            "status IN ('generating', 'completed', 'failed')",
            name=op.f("ck_report_records_report_status_allowed"),
        ),
        sa.CheckConstraint(
            "length(canonical_payload_hash) = 64",
            name=op.f("ck_report_records_report_payload_hash_length"),
        ),
    )
    op.create_index(op.f("ix_report_records_assessment_id"), "report_records", ["assessment_id"])
    op.create_index(op.f("ix_report_records_snapshot_id"), "report_records", ["snapshot_id"])

    op.create_table(
        "report_artifacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("storage_key", sa.String(255), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["report_id"], ["report_records.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "byte_size >= 0", name=op.f("ck_report_artifacts_report_artifact_size_positive")
        ),
        sa.CheckConstraint(
            "length(sha256) = 64", name=op.f("ck_report_artifacts_report_artifact_hash_length")
        ),
    )
    op.create_index(op.f("ix_report_artifacts_report_id"), "report_artifacts", ["report_id"])
    op.execute(
        """
        CREATE FUNCTION prevent_phase5_history_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'immutable Phase 5 history record cannot be modified';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER assessment_snapshots_immutable
        BEFORE UPDATE OR DELETE ON assessment_snapshots
        FOR EACH ROW EXECUTE FUNCTION prevent_phase5_history_mutation();
        """
    )
    op.execute(
        """
        CREATE TRIGGER assessment_finding_snapshots_immutable
        BEFORE UPDATE OR DELETE ON assessment_finding_snapshots
        FOR EACH ROW EXECUTE FUNCTION prevent_phase5_history_mutation();
        """
    )
    op.execute(
        """
        CREATE TRIGGER assessment_comparisons_immutable
        BEFORE UPDATE OR DELETE ON assessment_comparisons
        FOR EACH ROW EXECUTE FUNCTION prevent_phase5_history_mutation();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS assessment_comparisons_immutable ON assessment_comparisons")
    op.execute(
        "DROP TRIGGER IF EXISTS assessment_finding_snapshots_immutable "
        "ON assessment_finding_snapshots"
    )
    op.execute("DROP TRIGGER IF EXISTS assessment_snapshots_immutable ON assessment_snapshots")
    op.execute("DROP FUNCTION IF EXISTS prevent_phase5_history_mutation()")
    op.drop_index(op.f("ix_report_artifacts_report_id"), table_name="report_artifacts")
    op.drop_table("report_artifacts")
    op.drop_index(op.f("ix_report_records_snapshot_id"), table_name="report_records")
    op.drop_index(op.f("ix_report_records_assessment_id"), table_name="report_records")
    op.drop_table("report_records")
    op.drop_table("assessment_comparisons")
    op.drop_index(
        op.f("ix_assessment_finding_snapshots_fingerprint"),
        table_name="assessment_finding_snapshots",
    )
    op.drop_index(
        op.f("ix_assessment_finding_snapshots_assessment_snapshot_id"),
        table_name="assessment_finding_snapshots",
    )
    op.drop_table("assessment_finding_snapshots")
    op.drop_index(op.f("ix_assessment_snapshots_captured_at"), table_name="assessment_snapshots")
    op.drop_index(op.f("ix_assessment_snapshots_assessment_id"), table_name="assessment_snapshots")
    op.drop_table("assessment_snapshots")
