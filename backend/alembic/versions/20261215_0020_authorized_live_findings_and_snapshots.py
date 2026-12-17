"""Allow authorized_live execution_mode on findings, finding_evidence, and snapshots.

Revision ID: 0020_live_findings_snaps
Revises: 0019_run_approval_live
"""

from alembic import op

revision = "0020_live_findings_snaps"
down_revision = "0019_run_approval_live"
branch_labels = None
depends_on = None

_PREVIOUS_MODES = (
    "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
    "'authorized_config')"
)
_UPDATED_MODES = (
    "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
    "'authorized_config', 'authorized_live')"
)

_TARGETS = (
    ("findings", "ck_findings_finding_execution_mode_allowed"),
    ("finding_evidence", "ck_finding_evidence_evidence_execution_mode_allowed"),
    (
        "assessment_finding_snapshots",
        "ck_assessment_finding_snapshots_finding_snapshot_execution_mode_allowed",
    ),
)


def upgrade() -> None:
    for table, constraint in _TARGETS:
        op.drop_constraint(op.f(constraint), table, type_="check")
        op.create_check_constraint(op.f(constraint), table, _UPDATED_MODES)


def downgrade() -> None:
    for table, constraint in _TARGETS:
        op.drop_constraint(op.f(constraint), table, type_="check")
        op.create_check_constraint(op.f(constraint), table, _PREVIOUS_MODES)
