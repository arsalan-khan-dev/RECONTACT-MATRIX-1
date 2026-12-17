# ReconTact Matrix - Multi-Tenant Implementation Report

**Report date:** 2026-12-12
**Scope:** Workspace architecture, resource isolation, migration preparation, and safe verification.

## 1. Previous architecture weaknesses

The original implementation had:

- No workspace or membership ownership model used by operational resources.
- Global role checks based on `User.role`.
- Global UUID repository lookups.
- Unscoped lists, aggregates, reports, audit logs, credentials, and background dispatches.
- JWT claims with no workspace membership or session auth-version information.
- Nullable or absent workspace ownership on tenant-owned records.

A previous independent security review identified:

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🔴 CRITICAL | `backend/app/repositories/target_repository.py`, assessment/finding/repositories | Repository-wide | Core resources had no tenant boundary or workspace predicates | 9/10 |
| 2 | 🟠 HIGH | `backend/app/api/v1/reports.py`, `backend/app/api/v1/assessment_history.py` | Route-wide | Report and snapshot IDs were not resolved through workspace ownership | 9/10 |
| 3 | 🟠 HIGH | `backend/app/api/v1/target_credentials.py`, `backend/app/services/target_credential_vault.py` | Route/service-wide | Credential administration used platform role instead of workspace membership | 9/10 |
| 4 | 🟠 HIGH | `backend/app/api/v1/assessment_runs.py`, `backend/app/workers/outbox_dispatcher.py` | Route/worker-wide | Assessment runs and dispatch payloads had no workspace context | 9/10 |
| 5 | 🟠 HIGH | `backend/app/api/v1/security_intelligence.py`, `backend/app/services/security_intelligence_service.py` | Route/service-wide | Gemini source records were loaded without workspace authorization | 9/10 |
| 6 | 🟡 MEDIUM | `backend/app/api/v1/audit_logs.py`, `backend/app/repositories/dashboard_repository.py` | Route/repository-wide | Audit and dashboard queries could aggregate global tenant data | 8/10 |

## 2. New workspace architecture

The implementation adds:

- `Workspace`
- `WorkspaceMembership`
- `WorkspaceStatus`
- `WorkspaceMembershipStatus`
- Workspace-scoped membership roles using the existing `admin`, `analyst`, and `viewer` roles
- `X-Workspace-ID` active-context resolution
- `get_active_workspace`
- `require_workspace_roles`
- Workspace list/create/membership APIs
- Frontend active-workspace storage and workspace selector
- JWT `auth_version` for invalidating stale sessions after account/security changes

Workspace membership remains the backend authority. Frontend selection only sends an identifier and is not authorization.

## 3. Resource ownership matrix

| Resource | Safe ownership strategy | Current implementation state |
|---|---|---|
| Workspaces/memberships | Direct workspace membership | Implemented model, repository, APIs, and migration |
| Targets | Direct `workspace_id` on target; all child targets inherit it | Model/repository/service and target API partially wired |
| Scope policies | Inherit target workspace and validate target/policy match | Model/repository partially wired |
| Assessments | Direct `workspace_id`; must match target and scope policy | Model/repository/service and API partially wired |
| Assessment runs | Inherit assessment workspace | Migration/model field; route/service isolation incomplete |
| Run approvals/events/dispatch | Inherit run/assessment workspace | Migration column; queued-context propagation incomplete |
| Findings | Direct workspace field plus assessment/target consistency | Model/repository/service and API partially wired |
| Evidence | Direct workspace field; must match finding workspace | Model/repository/service partially wired |
| Assets/inventories | Inherit target/asset workspace | Migration-only; route/repository isolation incomplete |
| Security intelligence/authorizations | Inherit assessment/finding workspace | Migration-only; Gemini route isolation incomplete |
| Snapshots/comparisons | Inherit assessment workspace; require both comparison sides to match | Migration-only; route/repository isolation incomplete |
| Reports/artifacts | Inherit assessment/snapshot workspace | Migration-only; download/detail isolation incomplete |
| Audit logs | Set at write time or derive from unambiguous resource context | Model/repository field and workspace-dependent list support partial |
| Credentials | Inherit target workspace and bind encryption context to target/workspace | Migration-only; route/admin isolation incomplete |
| Users | Global identity; workspace membership is separate | User auth version and membership model implemented |

## 4. Files changed

Backend:

- `backend/app/models/workspace.py`
- `backend/app/models/user.py`
- `backend/app/models/target.py`
- `backend/app/models/scope_policy.py`
- `backend/app/models/assessment.py`
- `backend/app/models/assessment_run.py`
- `backend/app/models/finding.py`
- `backend/app/models/finding_evidence.py`
- `backend/app/models/audit_log.py`
- `backend/app/models/reporting.py`
- `backend/app/models/assessment_history.py`
- `backend/app/models/target_credential.py`
- `backend/app/models/__init__.py`
- `backend/app/repositories/workspace_repository.py`
- `backend/app/repositories/target_repository.py`
- `backend/app/repositories/assessment_repository.py`
- `backend/app/repositories/finding_repository.py`
- `backend/app/repositories/evidence_repository.py`
- `backend/app/repositories/scope_policy_repository.py`
- `backend/app/repositories/audit_log_repository.py`
- `backend/app/schemas/workspace.py`
- `backend/app/api/deps.py`
- `backend/app/api/v1/workspaces.py`
- `backend/app/api/v1/router.py`
- `backend/app/api/v1/targets.py`
- `backend/app/api/v1/assessments.py`
- `backend/app/api/v1/findings.py`
- `backend/app/services/target_service.py`
- `backend/app/services/assessment_service.py`
- `backend/app/services/finding_service.py`
- `backend/app/services/evidence_service.py`
- `backend/app/services/scope_governance_service.py`
- `backend/app/core/security.py`
- `backend/app/services/auth_service.py`
- `backend/tests/test_workspace_isolation.py`

Migration:

- `backend/alembic/versions/20261211_0014_workspace_isolation.py`
- Repaired historical merge revision `backend/alembic/versions/20261210_0013_merge_20261210_heads.py`

Frontend:

- `frontend/src/lib/apiClient.ts`
- `frontend/src/features/auth/AuthContext.tsx`
- `frontend/src/app/Header.tsx`
- `frontend/src/features/settings/SettingsPage.tsx`
- `frontend/src/types/api.ts`

Documentation:

- `docs/MULTI_TENANT_IMPLEMENTATION_REPORT.md`

## 5. Migration details

Migration `0014_workspace_isolation`:

- Creates `workspaces`.
- Creates `workspace_memberships`.
- Adds nullable `workspace_id` columns to 28 tenant-related tables.
- Adds one FK and one index for every tenant-owned table.
- Adds `auth_version` to `users`.
- Does not assign legacy records.
- Leaves legacy `workspace_id` values `NULL`.
- Does not create arbitrary workspaces or memberships.

The migration is intentionally fail-safe: legacy records remain preserved but are excluded from normal workspace-scoped access until an explicit, reviewed ownership-assignment process assigns them.

Downgrade:

- Removes tenant columns and workspace tables.
- Discards workspace associations made after upgrade.
- Drops `auth_version`.
- PostgreSQL enum types are removed.
- Downgrade is therefore destructive after tenant assignments exist.

Migration status:

- Alembic head: `0014_workspace_isolation`
- Offline SQL generation: passed
- No migration was applied
- No database was connected

## 6. Repository isolation coverage

Implemented or fail-safe:

- Workspace membership lookup.
- Target list/detail/name lookup and scope-governance target/policy lookup.
- Assessment list/detail/create and target/policy validation.
- Finding list/detail/create workspace predicates.
- Evidence detail workspace predicate.
- Scope policy detail and target-active lookup predicates.
- Audit repository optional workspace predicate.

Incomplete and not represented as verified:

- Assessment run repository and route isolation.
- Report, snapshot, and comparison repository isolation.
- Credential vault route isolation.
- Asset, OpenAPI, protocol inventory, and dashboard isolation.
- Security-intelligence and Gemini route isolation.
- Run dispatch, outbox, worker payload, and event isolation.
- Composite database constraints ensuring parent/child workspace equality.
- Non-null tenant constraints after legacy assignment.

## 7. Authorization test results

Mocked workspace tests passed:

- Missing workspace context rejected.
- Invalid workspace UUID rejected.
- Removed membership rejected.
- Active workspace membership preserves the workspace role.

Safe backend suite:

- **209 tests collected**
- **152 passed**
- **57 skipped**
- 4 workspace isolation tests passed

The 57 skipped tests require the isolated PostgreSQL acceptance database and were not run or redirected.

PostgreSQL-backed cross-workspace tests remain blocked.

## 8. Frontend integration

Implemented:

- Workspace API types and API-client methods.
- `X-Workspace-ID` header for authenticated API requests.
- Active workspace stored locally.
- Workspace selector in the header.
- Workspace status and creation UI in Settings.
- Membership removal/expiry currently relies on backend 401/403 responses.
- Logout clears active workspace state.

The frontend is not considered authorization evidence. Backend membership and resource predicates remain authoritative.

## 9. Background tasks and Gemini

Workspace context is not yet complete in:

- Celery dispatch payloads.
- Outbox records.
- Worker task inputs.
- Report artifact storage.
- Gemini source-data assembly.

Gemini itself remains advisory-only and has no scope/approval/workspace-management tools.

No live Gemini call or live database-backed job was run.

## 10. Remaining security limitations

The following must not be reported as fixed:

- Most operational routes still use global or mixed authorization dependencies.
- The migration's nullable columns do not enforce complete tenant consistency.
- There are no composite FK constraints between parent and child workspaces.
- Legacy record ownership is unresolved.
- Reports, snapshots, comparisons, credentials, runs, audit data, dashboards, inventories, and intelligence routes require route-by-route isolation.
- Worker and Gemini payload workspace propagation is incomplete.
- Cross-workspace PostgreSQL tests are blocked.

## 11. Backend/frontend verification

- Backend Python compile: passed.
- Backend suite: 152 passed, 57 skipped.
- Ruff: passed.
- Frontend: 54 tests passed across 16 files.
- Frontend TypeScript: passed.
- Production build: previously passed after the workspace changes; the final workspace run did not alter application build structure.
- Docker: not started.
- PostgreSQL: not connected.
- No migration was applied.

## 12. PostgreSQL verification blockers

`TEST_DATABASE_URL` and a verified isolated acceptance database are unavailable. The regular development database was not used.

The required database name remains `rtm_acceptance_20261207_2147`.

PostgreSQL acceptance tests, live migration application, legacy assignment validation, composite constraints, and cross-tenant integration tests remain blocked.

## 13. Reproduction commands

```powershell
# Safe backend suite
cd backend
$env:APP_ENV="test"
$env:JWT_SECRET_KEY="test-only-signing-key-that-is-over-32-characters-long"
$env:DATABASE_URL="postgresql+psycopg://recontact_app:test@127.0.0.1:5432/rtm_acceptance_20261207_2147"
$env:QUEUE_REQUIRE_REDIS="false"
Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check app tests

# Offline migration graph/SQL only
.\.venv\Scripts\python.exe -m alembic heads
$env:DATABASE_URL="postgresql+psycopg://nobody:nopassword@127.0.0.1:5432/rtm_acceptance_20261207_2147"
.\.venv\Scripts\python.exe -m alembic upgrade --sql head

# Frontend
cd ../frontend
cmd /c "npm test -- --pool=threads --maxWorkers=1"
cmd /c "npm run lint"
cmd /c "npm run build"

git --no-pager diff --check
```

## 14. Updated seven-module compliance

| Module | Updated status |
|---|---|
| Target/scope management | Workspace model and core target/assessment/finding API context partially implemented; live isolation unverified |
| Reconnaissance/inventory | Partial; workspace ownership not complete across inventory repositories/routes |
| Web security testing | Safe fixture/config/adapters only; workspace propagation incomplete for queued execution |
| API security testing | Partial inventory metadata; no live credential replay or protected-operation testing |
| Gemini/security intelligence | Gemini remains advisory; workspace source authorization incomplete |
| Human approval/controlled testing | Governance implemented; workspace run/approval/dispatch isolation incomplete |
| Findings/reporting | Findings partially scoped; reports/snapshots/comparisons/exports require full tenant isolation |

## Final status

**PARTIAL IMPLEMENTATION — cross-workspace isolation is not complete.**

The workspace foundation, migration, core target/assessment/finding predicates, frontend context, and mocked tests are implemented. The remaining report/run/credential/inventory/intelligence/worker isolation work requires a verified isolated PostgreSQL environment and is not claimed complete from mocked tests alone.
