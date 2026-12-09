# Database Architecture & Schema Decisions

## Engine & Driver Choice

- **Database:** PostgreSQL 16
- **ORM & Migrations:** SQLAlchemy 2.0 + Alembic
- **Driver:** `psycopg` v3 (`psycopg[binary]`), chosen because it provides native PostgreSQL support across FastAPI, Alembic, pytest, and future Celery workers without dual-driver divergence.

## Global Schema Conventions (`backend/app/db/base.py`)

- **Primary Keys:** UUIDv4 (`PG_UUID(as_uuid=True)`) via `UUIDPrimaryKeyMixin` to prevent sequential ID enumeration across API endpoints.
- **Timestamps:** Timezone-aware UTC `TIMESTAMPTZ` (`created_at`, `updated_at`) via `TimestampMixin`.
- **Constraint Naming:** Deterministic Alembic naming convention (`pk_`, `ix_`, `uq_`, `fk_`, `ck_`) on `Base.metadata`.

## Phase 1 Implemented Schema (`0001_create_users`)

Only the essential foundational `users` table and `user_role` PostgreSQL enum are implemented in Phase 1:

| Column | Type | Constraints | Purpose |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Operator unique identifier |
| `email` | `VARCHAR(255)` | `UNIQUE`, `INDEX`, `NOT NULL` | Normalized lowercase login identifier |
| `full_name` | `VARCHAR(120)` | `NOT NULL` | Display name for UI & audit attribution |
| `hashed_password` | `VARCHAR(255)` | `NOT NULL` | Argon2id password digest (never serialized in API responses) |
| `role` | `ENUM('admin','analyst','viewer')` | `NOT NULL` | Role-based access control |
| `is_active` | `BOOLEAN` | `NOT NULL`, default `true` | Soft account disable flag |
| `last_login_at` | `TIMESTAMPTZ` | `NULLABLE` | Last successful login timestamp |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC update timestamp |

## Schema Decisions & Phase 2 Implemented Tables (`0002_target_scope_audit`)

Migration `0002_target_scope_audit` (`down_revision = "0001_create_users"`) adds three governance tables while preserving `users` and `user_role`:
- **`targets`:** Isolated lab target registry (`target_type`, `base_url`, `lab_reference`, `authorization_reference`, `authorization_confirmed`, `status`, `created_by`, `updated_by`) with case-insensitive unique name index (`uq_targets_name_lower`).
- **`scope_policies`:** Versioned, deny-by-default authorization policies (`version`, `allowed_lab_identifiers`, `allowed_path_prefixes`, `excluded_paths`, `max_requests_per_sec` `1..20`, `scan_intensity`, `authorization_status`, `policy_status`, `expires_at`, review/revocation metadata) with `uq_scope_policies_target_version` and partial unique index `uq_scope_policies_one_active_per_target` (`WHERE policy_status = 'active'`).
- **`audit_logs`:** Append-only structured event log (`actor_id`, `actor_email`, `event_type`, `resource_type`, `resource_id`, `action`, `outcome`, `correlation_id`, JSONB `metadata`, UTC `created_at` without `updated_at`).

## Phase 3 Implemented Tables (`0003_assessments_findings`)

Migration `0003_assessments_findings` (`down_revision = "0002_target_scope_audit"`) adds three inert governance/synthetic-data tables while preserving Phase 1 and Phase 2 tables:
- **`assessments`:** Assessment record-management lifecycle (`assessment_type`, `status`: `draft`/`pending_approval`/`approved`/`in_progress`/`completed`/`cancelled`), pinned target and scope-policy references, approval and lifecycle timestamps, and creator/updater attribution. Target and scope-policy deletion is restricted.
- **`findings`:** Synthetic findings linked to both assessment and target. Includes `category`, `severity` (`critical`/`high`/`medium`/`low`/`info`), `status`, `risk_priority` (`p1`–`p4`), optional `risk_score` constrained to `0.0..10.0`, affected component, sanitized description/remediation guidance, rationale, reviewer, and creator/updater metadata. Findings cascade with assessment deletion; target deletion is restricted.
- **`finding_evidence`:** Inert metadata only (`evidence_reference`, `evidence_type`, sanitized `description`, allowlisted synthetic `provenance`, optional canonical SHA-256 `integrity_hash`, and creator metadata). Supported types are synthetic observation, configuration note, header snapshot, and schema reference. `uq_finding_evidence_ref` enforces uniqueness on `(finding_id, evidence_reference)`; evidence cascades with its finding.

The API/service layer, rather than the database enum alone, enforces the assessment and finding transition graphs, synthetic provenance allowlist, field sanitization, admin-only risk acceptance, and strict audit writes. There are no binary evidence, raw HTTP exchange, credential, or scanner-result tables. Migration `0003` creates the schema only; assessment `in_progress` does not schedule work or make network requests.

Phase 3's PostgreSQL model and API regression tests cover these constraints and relationships. The M5 local integration verification used PostgreSQL 18; the application migrations and tests remain PostgreSQL-backed.

## Phase 4 Additive Intelligence Tables (`0004_security_intelligence`)

Migration `0004_security_intelligence` follows `0003_assessments_findings` and preserves the
existing records. It adds:

- **Finding provenance:** `findings.origin` distinguishes `synthetic_fixture` and
  `authorized_import`. Existing rows receive the synthetic default.
- **Evidence provenance:** `finding_evidence.origin` distinguishes synthetic fixture metadata
  from authorized imported metadata. This migration adds metadata only; it creates no binary
  evidence store.
- **`assessment_authorizations`:** attributable authorization reference, purpose, validity window,
  pending/approved/rejected state, reviewer, and timestamps. Approval is an application record,
  not independent validation or permission to contact a target.
- **`finding_import_batches` and `finding_sources`:** bounded import counts and source lineage,
  source-level uniqueness, normalized fingerprint, origin, and normalization version. Raw JSON
  batches are not retained.
- **`finding_score_assessments`:** canonical CVSS v3.1 vector, server-calculated base score and
  severity band, independent confidence and basis, calculator version, and assessor.
- **`finding_intelligence_runs`:** local advisory provider name, input fingerprint, validated
  structured result, and an advisory-only marker.
- **`finding_review_items`:** bounded recommendation, submitter, pending/approved/rejected state,
  reviewer, rationale, and timestamps. There is deliberately no job or execution relationship.

Authorized imports may carry bounded sanitized evidence metadata using existing evidence types.
Optional hashes are computed only over canonical metadata. The import path rejects common raw HTTP
request/status lines and sensitive header lines; it does not fetch sources or accept binary/raw
request-response content. CVSS/confidence records remain separate from Phase 3 risk score,
severity, and priority.

The migration has not been applied or independently verified in this implementation stage.

## Deferred Entities

- **Enum vs. `roles` Join Table:** A PostgreSQL `user_role` enum (`admin`, `analyst`, `viewer`) is used for MVP simplicity; a normalized `roles`/`permissions` matrix remains deferred post-MVP.
- **Deferred Phase 6+ Tables:** `assessment_runs`, `assessment_activity`, discovered assets/endpoints, and any secure object store remain deferred. Credentials are not in scope. Target execution and continuous assessment remain outside Phase 5.

The Phase 4 schema and APIs are implemented and the Phase 5 schema and reporting workflows are
implemented pending dedicated verification.
These deferred-table notes do not define permanent product limitations or authorize target
interaction. See the [Phase 4 plan](PHASE_4_SECURITY_INTELLIGENCE_PLAN.md).

## Phase 5 Implemented Schema (`0005_dashboard_history_reports`)

Migration `0005_dashboard_history_reports` follows `0004_security_intelligence` and is additive.
It adds:

- `assessment_snapshots`: append-only assessment metadata and sanitized aggregate/timeline payloads
  plus a canonical source hash.
- `assessment_finding_snapshots`: immutable finding-state rows for a snapshot, including origin,
  CVSS, confidence, severity, status, contextual risk, and remediation metadata.
- `assessment_comparisons`: exact baseline/current snapshot references and canonical comparison
  payload/hash.
- `report_records`: snapshot-bound report metadata, format/type/template version, lifecycle, and
  canonical payload hash.
- `report_artifacts`: server storage key, MIME type, size, and artifact SHA-256 metadata.

Snapshot origin is explicitly `synthetic_fixture`, `authorized_import`, `legacy`, or `unknown`.
Unknown provenance is not inferred as synthetic or authorized. Snapshots and comparisons never
rewrite current assessment/finding rows.

Report storage is server-mediated and does not store binary evidence or raw request/response data.
Reports may only be generated for completed assessments in the current implementation.
