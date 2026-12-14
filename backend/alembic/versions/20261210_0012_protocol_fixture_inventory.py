"""Persist local GraphQL and WebSocket fixture inventory.

Revision ID: 0012_protocol_inventory
Revises: 0011_auth_scope_governance
Create Date: 2026-12-10 14:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0012_protocol_inventory"
down_revision: str | Sequence[str] | None = "0011_auth_scope_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "protocol_inventory_imports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_name", sa.String(80), nullable=False),
        sa.Column(
            "document_format",
            postgresql.ENUM(
                "json",
                "yaml",
                name="inventory_document_format",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "origin",
            postgresql.ENUM(
                "synthetic_fixture",
                name="inventory_origin",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("document_sha256", sa.String(64), nullable=False),
        sa.Column("graphql_type_count", sa.Integer(), nullable=False),
        sa.Column("graphql_field_count", sa.Integer(), nullable=False),
        sa.Column("websocket_endpoint_count", sa.Integer(), nullable=False),
        sa.Column("graphql_types", postgresql.JSONB(), nullable=False),
        sa.Column("websocket_endpoints", postgresql.JSONB(), nullable=False),
        sa.Column("validation_findings", postgresql.JSONB(), nullable=False),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["discovered_assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "length(document_sha256) = 64",
            name=op.f("ck_protocol_inventory_imports_document_sha256_length"),
        ),
        sa.CheckConstraint(
            "graphql_type_count BETWEEN 1 AND 200",
            name=op.f("ck_protocol_inventory_imports_graphql_type_count_bounds"),
        ),
        sa.CheckConstraint(
            "graphql_field_count BETWEEN 0 AND 2000",
            name=op.f("ck_protocol_inventory_imports_graphql_field_count_bounds"),
        ),
        sa.CheckConstraint(
            "websocket_endpoint_count BETWEEN 0 AND 100",
            name=op.f("ck_protocol_inventory_imports_websocket_count_bounds"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(graphql_types) = 'array'",
            name=op.f("ck_protocol_inventory_imports_graphql_types_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(websocket_endpoints) = 'array'",
            name=op.f("ck_protocol_inventory_imports_websocket_endpoints_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(validation_findings) = 'array'",
            name=op.f("ck_protocol_inventory_imports_validation_findings_array"),
        ),
    )
    op.create_index(
        op.f("ix_protocol_inventory_imports_asset_id"),
        "protocol_inventory_imports",
        ["asset_id"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_protocol_inventory_imports_asset_id"),
        table_name="protocol_inventory_imports",
    )
    op.drop_table("protocol_inventory_imports")
