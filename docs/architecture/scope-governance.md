# Target Management & Scope Governance Architecture

Implemented in **Phase 2 — Milestone 3**.

> **Important Governance Notice:** Registering a target or approving a scope policy in Phase 2 **does not** initiate, authorize, or enable network scanning, crawling, or automated target interaction. All Phase 2 URLs and path rules are metadata only, and `ScopeGovernanceService` operates exclusively on internal policy state and inert simulated metadata.

## 1. Target Lifecycle (`TargetService`)

- **`draft`** (initial) → **`active`** (requires `authorization_confirmed=True`)
- **`active`** ↔ **`inactive`**
- **`draft` / `inactive`** → **`archived`** (terminal, read-only)
- Case-insensitive name uniqueness enforced at both service and PostgreSQL (`uq_targets_name_lower`) layers.

## 2. Scope Policy Lifecycle (`ScopePolicyService`)

- Every new policy version starts in `authorization_status="pending_review"` and `policy_status="draft"`.
- Only `draft` + `pending_review` policies can be edited via `PATCH /scope-policies/{id}`.
- **Separation of Duties:** Only `admin` can review (`approve` or `reject`) a policy. Approving with `activate=True` atomically disables any previously active policy for the same target.
- **Revocation:** `admin` or `analyst` can revoke a policy with a mandatory reason (`authorization_status="revoked"`, `policy_status="disabled"`). Revoked policies can never be re-approved or reactivated; a new version must be drafted.

## 3. Centralized Scope Governance (`ScopeGovernanceService`)

Fail-closed, zero-network evaluator (`evaluate_simulated`) checking in order:
1. Syntactic URL canonicalization (`http`/`https` only, `posixpath.normpath` traversal normalization).
2. Unconditional infrastructure denylist (`localhost`, `postgres`, `redis`, `backend`, `frontend`, `zap`, `127.0.0.1`, `::1`, `169.254.169.254`, loopback/link-local IPs).
3. Target existence, `status == active`, and `authorization_confirmed == True`.
4. Active policy existence, `authorization_status == approved`, `policy_status == active`, and `expires_at > now(UTC)`.
5. Lab identifier allowlist match.
6. **Deny-wins** path evaluation (`excluded_paths` evaluated before `allowed_path_prefixes`).
7. Every simulated decision (`ALLOW_IN_SCOPE` / `DENY_*`) is persisted to `audit_logs` with `is_simulation=True`.
