# Audit Infrastructure & Request Correlation Architecture

Implemented in **Phase 2 — Milestone 2**.

## 1. Request Correlation (`backend/app/core/correlation.py`)

- **Header:** `X-Request-ID`
- **Validation:** Incoming IDs are accepted only if they match `^[A-Za-z0-9_-]{8,64}$`. Missing, oversized, or malformed values (e.g., containing whitespace or newlines) are discarded and replaced with a fresh UUIDv4 to prevent log injection.
- **Propagation:** Bound to `ContextVar`, `request.state.correlation_id`, and `structlog.contextvars` for the request lifetime, and echoed on every HTTP response.
- **Boundary:** Correlation IDs are strictly observational and are never used for authentication or authorization.

## 2. Metadata Sanitization (`backend/app/core/sanitization.py`)

Shared between `structlog` (`app/core/logging.py`) and `AuditService` (`app/services/audit_service.py`):
- **Sensitive Key Redaction:** Recursively masks keys containing `password`, `passwd`, `secret`, `token`, `access_token`, `refresh_token`, `authorization`, `cookie`, `set-cookie`, `api_key`, `apikey`, `credential`, `private_key`, `jwt`, `session_id`, `raw_body`, or `request_body`.
- **String Scrubbing:** Redacts `Bearer ...`, `Basic ...`, JWT-shaped strings (`eyJ...`), and inline `key=value` / `key: value` secret patterns.
- **Bounds:** Enforces `MAX_METADATA_DEPTH = 5`, `MAX_COLLECTION_ITEMS = 50`, `MAX_STRING_LENGTH = 500`, and `MAX_METADATA_BYTES = 8192`.

## 3. AuditService & Event Catalog (`backend/app/services/audit_service.py`)

- Supports both actor-attributed events and system-generated events (`actor_id=None`).
- **Event Types Implemented in Milestone 2:**
  - `auth.register.succeeded`, `auth.register.denied`, `auth.register.failed`
  - `auth.login.succeeded`, `auth.login.failed`
  - `auth.token.rejected`
  - `auth.access_denied` (emitted by `require_roles` on HTTP `403`)
  - `admin.users_listed`
- **Failure Behavior:**
  - `strict=False` (default for auth telemetry): logs `audit_persistence_failed` and rolls back cleanly without masking the underlying auth response.
  - `strict=True` (reserved for Milestone 3+ governance mutations): rolls back and raises `AuditPersistenceError` (`500`) so security-critical state changes cannot commit without an audit record.

## 4. Access Restrictions & Integrity Limitations

- `AuditLogRepository` provides `create`, `find_matching_in_correlation`, and `list_events` only—no `update` or `delete` methods exist.
- `GET /api/v1/audit-logs` (read-only API endpoint for `admin` and `analyst`, `403` for `viewer`) is **deferred to Milestone 3** per [PHASE_2_TARGET_SCOPE_AUDIT_PLAN.md](PHASE_2_TARGET_SCOPE_AUDIT_PLAN.md) §13.
- **Integrity Limitation:** Because PostgreSQL runs under a standard relational schema, a privileged DBA with direct SQL access could alter `audit_logs` outside the application layer.
