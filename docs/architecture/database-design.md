# Database Architecture & Phase 1 Schema Decisions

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

## Deferred Entities

- **Enum vs. `roles` Join Table:** A PostgreSQL `user_role` enum (`admin`, `analyst`, `viewer`) is used for MVP simplicity; a normalized `roles`/`permissions` matrix remains deferred post-MVP.
- **Deferred Phase 3–6 Tables:** `target_credentials`, `assessments`, `assessment_jobs`, `discovered_assets`, `endpoints`, `findings`, `finding_evidence`, `risk_assessments`, `ai_analysis_records`, `approval_records`, and `reports` remain deferred to their corresponding roadmap phases.
