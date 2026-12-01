"""Create targets, scope_policies, and audit_logs tables for Phase 2 governance.

Revision ID: 0002_target_scope_audit
Revises: 0001_create_users
Create Date: 2026-12-01 18:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_target_scope_audit"
down_revision: str | Sequence[str] | None = "0001_create_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create Phase 2 governance enums, tables, constraints, and indexes."""
    bind = op.get_bind()

    target_type_enum = postgresql.ENUM(
        "web", "api", "hybrid", name="target_type", create_type=False
    )
    target_status_enum = postgresql.ENUM(
        "draft", "active", "inactive", "archived", name="target_status", create_type=False
    )
    scan_intensity_enum = postgresql.ENUM(
        "conservative", "standard", name="scan_intensity", create_type=False
    )
    scope_auth_status_enum = postgresql.ENUM(
        "pending_review",
        "approved",
        "revoked",
        "expired",
        name="scope_authorization_status",
        create_type=False,
    )
    scope_policy_status_enum = postgresql.ENUM(
        "draft", "active", "disabled", name="scope_policy_status", create_type=False
    )
    audit_outcome_enum = postgresql.ENUM(
        "success", "denied", "failure", name="audit_outcome", create_type=False
    )

    for enum_obj in (
        target_type_enum,
        target_status_enum,
        scan_intensity_enum,
        scope_auth_status_enum,
        scope_policy_status_enum,
        audit_outcome_enum,
    ):
        enum_obj.create(bind, checkfirst=True)

    op.create_table(
        "targets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("target_type", target_type_enum, nullable=False),
        sa.Column("base_url", sa.String(length=512), nullable=False),
        sa.Column("lab_reference", sa.String(length=120), nullable=False),
        sa.Column("authorization_reference", sa.String(length=255), nullable=False),
        sa.Column(
            "authorization_confirmed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "status",
            target_status_enum,
            nullable=False,
            server_default=sa.text("'draft'"),
        ),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_targets_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_targets_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_targets")),
    )
    op.create_index(op.f("ix_targets_status"), "targets", ["status"], unique=False)
    op.create_index(op.f("ix_targets_created_by"), "targets", ["created_by"], unique=False)
    op.create_index(
        "uq_targets_name_lower",
        "targets",
        [sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "scope_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "allowed_lab_identifiers",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "allowed_path_prefixes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[\"/\"]'::jsonb"),
        ),
        sa.Column(
            "excluded_paths",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "max_requests_per_sec",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("2"),
        ),
        sa.Column(
            "scan_intensity",
            scan_intensity_enum,
            nullable=False,
            server_default=sa.text("'conservative'"),
        ),
        sa.Column(
            "authorization_status",
            scope_auth_status_enum,
            nullable=False,
            server_default=sa.text("'pending_review'"),
        ),
        sa.Column(
            "policy_status",
            scope_policy_status_enum,
            nullable=False,
            server_default=sa.text("'draft'"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("revoked_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_scope_policies_version_positive")),
        sa.CheckConstraint(
            "max_requests_per_sec >= 1 AND max_requests_per_sec <= 20",
            name=op.f("ck_scope_policies_max_rps_bounds"),
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_scope_policies_target_id_targets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_scope_policies_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_scope_policies_reviewed_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by"],
            ["users.id"],
            name=op.f("fk_scope_policies_revoked_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scope_policies")),
        sa.UniqueConstraint("target_id", "version", name="uq_scope_policies_target_version"),
    )
    op.create_index(
        op.f("ix_scope_policies_target_id"), "scope_policies", ["target_id"], unique=False
    )
    op.create_index(
        op.f("ix_scope_policies_authorization_status"),
        "scope_policies",
        ["authorization_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_scope_policies_policy_status"), "scope_policies", ["policy_status"], unique=False
    )
    op.create_index(
        op.f("ix_scope_policies_expires_at"), "scope_policies", ["expires_at"], unique=False
    )
    op.create_index(
        "uq_scope_policies_one_active_per_target",
        "scope_policies",
        ["target_id"],
        unique=True,
        postgresql_where=sa.text("policy_status = 'active'"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=True),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=50), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("outcome", audit_outcome_enum, nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(op.f("ix_audit_logs_actor_id"), "audit_logs", ["actor_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_event_type"), "audit_logs", ["event_type"], unique=False)
    op.create_index(
        op.f("ix_audit_logs_resource_type"), "audit_logs", ["resource_type"], unique=False
    )
    op.create_index(op.f("ix_audit_logs_resource_id"), "audit_logs", ["resource_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_outcome"), "audit_logs", ["outcome"], unique=False)
    op.create_index(
        op.f("ix_audit_logs_correlation_id"), "audit_logs", ["correlation_id"], unique=False
    )
    op.create_index(op.f("ix_audit_logs_created_at"), "audit_logs", ["created_at"], unique=False)


def downgrade() -> None:
    """Drop Phase 2 governance tables and enums while preserving Phase 1 users."""
    bind = op.get_bind()

    for idx_name in (
        op.f("ix_audit_logs_created_at"),
        op.f("ix_audit_logs_correlation_id"),
        op.f("ix_audit_logs_outcome"),
        op.f("ix_audit_logs_resource_id"),
        op.f("ix_audit_logs_resource_type"),
        op.f("ix_audit_logs_event_type"),
        op.f("ix_audit_logs_actor_id"),
    ):
        op.drop_index(idx_name, table_name="audit_logs")
    op.drop_table("audit_logs")

    for idx_name in (
        "uq_scope_policies_one_active_per_target",
        op.f("ix_scope_policies_expires_at"),
        op.f("ix_scope_policies_policy_status"),
        op.f("ix_scope_policies_authorization_status"),
        op.f("ix_scope_policies_target_id"),
    ):
        op.drop_index(idx_name, table_name="scope_policies")
    op.drop_table("scope_policies")

    for idx_name in (
        "uq_targets_name_lower",
        op.f("ix_targets_created_by"),
        op.f("ix_targets_status"),
    ):
        op.drop_index(idx_name, table_name="targets")
    op.drop_table("targets")

    for enum_name in (
        "audit_outcome",
        "scope_policy_status",
        "scope_authorization_status",
        "scan_intensity",
        "target_status",
        "target_type",
    ):
        postgresql.ENUM(name=enum_name).drop(bind, checkfirst=True)
