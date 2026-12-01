# Phase 2 Frontend Governance UI

Implemented in **Phase 2 — Milestone 5**.

## Implemented Pages & Components

- **Targets Registry (`/targets` — `TargetsPage.tsx`, `TargetFormModal.tsx`):**
  - Paginated, searchable, filterable (`status`, `target_type`) table of isolated lab targets.
  - Explicitly labeled as an authorization-managed metadata registry (zero network probes).
  - Zod-validated Create/Edit modal and confirmation dialogs for `Activate`, `Deactivate`, and `Archive`.
- **Target Details, Scope Policies & Simulator (`/targets/:id` — `TargetDetailPage.tsx`, `ScopePolicySection.tsx`, `ScopePolicyFormModal.tsx`, `ScopeSimulatorCard.tsx`):**
  - Displays target metadata, authorization status, active scope summary, and versioned policy history.
  - Enforces immutability of approved, revoked, and expired policies in the UI (directing operators to draft a new version).
  - Admin-only `Approve & Activate` / `Reject` actions; `Revoke` (mandatory reason >= 5 chars) and `Disable` for `admin`/`analyst`.
  - **Scope Governance Simulator:** Clearly labeled `SIMULATION ONLY — NO NETWORK REQUESTS`, evaluating inert metadata via `POST /api/v1/targets/{id}/scope-evaluate`.
- **Audit Logs (`/audit-logs` — `AuditLogsPage.tsx`):**
  - Read-only, paginated, filterable (`event_type`, `resource_type`, `outcome`, `actor_id`) viewer with a safe JSON metadata inspection modal.

## Frontend RBAC Behavior (Usability Only — Backend Enforced)

- `admin`: Full target, draft policy, admin review/approval, revocation, simulation, and audit log UI.
- `analyst`: Target, draft policy, revocation, simulation, and audit log UI; sees `"Admin approval required"` on pending drafts.
- `viewer`: Read-only target and policy views; mutation controls hidden; `/audit-logs` displays a `403` restricted notice.
- All permissions remain authoritatively enforced by the FastAPI backend.

## Known Limitations

- Target registry URLs and simulated scope evaluations remain metadata-only until Phase 3 reconnaissance and worker orchestration are implemented.
