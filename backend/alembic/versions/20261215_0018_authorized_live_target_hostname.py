"""Allow target_hostname on authorized_live assessment runs.

Revision ID: 0018_authorized_live_host
Revises: 0017_universal_live
"""

from alembic import op

revision = "0018_authorized_live_host"
down_revision = "0017_universal_live"
branch_labels = None
depends_on = None

_CONSTRAINT = "ck_assessment_runs_assessment_run_target_hostname_mode"
_PREVIOUS_RULE = (
    "(execution_mode = 'authorized_config' AND target_hostname IS NOT NULL "
    "AND length(target_hostname) BETWEEN 1 AND 253) OR "
    "(execution_mode != 'authorized_config' AND target_hostname IS NULL)"
)
_UPDATED_RULE = (
    "(execution_mode IN ('authorized_config', 'authorized_live') "
    "AND target_hostname IS NOT NULL "
    "AND length(target_hostname) BETWEEN 1 AND 253) OR "
    "(execution_mode NOT IN ('authorized_config', 'authorized_live') "
    "AND target_hostname IS NULL)"
)


def upgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), "assessment_runs", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "assessment_runs",
        _UPDATED_RULE,
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), "assessment_runs", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "assessment_runs",
        _PREVIOUS_RULE,
    )
