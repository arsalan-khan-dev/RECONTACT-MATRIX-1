"""Store bounded OpenAPI schema and security metadata.

Revision ID: 0012_api_schema
Revises: 0011_auth_scope_governance
Create Date: 2026-12-10 14:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_api_schema"
down_revision: str | Sequence[str] | None = "0011_auth_scope_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "api_operations",
        sa.Column("request_schemas", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "api_operations",
        sa.Column("response_schemas", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "api_operations",
        sa.Column("security_declared", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "api_operations",
        sa.Column("auth_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "api_operations",
        sa.Column("security_requirements", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "api_operations",
        sa.Column("security_schemes", postgresql.JSONB(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "api_operations",
        sa.Column(
            "documented_auth_responses",
            postgresql.JSONB(),
            nullable=False,
            server_default="[]",
        ),
    )


def downgrade() -> None:
    op.drop_column("api_operations", "documented_auth_responses")
    op.drop_column("api_operations", "security_schemes")
    op.drop_column("api_operations", "security_requirements")
    op.drop_column("api_operations", "auth_required")
    op.drop_column("api_operations", "security_declared")
    op.drop_column("api_operations", "response_schemas")
    op.drop_column("api_operations", "request_schemas")
