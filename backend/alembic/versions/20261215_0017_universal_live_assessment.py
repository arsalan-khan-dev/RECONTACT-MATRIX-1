"""Add authorized_live execution mode and selected_modules on assessment_runs.

Revision ID: 0017_universal_live
Revises: 0016_local_fixture_consent
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0017_universal_live"
down_revision = "0016_local_fixture_consent"
branch_labels = None
depends_on = None

_CONSTRAINT = "ck_assessment_runs_assessment_run_execution_mode_allowed"
_PREVIOUS_MODES = (
    "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
    "'authorized_config')"
)
_UPDATED_MODES = (
    "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
    "'authorized_config', 'authorized_live')"
)


def upgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), "assessment_runs", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "assessment_runs",
        _UPDATED_MODES,
    )
    op.add_column(
        "assessment_runs",
        sa.Column(
            "selected_modules",
            sa.JSON().with_variant(
                postgresql.JSONB(astext_type=sa.Text()),
                "postgresql",
            ),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("assessment_runs", "selected_modules")
    op.drop_constraint(op.f(_CONSTRAINT), "assessment_runs", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "assessment_runs",
        _PREVIOUS_MODES,
    )
