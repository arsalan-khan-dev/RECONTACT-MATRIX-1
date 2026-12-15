"""Allow authorized_live execution_mode on run_approvals.

Revision ID: 0019_run_approval_live
Revises: 0018_authorized_live_host
"""

from alembic import op

revision = "0019_run_approval_live"
down_revision = "0018_authorized_live_host"
branch_labels = None
depends_on = None

_CONSTRAINT = "ck_run_approvals_run_approval_execution_mode_allowed"
_PREVIOUS_MODES = (
    "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
    "'authorized_config')"
)
_UPDATED_MODES = (
    "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
    "'authorized_config', 'authorized_live')"
)


def upgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), "run_approvals", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "run_approvals",
        _UPDATED_MODES,
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), "run_approvals", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "run_approvals",
        _PREVIOUS_MODES,
    )
