"""Add structured assessment observation metadata to findings and evidence.

Revision ID: 0015_assessment_observation_metadata
Revises: 0014_workspace_isolation
"""

import sqlalchemy as sa
from alembic import op

revision = "0015_obs_metadata"
down_revision = "0014_workspace_isolation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("findings", sa.Column("check_id", sa.String(length=120), nullable=True))
    op.add_column("findings", sa.Column("check_version", sa.String(length=32), nullable=True))
    op.add_column("findings", sa.Column("affected_url", sa.String(length=2048), nullable=True))
    op.add_column(
        "findings",
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "finding_evidence",
        sa.Column("check_id", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "finding_evidence",
        sa.Column("check_version", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "finding_evidence",
        sa.Column("affected_url", sa.String(length=2048), nullable=True),
    )
    op.add_column(
 "finding_evidence",
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_findings_check_id", "findings", ["check_id"])
    op.create_index("ix_finding_evidence_check_id", "finding_evidence", ["check_id"])
    op.add_column(
        "assessment_finding_snapshots",
        sa.Column("check_id", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "assessment_finding_snapshots",
        sa.Column("check_version", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "assessment_finding_snapshots",
        sa.Column("affected_url", sa.String(length=2048), nullable=True),
    )
    op.add_column(
        "assessment_finding_snapshots",
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("assessment_finding_snapshots", "observed_at")
    op.drop_column("assessment_finding_snapshots", "affected_url")
    op.drop_column("assessment_finding_snapshots", "check_version")
    op.drop_column("assessment_finding_snapshots", "check_id")
    op.drop_index("ix_finding_evidence_check_id", table_name="finding_evidence")
    op.drop_index("ix_findings_check_id", table_name="findings")
    op.drop_column("finding_evidence", "observed_at")
    op.drop_column("finding_evidence", "affected_url")
    op.drop_column("finding_evidence", "check_version")
    op.drop_column("finding_evidence", "check_id")
    op.drop_column("findings", "observed_at")
    op.drop_column("findings", "affected_url")
    op.drop_column("findings", "check_version")
    op.drop_column("findings", "check_id")
