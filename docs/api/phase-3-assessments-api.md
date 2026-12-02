# Phase 3 Assessment Management API (`/api/v1/assessments`)

Implemented in **Phase 3 — Milestone 2**. All operations manage governance records only and **never** initiate network requests, crawling, or scanning.

## Endpoints

| Method | Route | Roles | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/assessments` | `admin`, `analyst`, `viewer` | Paginated list (`target_id`, `status`, `assessment_type`, `search`) |
| `POST` | `/api/v1/assessments` | `admin`, `analyst` | Create `draft` assessment pinned to active target & active approved scope policy |
| `GET` | `/api/v1/assessments/{id}` | `admin`, `analyst`, `viewer` | Retrieve assessment detail with `target_name` & `pinned_scope_policy` |
| `PATCH` | `/api/v1/assessments/{id}` | `admin`, `analyst` | Update metadata while `status == draft` |
| `POST` | `/api/v1/assessments/{id}/submit` | `admin`, `analyst` | Transition `draft` → `pending_approval` (revalidates pinned policy) |
| `POST` | `/api/v1/assessments/{id}/review` | `admin` **only** | `approve` (`pending_approval` → `approved`) or `reject` (→ `draft` with mandatory `review_note`) |
| `POST` | `/api/v1/assessments/{id}/start` | `admin`, `analyst` | Transition `approved` → `in_progress` (record-management state only) |
| `POST` | `/api/v1/assessments/{id}/complete` | `admin`, `analyst` | Transition `in_progress` → `completed` (terminal) |
| `POST` | `/api/v1/assessments/{id}/cancel` | `admin`, `analyst` | Cancel non-terminal assessment (terminal) |
| `GET` | `/api/v1/assessments/{id}/summary` | `admin`, `analyst`, `viewer` | Aggregated synthetic finding & evidence counts |

## Governance and Verification Details

- Creation requires an active target with explicit authorization confirmation and an active approved scope policy. The assessment stores the selected `target_id` and `scope_policy_id`; later policy changes do not silently rewrite that snapshot.
- Submission and start revalidate eligibility against the pinned policy. A revoked, expired, disabled, or superseded policy fails closed; the assessment does not start.
- `in_progress` is a record-management status only. It does not enqueue a job, contact a target, or invoke a scanner. `completed` and `cancelled` are terminal assessment states and do not accept new findings.
- All mutations are attributed to an authenticated actor and use the existing strict audit service/correlation ID infrastructure. Admin-only approval/rejection and denied review attempts are enforced by the API, not just the UI.
- M5 verification: PostgreSQL-backed backend suite passed (38 tests); an authenticated loopback workflow covered target/policy setup, policy pinning and revalidation, approval, lifecycle actions, and role restrictions. Docker Compose verification was blocked by the unavailable Docker Desktop Linux engine.
