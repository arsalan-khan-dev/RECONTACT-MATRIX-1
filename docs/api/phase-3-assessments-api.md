# Phase 3 Assessment Management API (`/api/v1/assessments`)

Implemented in **Phase 3 — Milestone 2**. Assessment-management and synthetic-profile operations
manage governance records only and do not initiate network requests. Fixed worker execution is
described separately below.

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
| `GET` | `/api/v1/synthetic-profiles` | `admin`, `analyst`, `viewer` | Read-only catalog of built-in synthetic profiles and finding fixtures |
| `GET` | `/api/v1/synthetic-profiles/{profile_id}` | `admin`, `analyst`, `viewer` | Retrieve one built-in fixture profile |
| `POST` | `/api/v1/assessments/{id}/synthetic-profiles/apply` | `admin`, `analyst` | Add selected built-in synthetic finding fixtures to a non-terminal assessment |

## Synthetic Profile Fixtures

The profile catalog is static, versioned data with `execution_mode: "fixture_only"`; it
contains no target addresses, request parameters, or scanner instructions. Applying a profile
does not change assessment lifecycle state or contact a target. Profiles declare compatible
assessment types and contain only finding metadata.

The apply request is:

```json
{
  "profile_id": "web-app-basics",
  "fixture_ids": ["web-access-review"]
}
```

`fixture_ids` is optional (omitted means all profile fixtures) and cannot contain duplicates.
The response contains the assessment/profile identifiers, profile version, number of selected
fixtures, number newly created, and persisted findings. Each generated finding has
`origin: "synthetic_fixture"` plus `source_profile_id`, `source_fixture_id`, and
`source_fixture_version`. Those provenance fields are set by the server, not accepted from
finding-create requests. Reapplying the same profile/fixture set is idempotent and returns
existing records; the first application returns HTTP 201 and a replay returns HTTP 200.
The database enforces complete provenance tuples and uniqueness per assessment/profile/fixture.

Generated findings start in `open` and use the existing finding status and review endpoints.
Analyst/admin write access and viewer read-only access follow the existing RBAC rules; terminal
assessments reject fixture additions. Every application (including an idempotent replay) records
a strict audit event with profile identifiers and counts, but no finding prose.

## Governance and Verification Details

- Creation requires an active target with explicit authorization confirmation and an active approved scope policy. The assessment stores the selected `target_id` and `scope_policy_id`; later policy changes do not silently rewrite that snapshot.
- Submission and start revalidate eligibility against the pinned policy. A revoked, expired, disabled, or superseded policy fails closed; the assessment does not start.
- `in_progress` is a record-management status only. It does not enqueue a job, contact a target, or invoke a scanner. `completed` and `cancelled` are terminal assessment states and do not accept new findings.
- All mutations are attributed to an authenticated actor and use the existing strict audit service/correlation ID infrastructure. Admin-only approval/rejection and denied review attempts are enforced by the API, not just the UI.
- M5 verification: PostgreSQL-backed backend suite passed (38 tests); an authenticated loopback workflow covered target/policy setup, policy pinning and revalidation, approval, lifecycle actions, and role restrictions. Docker Compose verification was blocked by the unavailable Docker Desktop Linux engine.

## Assessment Runs

Assessment runs are separate from assessment lifecycle updates. A run plan pins the scope-policy
version and requires an Analyst submission followed by independent Admin approval before dispatch.
The fixed worker allowlist rejects arbitrary task names and user-supplied commands.

- `synthetic` remains data-only.
- `controlled_local` can contact only the built-in internal fixture using its fixed bounded GET
  paths.
- `authorized_architecture` remains governance-only and cannot be dispatched.
- `authorized_config` is limited to one `GET /` over HTTPS on port 443 for the exact hostname in
  the target, approved authorization, and pinned scope. The authorization must be current,
  ownership-verified by an independent Admin, and include evidence metadata and purpose. The worker
  revalidates the scope, hostname, authorization, expiry, and run approval immediately before the
  request.

The authorized HTTPS adapter rejects redirects, IP-literal hostnames, and non-public DNS results;
it pins the connection to a validated public address, limits time and response size, and persists
only sanitized status, certificate, header, and cookie-attribute observations. It does not crawl,
authenticate, submit forms, change state, or assess undocumented API endpoints. Configuration
observations and potential concerns are informational and do not establish exploitability.

The default Docker Compose worker stays on the internal-only network and cannot reach external
targets. External requests were not performed during this implementation. See the
[authorized HTTPS configuration guide](../guides/authorized-https-configuration.md) before any
deployment-specific egress review.
