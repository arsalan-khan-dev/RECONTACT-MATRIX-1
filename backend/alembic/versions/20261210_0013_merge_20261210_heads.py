"""Merge concurrent schema updates from 2026-12-10.

Revision ID: 0013_merge_heads
Revises: 0012_api_schema, 0012_target_vault, 0012_protocol_inventory
Create Date: 2026-12-10 14:45:00
"""

from collections.abc import Sequence

revision: str = "0013_merge_heads"
down_revision: str | Sequence[str] | None = (
    "0012_api_schema",
    "0012_target_vault",
    "0012_protocol_inventory",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass

  