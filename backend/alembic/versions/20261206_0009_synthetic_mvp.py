"""Add synthetic inventory, fixture provenance, and run result summaries.

Revision ID: 0009_synthetic_mvp
Revises: 0008_run_dispatch_outbox
Create Date: 2026-12-06 03:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_synthetic_mvp"
down_revision: str | Sequence[str] | None = "0008_run_dispatch_outbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inventory_origin = postgresql.ENUM(
        "synthetic_fixture",
        name="inventory_origin",
        create_type=False,
    )
    document_format = postgresql.ENUM(
        "json",
        "yaml",
        name="inventory_document_format",
        create_type=False,
    )
    asset_kind = postgresql.ENUM(
        "web_application",
        "api",
        "service",
        "other",
        name="inventory_asset_kind",
        create_type=False,
    )
    operation_method = postgresql.ENUM(
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "options",
        "head",
        name="api_operation_method",
        create_type=False,
    )
    for enum in (inventory_origin, document_format, asset_kind, operation_method):
        enum.create(bind, checkfirst=True)

    op.create_table(
        "asset_import_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_name", sa.String(80), nullable=False),
        sa.Column("document_format", document_format, nullable=False),
        sa.Column("origin", inventory_origin, nullable=False),
        sa.Column("document_sha256", sa.String(64), nullable=False),
        sa.Column("total_records", sa.Integer(), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("linked_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("length(document_sha256) = 64", name=op.f("ck_asset_import_batches_document_sha256_length")),
        sa.CheckConstraint("total_records BETWEEN 1 AND 100", name=op.f("ck_asset_import_batches_record_count_bounds")),
        sa.CheckConstraint(
            "created_count >= 0 AND linked_count >= 0 "
            "AND created_count + linked_count = total_records",
            name=op.f("ck_asset_import_batches_record_result_counts"),
        ),
    )
    op.create_index(op.f("ix_asset_import_batches_target_id"), "asset_import_batches", ["target_id"])

    op.create_table(
        "discovered_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("import_batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_name", sa.String(80), nullable=False),
        sa.Column("source_record_id", sa.String(120), nullable=False),
        sa.Column("origin", inventory_origin, nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("asset_kind", asset_kind, nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["import_batch_id"], ["asset_import_batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("target_id", "source_name", "source_record_id", name=op.f("uq_discovered_assets_source_record")),
        sa.CheckConstraint("length(fingerprint) = 64", name=op.f("ck_discovered_assets_fingerprint_length")),
    )
    op.create_index(op.f("ix_discovered_assets_target_id"), "discovered_assets", ["target_id"])
    op.create_index(op.f("ix_discovered_assets_import_batch_id"), "discovered_assets", ["import_batch_id"])

    op.create_table(
        "openapi_import_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_name", sa.String(80), nullable=False),
        sa.Column("document_format", document_format, nullable=False),
        sa.Column("origin", inventory_origin, nullable=False),
        sa.Column("spec_version", sa.String(16), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("document_sha256", sa.String(64), nullable=False),
        sa.Column("total_operations", sa.Integer(), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("linked_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["discovered_assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("length(document_sha256) = 64", name=op.f("ck_openapi_import_batches_document_sha256_length")),
        sa.CheckConstraint("total_operations BETWEEN 1 AND 2000", name=op.f("ck_openapi_import_batches_operation_count_bounds")),
        sa.CheckConstraint(
            "created_count >= 0 AND linked_count >= 0 "
            "AND created_count + linked_count = total_operations",
            name=op.f("ck_openapi_import_batches_operation_result_counts"),
        ),
    )
    op.create_index(op.f("ix_openapi_import_batches_asset_id"), "openapi_import_batches", ["asset_id"])

    op.create_table(
        "api_operations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("import_batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("method", operation_method, nullable=False),
        sa.Column("path", sa.String(500), nullable=False),
        sa.Column("operation_id", sa.String(120), nullable=True),
        sa.Column("summary", sa.String(500), nullable=True),
        sa.Column("deprecated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("parameters", postgresql.JSONB(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["discovered_assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["import_batch_id"], ["openapi_import_batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("asset_id", "method", "path", name=op.f("uq_api_operations_asset_method_path")),
        sa.CheckConstraint("length(fingerprint) = 64", name=op.f("ck_api_operations_fingerprint_length")),
        sa.CheckConstraint("path LIKE '/%'", name=op.f("ck_api_operations_path_must_be_absolute")),
    )
    op.create_index(op.f("ix_api_operations_asset_id"), "api_operations", ["asset_id"])
    op.create_index(op.f("ix_api_operations_import_batch_id"), "api_operations", ["import_batch_id"])

    op.add_column("findings", sa.Column("source_profile_id", sa.String(100), nullable=True))
    op.add_column("findings", sa.Column("source_fixture_id", sa.String(100), nullable=True))
    op.add_column("findings", sa.Column("source_fixture_version", sa.String(40), nullable=True))
    op.create_check_constraint(
        op.f("ck_findings_fixture_provenance_complete"),
        "findings",
        "(source_profile_id IS NULL AND source_fixture_id IS NULL AND source_fixture_version IS NULL) "
        "OR (source_profile_id IS NOT NULL AND source_fixture_id IS NOT NULL AND source_fixture_version IS NOT NULL)",
    )
    op.create_unique_constraint(
        op.f("uq_findings_assessment_profile_fixture"),
        "findings",
        ["assessment_id", "source_profile_id", "source_fixture_id"],
    )

    op.add_column(
        "assessment_runs",
        sa.Column("result_summary_json", postgresql.JSONB(), nullable=True),
    )
    op.drop_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        "task_name IN ('worker.health', 'synthetic.run')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_run_dispatch_outbox_task_name_allowlisted"), "run_dispatch_outbox", type_="check")
    op.create_check_constraint(
        op.f("ck_run_dispatch_outbox_task_name_allowlisted"),
        "run_dispatch_outbox",
        "task_name = 'worker.health'",
    )
    op.drop_column("assessment_runs", "result_summary_json")
    op.drop_constraint(op.f("uq_findings_assessment_profile_fixture"), "findings", type_="unique")
    op.drop_constraint(op.f("ck_findings_fixture_provenance_complete"), "findings", type_="check")
    op.drop_column("findings", "source_fixture_version")
    op.drop_column("findings", "source_fixture_id")
    op.drop_column("findings", "source_profile_id")
    op.drop_index(op.f("ix_api_operations_import_batch_id"), table_name="api_operations")
    op.drop_index(op.f("ix_api_operations_asset_id"), table_name="api_operations")
    op.drop_table("api_operations")
    op.drop_index(op.f("ix_openapi_import_batches_asset_id"), table_name="openapi_import_batches")
    op.drop_table("openapi_import_batches")
    op.drop_index(op.f("ix_discovered_assets_import_batch_id"), table_name="discovered_assets")
    op.drop_index(op.f("ix_discovered_assets_target_id"), table_name="discovered_assets")
    op.drop_table("discovered_assets")
    op.drop_index(op.f("ix_asset_import_batches_target_id"), table_name="asset_import_batches")
    op.drop_table("asset_import_batches")
    postgresql.ENUM(name="api_operation_method").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="inventory_asset_kind").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="inventory_document_format").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="inventory_origin").drop(op.get_bind(), checkfirst=True)
