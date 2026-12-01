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

## Schema Decisions & Deferred Entities

- **Enum vs. `roles` Join Table:** A PostgreSQL `user_role` enum (`admin`, `analyst`, `viewer`) is used for MVP simplicity; a normalized `roles`/`permissions` matrix remains deferred post-MVP.
- **Deferred Phase 2–6 Tables:** `targets`, `target_credentials`, `scope_rules`, `assessments`, `assessment_jobs`, `discovered_assets`, `endpoints`, `findings`, `finding_evidence`, `risk_assessments`, `ai_analysis_records`, `approval_records`, `audit_logs`, and `reports` are intentionally deferred to their corresponding roadmap phases so each migration stays tightly scoped and reviewed.
