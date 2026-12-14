"""Add workspace and membership isolation foundations.

Revision ID: 0014_workspace_isolation
Revises: 0013_merge_heads
Create Date: 2026-12-11

Legacy data remains workspace_id=NULL. This migration intentionally does not assign
legacy records to arbitrary users or workspaces. Null-owned records are inaccessible
to normal workspace requests until an administrator performs an explicit, audited
ownership assignment outside this migration.
"""

from collections.abc import Sequence
from hashlib import sha1

import sqlalchemy as sa
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0014_workspace_isolation"
down_revision: str | Sequence[str] | None = "0013_merge_heads"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


TENANT_TABLES = (
    "targets",
    "scope_policies",
    "assessments",
    "assessment_runs",
    "assessment_authorizations",
    "findings",
    "finding_evidence",
    "finding_import_batches",
    "finding_sources",
    "finding_score_assessments",
    "finding_intelligence_runs",
    "finding_review_items",
    "asset_import_batches",
    "discovered_assets",
    "openapi_import_batches",
    "api_operations",
    "protocol_inventory_imports",
    "assessment_snapshots",
    "assessment_finding_snapshots",
    "assessment_comparisons",
    "report_records",
    "report_artifacts",
    "audit_logs",
    "target_credentials",
    "run_approvals",
    "run_events",
    "run_dispatch_outbox",
    "run_dispatch_attempts",
)

COMPOSITE_FOREIGN_KEYS = (
    ("scope_policies", "target_id", "targets", "id"),
    ("assessments", "target_id", "targets", "id"),
    ("assessments", "scope_policy_id", "scope_policies", "id"),
    ("assessment_authorizations", "assessment_id", "assessments", "id"),
    ("assessment_runs", "assessment_id", "assessments", "id"),
    ("assessment_runs", "scope_policy_id", "scope_policies", "id"),
    ("assessment_runs", "authorization_id", "assessment_authorizations", "id"),
    ("run_approvals", "run_id", "assessment_runs", "id"),
    ("run_approvals", "scope_policy_id", "scope_policies", "id"),
    ("run_approvals", "authorization_id", "assessment_authorizations", "id"),
    ("run_events", "run_id", "assessment_runs", "id"),
    ("run_dispatch_outbox", "run_id", "assessment_runs", "id"),
    ("run_dispatch_attempts", "outbox_id", "run_dispatch_outbox", "id"),
    ("run_dispatch_attempts", "retry_of_attempt_id", "run_dispatch_attempts", "id"),
    ("findings", "assessment_id", "assessments", "id"),
    ("findings", "target_id", "targets", "id"),
    ("finding_evidence", "finding_id", "findings", "id"),
    ("finding_import_batches", "assessment_id", "assessments", "id"),
    ("finding_import_batches", "authorization_id", "assessment_authorizations", "id"),
    ("finding_sources", "finding_id", "findings", "id"),
    ("finding_sources", "assessment_id", "assessments", "id"),
    ("finding_sources", "batch_id", "finding_import_batches", "id"),
    ("finding_score_assessments", "finding_id", "findings", "id"),
    ("finding_intelligence_runs", "finding_id", "findings", "id"),
    ("finding_review_items", "finding_id", "findings", "id"),
    ("finding_review_items", "intelligence_run_id", "finding_intelligence_runs", "id"),
    ("asset_import_batches", "target_id", "targets", "id"),
    ("discovered_assets", "target_id", "targets", "id"),
    ("discovered_assets", "import_batch_id", "asset_import_batches", "id"),
    ("openapi_import_batches", "asset_id", "discovered_assets", "id"),
    ("api_operations", "asset_id", "discovered_assets", "id"),
    ("api_operations", "import_batch_id", "openapi_import_batches", "id"),
    ("protocol_inventory_imports", "asset_id", "discovered_assets", "id"),
    ("assessment_snapshots", "assessment_id", "assessments", "id"),
    ("assessment_snapshots", "target_id", "targets", "id"),
    ("assessment_snapshots", "scope_policy_id", "scope_policies", "id"),
    ("assessment_finding_snapshots", "assessment_snapshot_id", "assessment_snapshots", "id"),
    ("assessment_finding_snapshots", "finding_id", "findings", "id"),
    ("assessment_comparisons", "baseline_assessment_id", "assessments", "id"),
    ("assessment_comparisons", "current_assessment_id", "assessments", "id"),
    ("assessment_comparisons", "baseline_snapshot_id", "assessment_snapshots", "id"),
    ("assessment_comparisons", "current_snapshot_id", "assessment_snapshots", "id"),
    ("report_records", "assessment_id", "assessments", "id"),
    ("report_records", "snapshot_id", "assessment_snapshots", "id"),
    ("report_artifacts", "report_id", "report_records", "id"),
    ("target_credentials", "target_id", "targets", "id"),
)
COMPOSITE_FK_ONDELETE = {
    ("assessment_authorizations", "assessment_id", "assessments"): "CASCADE",
    ("run_events", "run_id", "assessment_runs"): "CASCADE",
    ("findings", "assessment_id", "assessments"): "CASCADE",
    ("finding_evidence", "finding_id", "findings"): "CASCADE",
    ("finding_import_batches", "assessment_id", "assessments"): "CASCADE",
    ("finding_sources", "finding_id", "findings"): "CASCADE",
    ("finding_sources", "assessment_id", "assessments"): "CASCADE",
    ("finding_sources", "batch_id", "finding_import_batches"): "CASCADE",
    ("finding_score_assessments", "finding_id", "findings"): "CASCADE",
    ("finding_intelligence_runs", "finding_id", "findings"): "CASCADE",
    ("finding_review_items", "finding_id", "findings"): "CASCADE",
    ("finding_review_items", "intelligence_run_id", "finding_intelligence_runs"): "NO ACTION",
    ("assessment_snapshots", "assessment_id", "assessments"): "CASCADE",
    ("assessment_finding_snapshots", "assessment_snapshot_id", "assessment_snapshots"): "CASCADE",
    ("assessment_finding_snapshots", "finding_id", "findings"): "NO ACTION",
    ("report_artifacts", "report_id", "report_records"): "CASCADE",
    ("target_credentials", "target_id", "targets"): "CASCADE",
}


def _composite_fk_name(table: str, column: str, parent: str) -> str:
    full_name = f"fk_{table}_{column}_workspace_{parent}"
    if len(full_name) <= 63:
        return full_name
    digest = sha1(full_name.encode("ascii")).hexdigest()[:8]
    return f"{full_name[:54]}_{digest}"


def upgrade() -> None:
    bind = op.get_bind()
    offline = op.get_context().as_sql
    inspector = None if offline else inspect(bind)

    users_columns = (
        set()
        if offline
        else {column["name"] for column in inspector.get_columns("users")}
    )
    if offline or "auth_version" not in users_columns:
        op.add_column(
            "users",
            sa.Column("auth_version", sa.Integer(), nullable=False, server_default="1"),
        )
    workspace_status = postgresql.ENUM(
        "active",
        "archived",
        name="workspace_status",
        create_type=False,
    )
    membership_status = postgresql.ENUM(
        "active",
        "removed",
        name="workspace_membership_status",
        create_type=False,
    )
    membership_role = postgresql.ENUM(
        "admin",
        "analyst",
        "viewer",
        name="workspace_membership_role",
        create_type=False,
    )
    if not offline:
        op.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'workspace_status') THEN
                    CREATE TYPE workspace_status AS ENUM ('active', 'archived');
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'workspace_membership_status') THEN
                    CREATE TYPE workspace_membership_status AS ENUM ('active', 'removed');
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'workspace_membership_role') THEN
                    CREATE TYPE workspace_membership_role AS ENUM ('admin', 'analyst', 'viewer');
                END IF;
            END $$;
            """
        )

    if offline or not inspector.has_table("workspaces"):
        op.create_table(
            "workspaces",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column(
            "status",
            workspace_status,
            nullable=False,
            server_default="active",
        ),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("slug", name="uq_workspaces_slug"),
    )
    if offline or not any(
        index["name"] == "ix_workspaces_status"
        for index in inspector.get_indexes("workspaces")
    ):
        op.create_index("ix_workspaces_status", "workspaces", ["status"], unique=False)

    if offline or not inspector.has_table("workspace_memberships"):
        op.create_table(
            "workspace_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", membership_role, nullable=False, server_default="analyst"),
        sa.Column(
            "status",
            membership_status,
            nullable=False,
            server_default="active",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "removed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "workspace_id",
            "user_id",
            name="uq_workspace_memberships_workspace_user",
        ),
    )
    membership_indexes = (
        set()
        if offline
        else {index["name"] for index in inspector.get_indexes("workspace_memberships")}
    )
    if "ix_workspace_memberships_workspace_id" not in membership_indexes:
        op.create_index(
            "ix_workspace_memberships_workspace_id",
            "workspace_memberships",
            ["workspace_id"],
            unique=False,
        )
    if "ix_workspace_memberships_user_status" not in membership_indexes:
        op.create_index(
            "ix_workspace_memberships_user_status",
            "workspace_memberships",
            ["user_id", "status"],
            unique=False,
        )

    for table in TENANT_TABLES:
        if not offline and not inspector.has_table(table):
            continue
        table_columns = (
            set()
            if offline
            else {column["name"] for column in inspector.get_columns(table)}
        )
        if offline or "workspace_id" not in table_columns:
            op.add_column(
                table,
                sa.Column(
                    "workspace_id",
                    postgresql.UUID(as_uuid=True),
                    nullable=True,
                ),
            )
        foreign_keys = (
            set()
            if offline
            else {
                foreign_key["name"]
                for foreign_key in inspector.get_foreign_keys(table)
                if foreign_key["name"]
            }
        )
        if offline or f"fk_{table}_workspace_id_workspaces" not in foreign_keys:
            op.create_foreign_key(
                f"fk_{table}_workspace_id_workspaces",
                table,
                "workspaces",
                ["workspace_id"],
                ["id"],
                ondelete="RESTRICT",
            )
        table_indexes = (
            set()
            if offline
            else {index["name"] for index in inspector.get_indexes(table)}
        )
        if offline or f"ix_{table}_workspace_id" not in table_indexes:
            op.create_index(
                f"ix_{table}_workspace_id",
                table,
                ["workspace_id"],
                unique=False,
            )

    composite_unique_tables = tuple(
        (table, f"uq_{table}_id_workspace") for table in TENANT_TABLES
    )
    for table, constraint_name in composite_unique_tables:
        if offline or inspector.has_table(table):
            table_columns = (
                set()
                if offline
                else {column["name"] for column in inspector.get_columns(table)}
            )
            if not offline and "id" not in table_columns:
                continue
            unique_constraints = (
                set()
                if offline
                else {
                    constraint["name"]
                    for constraint in inspector.get_unique_constraints(table)
                    if constraint["name"]
                }
            )
            if offline or constraint_name not in unique_constraints:
                op.create_unique_constraint(
                    constraint_name,
                    table,
                    ["id", "workspace_id"],
                )

    tenant_idempotency_constraints = (
        (
            "assessment_runs",
            "uq_assessment_runs_idempotency_key",
            "uq_assessment_runs_workspace_idempotency_key",
        ),
        (
            "run_dispatch_attempts",
            "uq_run_dispatch_attempts_idempotency_key",
            "uq_run_dispatch_attempts_workspace_idempotency_key",
        ),
    )
    for table, legacy_name, tenant_name in tenant_idempotency_constraints:
        if offline or inspector.has_table(table):
            unique_constraints = (
                set()
                if offline
                else {
                    constraint["name"]
                    for constraint in inspector.get_unique_constraints(table)
                    if constraint["name"]
                }
            )
            if legacy_name in unique_constraints:
                op.drop_constraint(legacy_name, table, type_="unique")
            if offline or tenant_name not in unique_constraints:
                op.create_unique_constraint(
                    tenant_name, table, ["workspace_id", "idempotency_key"]
                )

    if offline or inspector.has_table("targets"):
        target_indexes = (
            set()
            if offline
            else {index["name"] for index in inspector.get_indexes("targets")}
        )
        if "uq_targets_name_lower" in target_indexes:
            op.drop_index("uq_targets_name_lower", table_name="targets")
        if offline or "uq_targets_workspace_name_lower" not in target_indexes:
            op.create_index(
                "uq_targets_workspace_name_lower",
                "targets",
                ["workspace_id", sa.text("lower(name)")],
                unique=True,
            )

    composite_foreign_keys = COMPOSITE_FOREIGN_KEYS
    for table, column, parent, parent_column in composite_foreign_keys:
        if offline or (inspector.has_table(table) and inspector.has_table(parent)):
            constraint_name = _composite_fk_name(table, column, parent)
            foreign_keys = (
                set()
                if offline
                else {
                    foreign_key["name"]
                    for foreign_key in inspector.get_foreign_keys(table)
                    if foreign_key["name"]
                }
            )
            if offline or constraint_name not in foreign_keys:
                op.create_foreign_key(
                    constraint_name,
                    table,
                    parent,
                    [column, "workspace_id"],
                    [parent_column, "workspace_id"],
                    ondelete=COMPOSITE_FK_ONDELETE.get(
                        (table, column, parent), "RESTRICT"
                    ),
                )


def downgrade() -> None:
    bind = op.get_bind()
    offline = op.get_context().as_sql
    inspector = None if offline else inspect(bind)
    for table, column, parent, _parent_column in reversed(COMPOSITE_FOREIGN_KEYS):
        if offline or inspector.has_table(table):
            foreign_keys = (
                set()
                if offline
                else {
                    foreign_key["name"]
                    for foreign_key in inspector.get_foreign_keys(table)
                    if foreign_key["name"]
                }
            )
            constraint_name = _composite_fk_name(table, column, parent)
            if offline or constraint_name in foreign_keys:
                op.drop_constraint(
                    constraint_name,
                    table_name=table,
                    type_="foreignkey",
                )
    composite_unique_tables = tuple(
        (table, f"uq_{table}_id_workspace") for table in TENANT_TABLES
    )
    for table, constraint_name in reversed(composite_unique_tables):
        if inspector.has_table(table):
            unique_constraints = {
                constraint["name"]
                for constraint in inspector.get_unique_constraints(table)
                if constraint["name"]
            }
            if constraint_name in unique_constraints:
                op.drop_constraint(constraint_name, table_name=table, type_="unique")
    op.drop_column("users", "auth_version")
    for table in reversed(TENANT_TABLES):
        op.drop_index(f"ix_{table}_workspace_id", table_name=table)
        op.drop_constraint(
            f"fk_{table}_workspace_id_workspaces",
            table_name=table,
            type_="foreignkey",
        )
        op.drop_column(table, "workspace_id")
    op.drop_index(
        "ix_workspace_memberships_user_status",
        table_name="workspace_memberships",
    )
    op.drop_index(
        "ix_workspace_memberships_workspace_id",
        table_name="workspace_memberships",
    )
    op.drop_table("workspace_memberships")
    op.drop_index("ix_workspaces_status", table_name="workspaces")
    op.drop_table("workspaces")
    op.execute("DROP TYPE IF EXISTS workspace_membership_role")
    op.execute("DROP TYPE IF EXISTS workspace_membership_status")
    op.execute("DROP TYPE IF EXISTS workspace_status")
