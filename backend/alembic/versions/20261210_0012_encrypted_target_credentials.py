"""Create encrypted target credential vault.

Revision ID: 0012_target_vault
Revises: 0011_auth_scope_governance
Create Date: 2026-12-10 14:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_target_vault"
down_revision: str | Sequence[str] | None = "0011_auth_scope_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "target_credentials",
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("auth_type", sa.String(length=16), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("nonce", sa.LargeBinary(), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "auth_type IN ('basic', 'bearer', 'api_key')",
            name=op.f("ck_target_credentials_auth_type_allowed"),
        ),
        sa.CheckConstraint(
            "length(nonce) = 12",
            name=op.f("ck_target_credentials_nonce_length"),
        ),
        sa.CheckConstraint(
            "key_version = 1",
            name=op.f("ck_target_credentials_key_version_supported"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_target_credentials_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_target_credentials_target_id_targets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_target_credentials_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("target_id", name=op.f("pk_target_credentials")),
    )


def downgrade() -> None:
    op.drop_table("target_credentials")
