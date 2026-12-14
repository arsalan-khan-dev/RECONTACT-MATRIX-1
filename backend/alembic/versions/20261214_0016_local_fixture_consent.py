"""Allow built-in local-fixture consent as authorization evidence metadata.

Revision ID: 0016_local_fixture_consent
Revises: 0015_obs_metadata
"""

from alembic import op

revision = "0016_local_fixture_consent"
down_revision = "0015_obs_metadata"
branch_labels = None
depends_on = None

_CONSTRAINT = "ck_assessment_authorizations_evidence_metadata_object"

_BASE_CHECK = (
    "evidence_metadata IS NULL OR ("
    "jsonb_typeof(evidence_metadata) = 'object' "
    "AND evidence_metadata ? 'type' "
    "AND evidence_metadata->>'type' IN "
    "('authorization_letter', 'domain_control', 'contract'{} ) "
    "AND (evidence_metadata - ARRAY['type', 'sha256']::text[]) = '{{}}'::jsonb "
    "AND (NOT (evidence_metadata ? 'sha256') OR ("
    "jsonb_typeof(evidence_metadata->'sha256') = 'string' "
    "AND evidence_metadata->>'sha256' ~ '^[A-Fa-f0-9]{{64}}$')))"
)


def upgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), "assessment_authorizations", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "assessment_authorizations",
        _BASE_CHECK.format(", 'local_fixture_consent'"),
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CONSTRAINT), "assessment_authorizations", type_="check")
    op.create_check_constraint(
        op.f(_CONSTRAINT),
        "assessment_authorizations",
        _BASE_CHECK.format(""),
    )
