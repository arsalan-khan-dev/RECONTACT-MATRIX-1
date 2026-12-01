# ReconTact Matrix — Phase 2: Target Management, Scope Governance & Audit Foundation Plan

> **Phase Status:** Planning Only (No implementation code, migrations, or scanner integrations created in this step).  
> **Baseline Git Checkpoint:** `main` @ `5fd5c5b14f308173dab4ffccb41c905718c42564` (`feat: establish ReconTact Matrix foundation`).  
> **Attribution Convention:**  
> - **[Proposal Requirement]** — Directly mandated by [ReconTact Matrix Project Proposal.docx](../ReconTact%20Matrix%20Project%20Proposal.docx).  
> - **[Architectural Recommendation]** — Engineering design decision refining how Phase 2 satisfies the proposal safely and modularly.

---

## 1. Existing Architecture Review

Review of the Phase 1 codebase (`backend/`, `frontend/`, `deploy/`, `docs/`) confirms the following established foundation:

- **Backend (`backend/app/`):**
  - `core/config.py`: `Settings` (`pydantic-settings`) with strict startup validation for `JWT_SECRET_KEY`, `DATABASE_URL`, `CORS_ORIGINS`, and `ALLOW_DEV_REGISTRATION`.
  - `core/logging.py`: `structlog` JSON logging with recursive key redaction (`_SENSITIVE_KEY_FRAGMENTS`: `password`, `secret`, `token`, `authorization`, `cookie`, `api_key`, `apikey`, `credential`).
  - `core/security.py`: Argon2id hashing (`argon2-cffi`) and `pyjwt` access token issuance/decoding (`sub`, `role`, `type`, `iat`, `exp`).
  - `core/exceptions.py`: `AppError` hierarchy (`AuthenticationError`, `AuthorizationError`, `ConflictError`, `NotFoundError`) mapped to `{"error": {"code", "message", "details"}}`.
  - `db/base.py` & `db/session.py`: SQLAlchemy 2.0 `DeclarativeBase` with `NAMING_CONVENTION`, `UUIDPrimaryKeyMixin`, `TimestampMixin` (UTC `TIMESTAMPTZ`), `psycopg` v3 engine, and `get_db` dependency.
  - `models/user.py`: `User` table and `UserRole` enum (`admin`, `analyst`, `viewer`).
  - `api/deps.py`: `get_current_user` and `require_roles(*allowed_roles)` RBAC guard.
  - `api/v1/router.py`: Registers `health`, `auth` (`/login`, `/register`, `/me`), and `users` (admin-only `GET /users`).
- **Frontend (`frontend/src/`):**
  - `app/AppShell.tsx`, `Sidebar.tsx`, `Header.tsx`, `navigation.ts`: Responsive dark-first shell (`#0B0F14` canvas, `#121821` surface, `#171F2B` card, `#243042` border, `#3B82F6` brand).
  - `navigation.ts` already defines `/targets` (`phase: "Phase 2"`) and `/audit-logs` (`phase: "Phase 2"`) as `implemented: false` placeholders.
  - `components/ui/`: Reusable `Button`, `Input`, `FormField`, `Card`, `Badge`, `DataTable<T>`, `States` (`LoadingSpinner`, `SkeletonBlock`, `EmptyState`, `ErrorState`), and `ConfirmModal`.
  - `features/auth/`: `AuthContext` (`sessionStorage` JWT, `/auth/me` hydration) and `LoginPage`.
- **Infrastructure (`deploy/docker-compose.yml`):** PostgreSQL 16 and Redis 7 isolated on `recontact_internal`; FastAPI (`8000`) and Vite (`5173`) bound to `127.0.0.1` on `recontact_edge`.

### Key Gap Identified for Phase 2
1. **Request Correlation ID:** Phase 1 `structlog` does not yet bind a per-request `correlation_id` (`X-Request-ID`), which Phase 2 audit logging needs to trace API requests across services and audit entries.
2. **Existing Auth Audit Hooks:** Phase 1 `AuthService` logs login/registration to stdout via `structlog`, but has no PostgreSQL `audit_logs` persistence yet. Phase 2 will wire `AuditService` into `AuthService` and `require_roles` access-denied paths cleanly.
3. **Target Credentials Boundary:** `PHASE_0_ARCHITECTURE_AND_PLAN.md` noted `target_credentials` for BOLA/BFLA replay; per Phase 2's strict governance-only boundary (no credential testing or target network interaction), `target_credentials` is intentionally **excluded from Phase 2** and deferred to Phase 3/4.

---

## 2. Phase 2 Objectives

Establish the **governance, authorization, and auditability layer** required before any reconnaissance or security testing engine is introduced:

1. **Target Registry:** Allow authorized operators to register, inspect, update, activate, and deactivate isolated laboratory targets with explicit authorization documentation references.
2. **Scope Policy Management:** Provide versioned, deny-by-default scope policies binding permitted lab identifiers, path boundaries, rate limits, review status, and expiration timestamps to each target.
3. **Centralized Scope Governance:** Implement a pure, fail-closed backend policy evaluation engine (`ScopeGovernanceService`) validated against internal policy rules and simulated request metadata—without performing real network I/O.
4. **Structured Audit Logging:** Persist tamper-resistant, append-only audit records for authentication events, target/scope lifecycle changes, scope governance decisions, and access-denied events, with strict secret redaction and RBAC protection.
5. **Frontend Governance Workbench:** Deliver `/targets`, `/targets/:id`, and `/audit-logs` views integrated into the existing Phase 1 shell and design system.

### Explicit Non-Goals (Phase 2 Boundaries)
No reconnaissance crawlers, OWASP ZAP/Nuclei integrations, vulnerability scanning, outbound `ScopedHttpClient` network requests, credential testing, or AI analysis workflows will be implemented in Phase 2.

---

## 3. Architecture Design

Phase 2 extends the existing FastAPI modular monolith without adding new containers or background workers:

```text
React Frontend (/targets, /targets/:id, /audit-logs)
        │  HTTPS REST JSON + Bearer JWT + optional X-Request-ID
        ▼
FastAPI Middleware (CorrelationIdMiddleware -> SecurityHeaders -> ExceptionHandlers)
        │
        ▼
API v1 Routers (targets.py, scope_policies.py, audit_logs.py)
  ├─ RBAC Guards (require_roles -> emits audit event on 403)
  └─ Pydantic v2 Schemas (strict URL/pattern/enum validation)
        │
        ▼
Service Layer
  ├─ TargetService         ──► TargetRepository        ──► PostgreSQL (targets)
  ├─ ScopePolicyService    ──► ScopePolicyRepository   ──► PostgreSQL (scope_policies)
  ├─ ScopeGovernanceService (pure policy evaluator on Target + ScopePolicy + SimulatedRequest)
  └─ AuditService          ──► AuditLogRepository      ──► PostgreSQL (audit_logs)
```

### Architectural Principles
- **Fail-Closed Governance:** `ScopeGovernanceService.evaluate(...)` returns `allowed=False` for any missing, draft, inactive, unapproved, expired, revoked, or malformed state.
- **No Network Side Effects:** `ScopeGovernanceService` accepts a `SimulatedRequestMetadata` DTO (`url`, `method`, `source_module`) and performs pure canonical URL/domain/path/policy evaluation in memory.
- **Cross-Cutting Auditability:** `AuditService` is injected into `TargetService`, `ScopePolicyService`, `ScopeGovernanceService`, `AuthService`, and `require_roles` so security-relevant events are recorded consistently within the backend.

---

## 4. Database Schema Proposal

Phase 1's `users` table and `user_role` enum (`admin`, `analyst`, `viewer`) remain **unchanged**—no redesign of Phase 1 models is needed.

Phase 2 introduces **3 new tables** via a single Alembic migration (`0002_target_scope_audit`):

### 4.1 `targets` Table
Stores registered, explicitly authorized isolated lab targets.

| Column | Type | Constraints / Default | Purpose |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` (`UUIDPrimaryKeyMixin`) | Target unique identifier |
| `name` | `VARCHAR(120)` | `NOT NULL`, `UNIQUE` (case-insensitive index recommended) | Human-readable target name |
| `description` | `TEXT` | `NULLABLE` | Lab context / application notes |
| `target_type` | `ENUM('web','api','hybrid')` | `NOT NULL` (`target_type`) | Assessment surface classification |
| `base_url` | `VARCHAR(512)` | `NOT NULL` | Canonical lab base URL (e.g., `http://juice-shop:3000`) |
| `lab_reference` | `VARCHAR(120)` | `NOT NULL` | Explicit isolated lab identifier (e.g., `docker-lab-juice-shop`) |
| `authorization_reference` | `VARCHAR(255)` | `NOT NULL` | Reference to authorization record / lab approval note |
| `authorization_confirmed` | `BOOLEAN` | `NOT NULL`, default `false` | Explicit operator attestation of authorization |
| `status` | `ENUM('draft','active','inactive','archived')` | `NOT NULL`, default `'draft'` (`target_status`) | Lifecycle state |
| `created_by` | `UUID` | `FK -> users.id`, `NOT NULL`, `INDEX` | Creator actor |
| `updated_by` | `UUID` | `FK -> users.id`, `NULLABLE` | Last modifier actor |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` (`TimestampMixin`) | UTC creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` (`TimestampMixin`) | UTC last update timestamp |

### 4.2 `scope_policies` Table
Stores versioned, deny-by-default authorization boundaries for a target.

| Column | Type | Constraints / Default | Purpose |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | Policy unique identifier |
| `target_id` | `UUID` | `FK -> targets.id (ON DELETE RESTRICT)`, `NOT NULL`, `INDEX` | Owning target |
| `version` | `INTEGER` | `NOT NULL` (`UNIQUE(target_id, version)`) | Monotonic policy version per target |
| `allowed_lab_identifiers` | `JSONB` | `NOT NULL` | Non-empty list of permitted lab hosts/identifiers |
| `allowed_path_prefixes` | `JSONB` | `NOT NULL`, default `'["/"]'` | Permitted URL path prefixes |
| `excluded_paths` | `JSONB` | `NOT NULL`, default `'[]'` | Explicit deny-list path prefixes |
| `max_requests_per_sec` | `INTEGER` | `NOT NULL`, default `2`, `CHECK (1 <= max_rps <= 20)` | Conservative rate ceiling |
| `scan_intensity` | `ENUM('conservative','standard')` | `NOT NULL`, default `'conservative'` | Throttling profile |
| `authorization_status` | `ENUM('pending_review','approved','revoked','expired')` | `NOT NULL`, default `'pending_review'` | Governance approval state |
| `policy_status` | `ENUM('draft','active','disabled')` | `NOT NULL`, default `'draft'` | Operational enablement state |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Mandatory authorization expiration timestamp |
| `created_by` | `UUID` | `FK -> users.id`, `NOT NULL` | Policy author |
| `reviewed_by` | `UUID` | `FK -> users.id`, `NULLABLE` | Admin/reviewer who approved/rejected |
| `reviewed_at` | `TIMESTAMPTZ` | `NULLABLE` | Review timestamp |
| `review_note` | `TEXT` | `NULLABLE` | Reviewer rationale |
| `revoked_by` | `UUID` | `FK -> users.id`, `NULLABLE` | Actor who revoked policy |
| `revoked_at` | `TIMESTAMPTZ` | `NULLABLE` | Revocation timestamp |
| `revocation_reason` | `TEXT` | `NULLABLE` | Mandatory reason on revocation |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC update timestamp |

- **Constraint:** Partial unique index `uq_scope_policies_one_active_per_target` on `(target_id)` `WHERE policy_status = 'active'` ensures at most one active scope policy exists per target at any instant.

### 4.3 `audit_logs` Table
Append-only structured governance and security event log.

| Column | Type | Constraints / Default | Purpose |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | Event unique identifier |
| `actor_id` | `UUID` | `FK -> users.id (ON DELETE SET NULL)`, `NULLABLE`, `INDEX` | Authenticated actor (null for anonymous/failed login) |
| `actor_email` | `VARCHAR(255)` | `NULLABLE` | Snapshot of actor email at event time |
| `event_type` | `VARCHAR(80)` | `NOT NULL`, `INDEX` | Categorized event (e.g., `target.created`, `scope.denied`) |
| `resource_type` | `VARCHAR(50)` | `NOT NULL`, `INDEX` | Resource class (`auth`, `target`, `scope_policy`, `scope_governance`, `user`) |
| `resource_id` | `VARCHAR(64)` | `NULLABLE`, `INDEX` | Target resource UUID/identifier |
| `action` | `VARCHAR(64)` | `NOT NULL` | Operation performed (`create`, `activate`, `approve`, `revoke`, `evaluate`, `login`) |
| `outcome` | `ENUM('success','denied','failure')` | `NOT NULL`, `INDEX` (`audit_outcome`) | Result of action |
| `correlation_id` | `VARCHAR(64)` | `NOT NULL`, `INDEX` | Request correlation ID (`X-Request-ID`) |
| `metadata` | `JSONB` | `NOT NULL`, default `'{}'` | Strictly sanitized context metadata |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL`, `INDEX` | Immutable UTC event timestamp (no `updated_at`) |

---

## 5. API Endpoint Specifications

All routes live under `/api/v1` and return standard Phase 1 `AppError` JSON (`{"error": {"code", "message", "details"}}`) on failure.

### 5.1 Target Management (`/api/v1/targets`)

| Method | Route | Role(s) | Request Schema | Response Schema | Key Validation & Errors |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/targets` | `admin`, `analyst`, `viewer` | Query: `status?`, `target_type?`, `search?`, `limit`, `offset` | `PaginatedTargetsResponse` | `401` unauthenticated, `422` invalid query bounds |
| `POST` | `/targets` | `admin`, `analyst` | `TargetCreate` | `TargetRead` (`201`) | Valid `http`/`https` `base_url`, non-empty `lab_reference` & `authorization_reference`; `409` duplicate name, `403` viewer |
| `GET` | `/targets/{target_id}` | `admin`, `analyst`, `viewer` | Path: `target_id: UUID` | `TargetDetailRead` | Includes active scope summary; `404` if missing |
| `PATCH` | `/targets/{target_id}` | `admin`, `analyst` | `TargetUpdate` | `TargetRead` | Cannot set `status` directly (use lifecycle endpoints); `409` duplicate name, `404` missing |
| `POST` | `/targets/{target_id}/activate` | `admin`, `analyst` | Optional `TargetLifecycleNote` | `TargetRead` | Requires `authorization_confirmed=True` and non-archived status; `400`/`409` if unconfirmed or archived |
| `POST` | `/targets/{target_id}/deactivate` | `admin`, `analyst` | Optional `TargetLifecycleNote` | `TargetRead` | Transitions `active` → `inactive`; `404` missing |

### 5.2 Scope Policy Management (`/api/v1/targets/{target_id}/scope-policies` & `/api/v1/scope-policies`)

| Method | Route | Role(s) | Request Schema | Response Schema | Key Validation & Errors |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/targets/{target_id}/scope-policies` | `admin`, `analyst`, `viewer` | Query: `limit`, `offset` | `list[ScopePolicyRead]` | Ordered by `version DESC`; `404` target missing |
| `POST` | `/targets/{target_id}/scope-policies` | `admin`, `analyst` | `ScopePolicyCreate` | `ScopePolicyRead` (`201`) | `expires_at` must be future UTC; `allowed_lab_identifiers` non-empty; path prefixes start with `/`; auto-increments `version`; starts `pending_review`/`draft` |
| `PATCH` | `/scope-policies/{policy_id}` | `admin`, `analyst` | `ScopePolicyUpdate` | `ScopePolicyRead` | Editable **only** while `policy_status == 'draft'` and `authorization_status == 'pending_review'`; `409` if already approved/active/revoked |
| `POST` | `/scope-policies/{policy_id}/review` | `admin` | `ScopePolicyReviewRequest` (`decision: approve\|reject`, `activate: bool`, `review_note`) | `ScopePolicyRead` | Approves policy (and optionally activates it, disabling prior active version); `403` non-admin, `409` expired/revoked |
| `POST` | `/scope-policies/{policy_id}/revoke` | `admin`, `analyst` | `ScopePolicyRevokeRequest` (`reason`, min 5 chars) | `ScopePolicyRead` | Immediately sets `authorization_status='revoked'`, `policy_status='disabled'`; `409` if already revoked |
| `POST` | `/targets/{target_id}/scope-evaluate` | `admin`, `analyst` | `ScopeEvaluationRequest` (`url`, `method`, `simulated_context`) | `ScopeEvaluationResponse` | **Pure policy simulation only** (zero network calls); logs decision to `audit_logs` |

### 5.3 Audit Logs (`/api/v1/audit-logs`)

| Method | Route | Role(s) | Request Schema | Response Schema | Key Validation & Errors |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/audit-logs` | `admin`, `analyst` *(read-only)* | Query: `event_type?`, `resource_type?`, `outcome?`, `actor_id?`, `from_ts?`, `to_ts?`, `limit`, `offset` | `PaginatedAuditLogsResponse` | `403` for `viewer`; strictly read-only (no POST/PUT/PATCH/DELETE endpoints) |

---

## 6. RBAC Permission Matrix

Least-privilege access boundaries combining Phase 1 `UserRole` (`admin`, `analyst`, `viewer`) with Scope Governance:

| Capability | `admin` | `analyst` | `viewer` | Governance Interaction |
| :--- | :---: | :---: | :---: | :--- |
| View Targets & Scope Policies | Yes | Yes | Yes | Read-only visibility |
| Create / Edit Targets | Yes | Yes | **No (403)** | Logged to `audit_logs` |
| Activate / Deactivate Targets | Yes | Yes | **No (403)** | Activation blocked if `authorization_confirmed=False` |
| Create / Edit Draft Scope Policies | Yes | Yes | **No (403)** | Drafts have zero execution authority |
| Approve / Activate Scope Policies | Yes | **No (403)** | **No (403)** | Separation of duties: `analyst` drafts, `admin` approves |
| Revoke Scope Policies | Yes | Yes | **No (403)** | Fail-safe emergency stop allowed for both operators |
| Simulate Scope Evaluation | Yes | Yes | **No (403)** | Evaluates policy without network I/O; audited |
| View Audit Logs (`/audit-logs`) | Yes | Yes (Read-Only) | **No (403)** | Prevents leaking operational/auth metadata to viewers |
| Manage Users / Admin Endpoints | Yes | **No (403)** | **No (403)** | Phase 1 `GET /users` pattern preserved |

---

## 7. Scope Governance Design

`ScopeGovernanceService` (`backend/app/services/scope_governance_service.py`) is the single authoritative decision point for scope authorization.

### Deterministic Evaluation Pipeline (Fail-Closed)
Given `(target_id, SimulatedRequestMetadata(url, method, source_module))`:
1. **Parse & Canonicalize URL:** Validate scheme (`http` or `https` only), extract lowercase IDNA hostname + port, normalize path (`posixpath.normpath`) to neutralize `/public/../admin` traversal, strip fragments. Reject malformed URLs (`DENY_INVALID_URL`).
2. **Infrastructure Denylist Check:** Unconditionally reject platform infrastructure hosts/IPs (`postgres`, `redis`, `backend`, `169.254.169.254`, `169.254.0.0/16`) (`DENY_INFRASTRUCTURE_PROTECTED`).
3. **Target Authorization Check:** Verify `target` exists, `target.status == 'active'`, and `target.authorization_confirmed is True` (`DENY_TARGET_NOT_AUTHORIZED` / `DENY_TARGET_INACTIVE`).
4. **Active Scope Policy Lookup:** Fetch active `ScopePolicy` for `target_id`. If none exists, deny (`DENY_NO_ACTIVE_POLICY`).
5. **Policy State & Expiration Check:**
   - Reject if `policy.authorization_status != 'approved'` or `policy.policy_status != 'active'` (`DENY_POLICY_NOT_APPROVED`).
   - Reject if `policy.expires_at <= now(UTC)` (`DENY_POLICY_EXPIRED`), and optionally transition/record expiration state.
6. **Lab Identifier / Domain Allowlist:** Canonical hostname (or `host:port`) must match `policy.allowed_lab_identifiers` (`DENY_HOST_OUT_OF_SCOPE`).
7. **Path Exclusion & Inclusion:** Check `excluded_paths` first (deny-wins: `DENY_PATH_EXCLUDED`), then verify path matches at least one `allowed_path_prefixes` entry (`DENY_PATH_NOT_PERMITTED`).
8. **Decision & Audit:** Return `ScopeDecision(allowed, reason_code, policy_id, policy_version, evaluated_at)` and record `scope_governance.allowed` or `scope_governance.denied` in `audit_logs`.

> **Boundary Guarantee:** `ScopeGovernanceService` has **zero HTTP client imports** (`httpx`, `urllib.request`, `requests` are prohibited inside `scope_governance_service.py`).

---

## 8. Audit Logging Architecture

- **Correlation Middleware (`app/core/correlation.py`):** Reads `X-Request-ID` (if valid UUID/alphanumeric <= 64 chars) or generates a UUIDv4, binds it to `structlog.contextvars` and `request.state.correlation_id`, and echoes `X-Request-ID` on responses.
- **AuditService (`app/services/audit_service.py`):**
  - `record_event(actor, event_type, resource_type, resource_id, action, outcome, metadata, correlation_id)`
  - Passes `metadata` through `sanitize_audit_metadata()`, reusing the same sensitive-key redaction rules as `core/logging.py` (`password`, `secret`, `token`, `authorization`, `cookie`, `api_key`, `credential`) plus regex scrubbing for `Bearer <token>` strings.
- **Events Recorded in Phase 2:**
  - `auth.login.succeeded`, `auth.login.failed`, `auth.register.succeeded`, `auth.access_denied` (on 403 RBAC failures)
  - `target.created`, `target.updated`, `target.activated`, `target.deactivated`
  - `scope_policy.created`, `scope_policy.updated`, `scope_policy.approved`, `scope_policy.rejected`, `scope_policy.revoked`, `scope_policy.expired`
  - `scope_governance.allowed`, `scope_governance.denied`
- **Integrity & Documented Limitations:**
  - Application-level immutability: `AuditLogRepository` implements `create` and `list` only (no `update`/`delete` methods); no mutating API endpoints exist; `AuditLog` model omits `updated_at`.
  - **Limitation:** Because PostgreSQL runs as a standard relational DB under the application role, a privileged DBA or container root with direct SQL access could still execute `DELETE`/`UPDATE` on `audit_logs`. True cryptographic/WORM tamper-proofing is outside the semester MVP scope and documented as a known limitation.

---

## 9. Frontend Page Specifications

Preserves the Phase 1 `AppShell`, `Sidebar`, `Header`, and design tokens (`#0B0F14` canvas, `#121821` surface, `#171F2B` card, `#243042` border, `#3B82F6` CTA). `DashboardPage` remains untouched except `navigation.ts` flips `/targets` and `/audit-logs` to `implemented: true`.

1. **Targets Listing Page (`/targets`):**
   - Header with `+ Register Target` button (hidden/disabled for `viewer`).
   - Filter bar: search by name/lab reference, `status` filter, `target_type` filter.
   - `DataTable` columns: Name, Type (`Badge`), Base URL (`font-mono`), Lab Reference, Authorization (`Confirmed` / `Unconfirmed` `Badge`), Status (`active`/`draft`/`inactive`), Updated At.
   - Loading (`TableSkeleton`), Empty (`EmptyState` with CTA), and Error (`ErrorState` with Retry).
2. **Target Create / Edit Form (Modal or `/targets/new` & edit drawer):**
   - React Hook Form + Zod validation: Name, Description, Target Type, Base URL (`http`/`https`), Lab Reference, Authorization Reference, and explicit **Authorization Attestation Checkbox**.
3. **Target Details & Scope Policy Page (`/targets/:id`):**
   - Target metadata card + Activate / Deactivate buttons (`ConfirmModal` before state change).
   - **Scope Policies Section:** Versioned policy table showing Version, Authorization Status (`pending_review`/`approved`/`revoked`/`expired`), Policy Status (`draft`/`active`/`disabled`), Expires At, Max RPS.
   - Actions: `Create Policy` form, `Approve / Reject` modal (`admin` only), `Revoke` modal (with mandatory reason), and a **Scope Governance Simulator** card (enter simulated URL + method → shows deterministic `ALLOWED` / `DENIED` + `reason_code` badge).
4. **Audit Logs Page (`/audit-logs`):**
   - Access guard: `viewer` sees clear 403/restricted notice.
   - Filter bar: `event_type`, `resource_type`, `outcome` (`success`/`denied`/`failure`), date range.
   - `DataTable` columns: Timestamp (`font-mono tabular-nums`), Actor Email, Event Type, Resource, Action, Outcome (`Badge`), Correlation ID, expandable/drawer JSON metadata viewer.

---

## 10. Testing Plan

All tests run against isolated PostgreSQL transactions and simulated request metadata—**zero real external targets or network calls**.

- **Backend Unit Tests (`pytest`):**
  - `test_scope_governance.py`: Valid in-scope URL allowed; unconfirmed target denied; inactive target denied; missing policy denied; `pending_review` / `revoked` / `expired` / `disabled` policy denied; path traversal (`/public/../admin`) caught; excluded path overrides allowed prefix; infrastructure hosts (`postgres`, `redis`, `169.254.169.254`) denied; malformed URL denied.
  - `test_audit_sanitizer.py`: Verifies `password`, `token`, `authorization`, `Bearer ...` patterns are masked in `audit_logs.metadata`.
- **Backend API & RBAC Integration Tests (`pytest` + PostgreSQL):**
  - Target CRUD, duplicate name `409`, activate blocked when `authorization_confirmed=False`.
  - Scope policy versioning, single-active-policy constraint, `analyst` blocked (`403`) from `/review` (approval), `admin` allowed, `viewer` blocked (`403`) from all mutations and `/audit-logs`.
  - Audit log persistence verified on login, failed login, target lifecycle, scope approval/revocation, scope evaluation, and `403` access-denied events.
  - Alembic migration `0002` upgrade/downgrade test.
- **Frontend Tests (`Vitest` + React Testing Library):**
  - `TargetsPage.test.tsx`: Loading/empty/error states, create target Zod validation, `viewer` role hides mutation controls.
  - `ScopePolicySection.test.tsx`: Policy creation validation, `admin`-only approve button visibility, simulated scope evaluation result rendering.
  - `AuditLogsPage.test.tsx`: Filter interaction and table rendering.

---

## 11. Security Considerations

- **Deny-by-Default & Fail-Closed:** Every target starts `draft` with `authorization_confirmed=False`; every scope policy starts `pending_review`/`draft` with a mandatory `expires_at`; any ambiguity in `ScopeGovernanceService` returns `allowed=False`.
- **Separation of Duties:** `analyst` can register targets and draft scope policies, but only `admin` can approve scope policies; both can emergency-revoke.
- **Secret Hygiene:** Audit metadata passes through recursive key + bearer-token redaction; no credentials or tokens are stored on targets or scope policies in Phase 2.
- **No SSRF / Proxy Risk:** No outbound HTTP client exists in Phase 2; scope evaluation is strictly symbolic/in-memory.

---

## 12. File-by-File Implementation Roadmap

### Backend (`backend/`)
- `alembic/versions/202612xx_0002_target_scope_audit.py` — Migration for `targets`, `scope_policies`, `audit_logs`.
- `app/core/correlation.py` — `X-Request-ID` middleware & contextvar helper.
- `app/models/target.py`, `app/models/scope_policy.py`, `app/models/audit_log.py` (+ export in `app/models/__init__.py`).
- `app/schemas/target.py`, `app/schemas/scope_policy.py`, `app/schemas/audit_log.py`.
- `app/repositories/target_repository.py`, `scope_policy_repository.py`, `audit_log_repository.py`.
- `app/services/audit_service.py`, `target_service.py`, `scope_policy_service.py`, `scope_governance_service.py` (+ update `auth_service.py` & `api/deps.py` to emit audit events).
- `app/api/v1/targets.py`, `scope_policies.py`, `audit_logs.py` (+ register in `router.py`).
- `tests/test_targets_api.py`, `test_scope_policies_api.py`, `test_scope_governance.py`, `test_audit_logs_api.py`.

### Frontend (`frontend/src/`)
- `types/target.ts`, `types/scopePolicy.ts`, `types/auditLog.ts`.
- `lib/apiClient.ts` (extend with typed target, scope policy, evaluation, and audit endpoints).
- `features/targets/TargetsPage.tsx`, `TargetFormModal.tsx`, `TargetDetailPage.tsx`.
- `features/targets/ScopePolicySection.tsx`, `ScopeSimulatorCard.tsx`.
- `features/audit/AuditLogsPage.tsx`.
- `app/navigation.ts` & `App.tsx` (enable `/targets`, `/targets/:id`, `/audit-logs`).
- `test/TargetsPage.test.tsx`, `test/AuditLogsPage.test.tsx`.

### Documentation (`docs/` & `README.md`)
- Update `README.md`, `docs/architecture/database-design.md`, `docs/roadmap.md`, `docs/guides/setup-and-environment.md`.
- Add `docs/api/phase-2-governance-api.md` and `docs/architecture/scope-governance-and-audit.md`.

---

## 13. Implementation Sequence with Milestones

| Milestone | Scope | Verification Gate |
| :--- | :--- | :--- |
| **M1: Database & Models** | `Target`, `ScopePolicy`, `AuditLog` ORM models + Alembic `0002` migration | `alembic upgrade head` & `downgrade` pass on Postgres |
| **M2: Audit & Correlation** | `CorrelationIdMiddleware`, `AuditService` + sanitizer, wire into `AuthService` & RBAC `403` | Audit unit + auth audit integration tests pass |
| **M3: Target & Scope APIs** | Repositories, `TargetService`, `ScopePolicyService`, API v1 routes + RBAC | Target & Scope Policy API/RBAC tests pass |
| **M4: Scope Governance Engine** | `ScopeGovernanceService` + `/scope-evaluate` simulation endpoint | Exhaustive fail-closed unit + API tests pass |
| **M5: Frontend Workbench** | `/targets`, `/targets/:id`, `/audit-logs` pages + Vitest suite | `tsc --noEmit`, `vitest run`, `vite build` pass |
| **M6: Docs & Full-Stack Check** | Update docs, run `ruff`, `pytest`, Docker Compose smoke test | All checks green, clean `git status` |

---

## 14. Acceptance Criteria

1. Targets cannot be activated without `authorization_confirmed=True` and valid `authorization_reference`.
2. Scope policies enforce deny-by-default, mandatory `expires_at`, single active policy per target, and `admin`-only approval.
3. `ScopeGovernanceService` fails closed on all invalid/expired/revoked/unapproved/out-of-scope simulated inputs with zero network I/O.
4. All auth, target, scope, governance, and `403` events write sanitized rows to `audit_logs` with `correlation_id`; `viewer` is blocked (`403`) from reading `/audit-logs`; no update/delete audit endpoints exist.
5. Full `pytest`, `ruff`, `tsc --noEmit`, `vitest`, and `vite build` suites pass after final edits.

---

## 15. Risks and Mitigations

| Risk | Mitigation |
| :--- | :--- |
| **URL canonicalization edge cases (ports, trailing slashes, `..`)** | Centralize parsing in one helper using `urllib.parse` + `posixpath.normpath` and cover with parameterized unit tests. |
| **Race condition activating two scope policies concurrently** | Enforce partial unique index `uq_scope_policies_one_active_per_target` in PostgreSQL inside the service transaction. |
| **Audit log bloat or accidental secret leakage** | Enforce `sanitize_audit_metadata` before DB insert and index `created_at`, `event_type`, `resource_type`, `outcome`. |
| **Scope creep into Phase 3 network/recon features** | Prohibit `httpx`/Playwright/Celery imports in Phase 2 modules during code review. |

---

## 16. Estimated Task Breakdown

1. **M1 (Models & Migration):** ~0.5 day
2. **M2 (Audit Logging & Correlation):** ~0.5 day
3. **M3 (Targets & Scope Policy Backend):** ~1 day
4. **M4 (Scope Governance Engine & Unit Suite):** ~0.5–1 day
5. **M5 (Frontend Targets, Scope & Audit UI + Tests):** ~1.5 days
6. **M6 (Docs & Full-Stack Regression Verification):** ~0.5 day
