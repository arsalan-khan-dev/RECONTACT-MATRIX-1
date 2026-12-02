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

## Deferred Entities

- **Enum vs. `roles` Join Table:** A PostgreSQL `user_role` enum (`admin`, `analyst`, `viewer`) is used for MVP simplicity; a normalized `roles`/`permissions` matrix remains deferred post-MVP.
- **Deferred Phase 4+ Tables:** `target_credentials`, `assessment_jobs`, `discovered_assets`, `endpoints`, `ai_analysis_records`, `approval_records`, and `reports` remain deferred to later phases.
