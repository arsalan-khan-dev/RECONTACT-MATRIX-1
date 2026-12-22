"""Composite database constraints that bind tenant-owned rows to their workspace."""

from hashlib import sha1

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint

from app.db.base import Base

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


def _foreign_key_name(table: str, column: str, parent: str) -> str:
    full_name = f"fk_{table}_{column}_workspace_{parent}"
    if len(full_name) <= 63:
        return full_name
    digest = sha1(full_name.encode("ascii")).hexdigest()[:8]
    return f"{full_name[:54]}_{digest}"


def register_workspace_constraints() -> None:
    """Keep ORM metadata aligned with the workspace constraints in migration 0014."""
    for table_name in TENANT_TABLES:
        table = Base.metadata.tables[table_name]
        if "id" not in table.c:
            continue
        constraint_name = f"uq_{table_name}_id_workspace"
        if constraint_name not in {constraint.name for constraint in table.constraints}:
            table.append_constraint(
                UniqueConstraint(
                    table.c.id,
                    table.c.workspace_id,
                    name=constraint_name,
                )
            )

    for table_name, column_name, parent_name, parent_column in COMPOSITE_FOREIGN_KEYS:
        table = Base.metadata.tables[table_name]
        constraint_name = _foreign_key_name(table_name, column_name, parent_name)
        if constraint_name in {constraint.name for constraint in table.constraints}:
            continue
        ondelete = COMPOSITE_FK_ONDELETE.get(
            (table_name, column_name, parent_name),
            "RESTRICT",
        )
        table.append_constraint(
            ForeignKeyConstraint(
                [table.c[column_name], table.c.workspace_id],
                [
                    Base.metadata.tables[parent_name].c[parent_column],
                    Base.metadata.tables[parent_name].c.workspace_id,
                ],
                name=constraint_name,
                ondelete=ondelete,
            )
        )
