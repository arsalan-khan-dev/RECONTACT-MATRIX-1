# Phase 2 Governance REST API (`/api/v1`)

All endpoints require Bearer JWT authentication and enforce backend RBAC. Target and scope policy endpoints operate strictly on metadata and simulated policy evaluation—zero network requests are performed.

## Targets
- `GET /api/v1/targets` (`admin`, `analyst`, `viewer`) — Paginated list with `status`, `target_type`, `search` filters.
- `POST /api/v1/targets` (`admin`, `analyst`) — Register draft target.
- `GET /api/v1/targets/{target_id}` (`admin`, `analyst`, `viewer`) — Target details + active scope policy summary.
- `PATCH /api/v1/targets/{target_id}` (`admin`, `analyst`) — Update target metadata.
- `POST /api/v1/targets/{target_id}/activate` (`admin`, `analyst`) — Requires `authorization_confirmed=True`.
- `POST /api/v1/targets/{target_id}/deactivate` (`admin`, `analyst`) — Deactivate active target.
- `POST /api/v1/targets/{target_id}/archive` (`admin`, `analyst`) — Archive draft/inactive target.
- `POST /api/v1/targets/{target_id}/scope-evaluate` (`admin`, `analyst`) — Pure simulated scope governance check (`is_simulation: true`).

## Scope Policies
- `GET /api/v1/targets/{target_id}/scope-policies` (`admin`, `analyst`, `viewer`) — List versions (`version DESC`).
- `POST /api/v1/targets/{target_id}/scope-policies` (`admin`, `analyst`) — Create new draft version.
- `GET /api/v1/scope-policies/{policy_id}` (`admin`, `analyst`, `viewer`) — Retrieve policy details.
- `PATCH /api/v1/scope-policies/{policy_id}` (`admin`, `analyst`) — Update draft policy only.
- `POST /api/v1/scope-policies/{policy_id}/review` (`admin` **only**) — Approve (optionally activate) or reject draft.
- `POST /api/v1/scope-policies/{policy_id}/revoke` (`admin`, `analyst`) — Revoke authorization & disable.
- `POST /api/v1/scope-policies/{policy_id}/disable` (`admin`, `analyst`) — Disable active policy.

## Audit Logs
- `GET /api/v1/audit-logs` (`admin`, `analyst` **only**; `403` for `viewer`) — Read-only filtered, paginated audit log retrieval.
