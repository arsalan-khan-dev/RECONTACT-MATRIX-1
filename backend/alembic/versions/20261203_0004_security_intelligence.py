"""Add provenance, scoring, advisory, and record-only review tables.

Revision ID: 0004_security_intelligence
Revises: 0003_assessments_findings
Create Date: 2026-12-03 20:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_security_intelligence"
down_revision: str | Sequence[str] | None = "0003_assessments_findings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    enums = (
        postgresql.ENUM(
            "synthetic_fixture", "authorized_import", name="finding_origin", create_type=False
        ),
        postgresql.ENUM(
            "pending",
            "approved",
            "rejected",
            "revoked",
            name="authorization_status",
            create_type=False,
        ),
        postgresql.ENUM(
            "synthetic_fixture",
            "authorized_import",
            name="finding_import_origin",
            create_type=False,
        ),
        postgresql.ENUM(
            "tentative", "firm", "confirmed", name="finding_confidence", create_type=False
        ),
        postgresql.ENUM("completed", name="intelligence_run_status", create_type=False),
        postgresql.ENUM(
            "manual_review",
            "consider_remediation",
            "collect_synthetic_evidence",
            name="review_recommendation_type",
            create_type=False,
        ),
        postgresql.ENUM(
            "pending", "approved", "rejected", name="review_item_status", create_type=False
        ),
    )
    for enum in enums:
        enum.create(bind, checkfirst=True)

    op.add_column(
        "findings",
        sa.Column(
            "origin",
            postgresql.ENUM(
                "synthetic_fixture",
                "authorized_import",
                name="finding_origin",
                create_type=False,
            ),
            nullable=False,
            server_default="synthetic_fixture",
        ),
    )
    op.create_index(op.f("ix_findings_origin"), "findings", ["origin"], unique=False)
    op.add_column(
        "finding_evidence",
        sa.Column(
            "origin", sa.String(length=32), nullable=False, server_default="synthetic_fixture"
        ),
    )
    op.create_check_constraint(
        op.f("ck_finding_evidence_origin_allowed"),
        "finding_evidence",
        "origin IN ('synthetic_fixture', 'authorized_import')",
    )

    op.create_table(
        "assessment_authorizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("authorization_reference", sa.String(255), nullable=False),
        sa.Column("authorized_party", sa.String(200), nullable=False),
        sa.Column("purpose", sa.String(500), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending",
                "approved",
                "rejected",
                "revoked",
                name="authorization_status",
                create_type=False,
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "valid_until > valid_from", name=op.f("ck_assessment_authorizations_valid_window")
        ),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessment_authorizations")),
    )
    op.create_index(
        op.f("ix_assessment_authorizations_assessment_id"),
        "assessment_authorizations",
        ["assessment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assessment_authorizations_status"),
        "assessment_authorizations",
        ["status"],
        unique=False,
    )

    op.create_table(
        "finding_import_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "origin",
            postgresql.ENUM(
                "synthetic_fixture",
                "authorized_import",
                name="finding_import_origin",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("source_name", sa.String(100), nullable=False),
        sa.Column("authorization_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("total_records", sa.Integer(), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("linked_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["authorization_id"], ["assessment_authorizations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_import_batches")),
    )
    op.create_index(
        op.f("ix_finding_import_batches_assessment_id"),
        "finding_import_batches",
        ["assessment_id"],
        unique=False,
    )

    op.create_table(
        "finding_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_name", sa.String(100), nullable=False),
        sa.Column("source_record_id", sa.String(120), nullable=False),
        sa.Column(
            "origin",
            postgresql.ENUM(
                "synthetic_fixture",
                "authorized_import",
                name="finding_import_origin",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("normalization_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "normalization_version >= 1",
            name=op.f("ck_finding_sources_normalization_version_positive"),
        ),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assessment_id"], ["assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["batch_id"], ["finding_import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_sources")),
        sa.UniqueConstraint(
            "assessment_id",
            "source_name",
            "source_record_id",
            name="uq_finding_sources_source_record",
        ),
    )
    for column in ("finding_id", "assessment_id", "batch_id", "fingerprint"):
        op.create_index(
            op.f(f"ix_finding_sources_{column}"), "finding_sources", [column], unique=False
        )

    op.create_table(
        "finding_score_assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vector", sa.String(100), nullable=False),
        sa.Column("cvss_version", sa.String(8), nullable=False, server_default="3.1"),
        sa.Column("cvss_score", sa.Float(), nullable=False),
        sa.Column("cvss_severity", sa.String(16), nullable=False),
        sa.Column(
            "confidence",
            postgresql.ENUM(
                "tentative", "firm", "confirmed", name="finding_confidence", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("confidence_basis", sa.String(1000), nullable=False),
        sa.Column("calculated_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("calculator_version", sa.String(30), nullable=False, server_default="cvss31-v1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "cvss_score >= 0 AND cvss_score <= 10",
            name=op.f("ck_finding_score_assessments_cvss_score_bounds"),
        ),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["calculated_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_score_assessments")),
    )
    op.create_index(
        op.f("ix_finding_score_assessments_finding_id"),
        "finding_score_assessments",
        ["finding_id"],
        unique=False,
    )

    op.create_table(
        "finding_intelligence_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM("completed", name="intelligence_run_status", create_type=False),
            nullable=False,
        ),
        sa.Column("input_fingerprint", sa.String(64), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_advisory", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_intelligence_runs")),
    )
    op.create_index(
        op.f("ix_finding_intelligence_runs_finding_id"),
        "finding_intelligence_runs",
        ["finding_id"],
        unique=False,
    )

    op.create_table(
        "finding_review_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("intelligence_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "recommendation_type",
            postgresql.ENUM(
                "manual_review",
                "consider_remediation",
                "collect_synthetic_evidence",
                name="review_recommendation_type",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("summary", sa.String(1000), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending", "approved", "rejected", name="review_item_status", create_type=False
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decision_rationale", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["intelligence_run_id"], ["finding_intelligence_runs.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_review_items")),
    )
    op.create_index(
        op.f("ix_finding_review_items_finding_id"),
        "finding_review_items",
        ["finding_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_finding_review_items_status"), "finding_review_items", ["status"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_finding_review_items_status"), table_name="finding_review_items")
    op.drop_index(op.f("ix_finding_review_items_finding_id"), table_name="finding_review_items")
    op.drop_table("finding_review_items")
    op.drop_index(
        op.f("ix_finding_intelligence_runs_finding_id"), table_name="finding_intelligence_runs"
    )
    op.drop_table("finding_intelligence_runs")
    op.drop_index(
        op.f("ix_finding_score_assessments_finding_id"), table_name="finding_score_assessments"
    )
    op.drop_table("finding_score_assessments")
    for column in ("fingerprint", "batch_id", "assessment_id", "finding_id"):
        op.drop_index(op.f(f"ix_finding_sources_{column}"), table_name="finding_sources")
    op.drop_table("finding_sources")
    op.drop_index(
        op.f("ix_finding_import_batches_assessment_id"), table_name="finding_import_batches"
    )
    op.drop_table("finding_import_batches")
    op.drop_index(
        op.f("ix_assessment_authorizations_status"), table_name="assessment_authorizations"
    )
    op.drop_index(
        op.f("ix_assessment_authorizations_assessment_id"), table_name="assessment_authorizations"
    )
    op.drop_table("assessment_authorizations")
    op.drop_index(op.f("ix_findings_origin"), table_name="findings")
    op.drop_constraint(
        op.f("ck_finding_evidence_origin_allowed"), "finding_evidence", type_="check"
    )
    op.drop_column("finding_evidence", "origin")
    op.drop_column("findings", "origin")
    for enum_name in (
        "review_item_status",
        "review_recommendation_type",
        "intelligence_run_status",
        "finding_confidence",
        "finding_import_origin",
        "authorization_status",
        "finding_origin",
    ):
        postgresql.ENUM(name=enum_name).drop(op.get_bind(), checkfirst=True)
