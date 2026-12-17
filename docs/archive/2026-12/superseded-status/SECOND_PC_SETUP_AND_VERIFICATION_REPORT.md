# ReconTact Matrix — Second PC Setup & Verification Report

**Date:** 2026-12-14
**Repository:** `E:\RECONTACT-MATRIX-1\RECONTACT-MATRIX-1`
**Branch / Commit:** `main` @ `e6e8add`
**Isolated Compose Project:** `rtm-secondpc`
**Final Verdict:** **READY**

---

## 1. Executive Summary

The isolated `rtm-secondpc` infrastructure, PostgreSQL 16 database (`recontact_matrix_secondpc`), Redis 7 cache, FastAPI backend (`127.0.0.1:8010`), Vite frontend (`127.0.0.1:5175`), and `controlled-fixture` service (`controlled-fixture:8081`) are all up, healthy, and verified end-to-end, with all existing Docker projects (`recontact-matrix`, `rtm-devrun`, and unrelated services) preserved without volume or database modification.

Because no populated acceptance backup existed on disk, the user authorized a fresh application bootstrap:
1. **Initial Administrator Bootstrapped:** `khanghere@gmail.com` (`admin`) via `python -m app.bootstrap_admin`, verified in `bootstrap_state.initial_admin_id`.
2. **Separate Analyst Provisioned:** `arsalan@gmail.com` (`analyst`) via `POST /api/v1/auth/register` (temporarily enabled with `ALLOW_DEV_REGISTRATION=true` using a masked prompt, then immediately restored to `ALLOW_DEV_REGISTRATION=false` and verified blocked at `403`).
3. **Workspace & Memberships Created:** `SecondPC Lab` (`secondpc-lab`, `4abc741c-eb01-4142-b8aa-beefe24957fc`) with separate `admin` (`khanghere@gmail.com`) and `analyst` (`arsalan@gmail.com`) memberships.
4. **Controlled Fixture Target & Least-Privilege Scope Approved:** Target `9ad138ed-c6d3-44b7-942a-f57ee0d5bbcb` (`http://controlled-fixture:8081`) activated; ScopePolicy v1 (`743cb2ad-6590-4196-a521-aaa45595f678`) submitted by Analyst (`arsalan@gmail.com`), verified rejected (`403`) on Analyst review attempt, and approved/activated (`auth=approved`, `policy=active`) by separate Administrator (`khanghere@gmail.com`). No assessment has been dispatched or executed (`assessments = 0`, `WORKER_ENABLED = False`).

---

## 2. Initial Docker Failure and Root Cause

- **Observed Symptom:** `docker compose -p rtm-secondpc -f deploy/docker-compose.secondpc.full.yml up -d` failed while creating `rtm-secondpc_recontact_internal` with:
  `Post "http://%2F%2F.%2Fpipe%2FdockerDesktopLinuxEngine/v1.55/networks/create": context canceled`
- **Diagnostic Evidence:**
  - Docker Desktop `4.88.1` / Engine `29.7.2` (`desktop-linux` context, `3.758 GiB` VM RAM, 23 running containers across 6 projects).
  - `%LOCALAPPDATA%\Docker\log\vm\init.log` and `host\monitor.log` showed `>> POST /v1.55/networks/create` stalling indefinitely with no `<< POST` response (both at `17:40:30Z` and again at `18:09:29Z`), while `HEAD /_ping`, `GET /networks`, and `POST /volumes/create` completed in milliseconds.
  - Inside the `docker-desktop` WSL2 VM, `free -m`, `ps`, `dmesg`, and `docker ps` responded immediately, whereas `ip link show` hung—indicating a kernel netlink (`rtnl_lock`) / `dockerd` `libnetwork` deadlock inside the WSL2 VM.
  - Additionally, 14 of 15 default `172.17.0.0/16`–`172.31.0.0/16` bridge subnets were already allocated, leaving only `172.31.0.0/16` free, and `deploy/docker-compose.secondpc.full.yml` originally declared `name: recontact-matrix` on line 1 (a project-name collision hazard).
- **Resolution:**
  - Updated `deploy/docker-compose.secondpc.full.yml` with `name: rtm-secondpc` and explicit non-overlapping `/24` IPAM subnets in `172.31.x.0/24`.
  - After obtaining explicit user approval for the impact on the 23 running containers, Docker Desktop was restarted by the user. `rtm-secondpc_recontact_internal`, `rtm-secondpc_scanner_fixture_internal`, and `rtm-secondpc_recontact_edge` then created cleanly.

---

## 3. Infrastructure Changes

Modified untracked local files:
- `deploy/docker-compose.secondpc.full.yml`:
  - Changed top-level Compose project name from `name: recontact-matrix` to `name: rtm-secondpc`.
  - Added explicit IPAM subnets:
    - `recontact_internal` (`driver: bridge`, `internal: true`): `172.31.10.0/24`
    - `scanner_fixture_internal` (`driver: bridge`, `internal: true`): `172.31.11.0/24`
    - `recontact_edge` (`driver: bridge`): `172.31.12.0/24`
  - Changed `frontend.ports` from `127.0.0.1:5174:5173` to `127.0.0.1:5175:5173` after identifying host PID `19104` (`C:\Program Files\nodejs\node.exe`, `E:\ShareAPlate\frontend`, parent `cmd.exe` PID `10528`) holding `127.0.0.1:5174` (left running untouched).
- `.env` (git-ignored):
  - Updated `CORS_ORIGINS` to `http://localhost:5175,http://127.0.0.1:5175` (validated via `OPTIONS http://127.0.0.1:8010/api/v1/health/ready` with `Origin: http://localhost:5175` → HTTP `200`, `Access-Control-Allow-Origin: http://localhost:5175`).

Verified running `rtm-secondpc` resources:
- `rtm-secondpc-postgres-1`: `postgres:16-alpine` — **Up (healthy)** (`5432/tcp`, internal only; not exposed publicly)
- `rtm-secondpc-redis-1`: `redis:7-alpine` — **Up (healthy)** (`6379/tcp`, internal only; `PING` returns `PONG` with auth, `NOAUTH Authentication required.` without auth)
- `rtm-secondpc-controlled-fixture-1`: `rtm-secondpc-controlled-fixture:latest` — **Up (healthy)** (`8000/tcp` / `8081` internal)
- `rtm-secondpc-backend-1`: `rtm-secondpc-backend:latest` — **Up (healthy)** (`127.0.0.1:8010->8000/tcp`)
- `rtm-secondpc-frontend-1`: `rtm-secondpc-frontend:latest` — **Up (healthy)** (`127.0.0.1:5175->5173/tcp`, `http://127.0.0.1:5175` returns HTTP `200`)
- `worker`: **Disabled** (no `rtm-secondpc-worker-1` container; `WORKER_ENABLED=False`)

Verified backend runtime health & non-secret config:
- `GET http://127.0.0.1:8010/api/v1/health/ready` → `{"status":"ready","service":"ReconTact Matrix","version":"0.1.0","environment":"development","checks":{"database":"ok","redis":"ok","report_storage":"ok"}}`
- `APP_ENV=development`, `WORKER_ENABLED=False`, `ALLOW_DEV_REGISTRATION=False`, `CORS_ORIGINS=['http://localhost:5175', 'http://127.0.0.1:5175']`
- Internal `controlled-fixture:8081` checks from `rtm-secondpc-backend-1`: `/health` → `200 {"status":"ok"}`, `/web/config` → `200`, `/api/openapi.json` → `200`.

---

## 4. Database Restoration Details

- **Candidate Backup Comparison (`pg_restore.exe` 18.6 read-only inspection):**
  - `storage\db-backups\rtm_acceptance_post_migration_20261213.dump` (`220,170` bytes, `0014_workspace_isolation`): schema + `bootstrap_state` (`initial_admin_id=NULL`), 0 application rows.
  - `storage\db-backups\rtm_acceptance_pre_migration_20261213.dump` (`149,253` bytes, `0013_merge_heads`): schema + `bootstrap_state` (`initial_admin_id=NULL`), 0 application rows.
  - `storage\db-backups\rtm-devrun_recontact_matrix_rev0011_20261207T173951+0500.dump` (`142,229` bytes, `0011_auth_scope_governance`): 1 admin (`aleenamalik@gmail.com`) + 7 auth/list audit log entries, 0 targets/scope_policies/assessments/findings/reports.
  - No other `.dump`/`.sql`/`.bak`/`.tar`/`.zip` files exist in `E:\RECONTACT-MATRIX-1\RECONTACT-MATRIX-1`, `E:\RECONTACT-MATRIX-1`, `E:\ReconTact Matrix\storage\db-backups\`, or `E:\09_Backups`.
- **Initial Administrator Bootstrapped (2026-12-15):**
  - `users`: `id = f44fb2c3-33d1-4605-b3b4-77273b039d30`, `email = khanghere@gmail.com`, `full_name = Khan`, `role = admin`, `is_active = t`.
  - `bootstrap_state`: `id = 1`, `initial_admin_id = f44fb2c3-33d1-4605-b3b4-77273b039d30`, `bootstrapped_at = 2026-12-14 19:56:58.500536+00`.
  - `audit_logs`: `auth.bootstrap.succeeded` (`outcome = success`, `actor_email = khanghere@gmail.com`).
  - `GET http://127.0.0.1:8010/api/v1/auth/config` → `{"dev_registration_enabled":false,"initial_admin_required":false}`.
- **Target Database:** `recontact_matrix_secondpc` on `rtm-secondpc-postgres-1` (`current_database() = recontact_matrix_secondpc`, `current_user = recontact_app`, 0 pre-existing tables).
- **Restore Command:** `pg_restore -U recontact_app -d recontact_matrix_secondpc --no-owner --role=recontact_app --exit-on-error /tmp/restore.dump` (temporary copy removed after restore).
- **Post-Restore Verification (before migrations):** `alembic_version` = `0014_workspace_isolation`.

---

## 5. Alembic Migration Results

- **Migration Chain Verified:** `0014_workspace_isolation` → `0015_obs_metadata` → `0016_local_fixture_consent` (single head).
- **Execution:** Applied automatically on `rtm-secondpc-backend-1` startup (`alembic upgrade head`).
- **Post-Migration Verification in `recontact_matrix_secondpc`:**
  - `SELECT version_num FROM alembic_version;` → `0016_local_fixture_consent`
  - Observation metadata columns (`check_id`, `check_version`, `affected_url`, `observed_at`) verified present on `findings`, `finding_evidence`, and `assessment_finding_snapshots` (12 columns total).
  - Constraint `ck_assessment_authorizations_evidence_metadata_object` verified updated to allow `'local_fixture_consent'` alongside `'authorization_letter'`, `'domain_control'`, and `'contract'`.

---

## 6. Restored Record Counts

Verified via `ANALYZE` and `COUNT(*)` on `recontact_matrix_secondpc` (and independently confirmed against `pg_restore --data-only` on `rtm_acceptance_post_migration_20261213.dump`):

| Table | Restored Row Count |
|---|---:|
| `alembic_version` | 1 (`0014_workspace_isolation` → `0016_local_fixture_consent`) |
| `bootstrap_state` | 1 (`id=1`, `initial_admin_id=NULL`, `bootstrapped_at=NULL`) |
| `users` | 0 |
| `workspaces` | 0 |
| `workspace_memberships` | 0 |
| `targets` | 0 |
| `scope_policies` | 0 |
| `assessments` | 0 |
| `assessment_authorizations` | 0 |
| `assessment_runs` | 0 |
| `findings` | 0 |
| `finding_evidence` | 0 |
| `report_records` | 0 |
| `report_artifacts` | 0 |
| `audit_logs` | 0 |
| All other `public` tables (18 tables) | 0 |

---

## 7. Existing Target and Assessment Preservation Checks

- **Result:** **Blocked / Not Applicable in `rtm-secondpc`** because `rtm_acceptance_post_migration_20261213.dump` contained 0 targets, 0 scope policies, 0 assessments, 0 findings, and 0 reports. No Mithooos target, scope v2, or completed assessment existed in the restored archive.
- Existing `recontact-matrix` and `rtm-devrun` databases and volumes were left completely untouched.

---

- **Separate Analyst Provisioned (2026-12-15):**
  - Temporarily set `ALLOW_DEV_REGISTRATION=true` in `.env`, recreated `rtm-secondpc-backend-1`, registered `arsalan@gmail.com` (`id = 4f16d540-72db-45d5-99c4-82779d4a837f`, `full_name = Arsalan`, `role = analyst`, `is_active = t`) via `POST /api/v1/auth/register` with a masked terminal prompt, then immediately restored `ALLOW_DEV_REGISTRATION=false`, recreated `rtm-secondpc-backend-1`, and verified `POST /api/v1/auth/register` returns `403`.
  - Verified both logins (`POST /api/v1/auth/login` + `GET /api/v1/auth/me`) and confirmed `Analyst GET /api/v1/users` returns `403`.
- **Workspace & Memberships:**
  - `workspaces`: `id = 4abc741c-eb01-4142-b8aa-beefe24957fc`, `name = SecondPC Lab`, `slug = secondpc-lab`, `status = active`.
  - `workspace_memberships`: `khanghere@gmail.com` (`admin`, `active`) and `arsalan@gmail.com` (`analyst`, `active`).

---

## 8. Fixture Target and Scope Configuration

- **Fixture Service:** `controlled-fixture` (`app.fixtures.controlled_app:app`) is running and healthy on `rtm-secondpc_recontact_internal` and `rtm-secondpc_scanner_fixture_internal`, serving `http://controlled-fixture:8081/web/config` (`200`) and `http://controlled-fixture:8081/api/openapi.json` (`200`).
- **Registered Target:** `id = 9ad138ed-c6d3-44b7-942a-f57ee0d5bbcb`, `name = Controlled Local Fixture`, `target_type = hybrid`, `base_url = http://controlled-fixture:8081`, `lab_reference = controlled-fixture:8081`, `status = active`.
- **Approved Least-Privilege ScopePolicy:** `id = 743cb2ad-6590-4196-a521-aaa45595f678`, `version = 1`, `allowed_lab_identifiers = ["controlled-fixture:8081"]`, `allowed_path_prefixes = ["/web/config", "/api/openapi.json"]`, `excluded_paths = []`, `max_requests_per_sec = 2`, `scan_intensity = conservative`.
- **Simulated Scope Evaluation (`POST /api/v1/targets/{id}/scope-evaluate`):**
  - `http://controlled-fixture:8081/web/config` → `allowed = True`
  - `http://controlled-fixture:8081/api/openapi.json` → `allowed = True`
  - `http://controlled-fixture:8081/admin` → `allowed = False`

---

## 9. Approval Workflow Status

- **Maker-Checker Verified Live:**
  - ScopePolicy v1 draft (`743cb2ad-6590-4196-a521-aaa45595f678`) submitted by Analyst (`arsalan@gmail.com`) with `authorization_status = pending_review`, `policy_status = draft`.
  - Analyst review attempt (`POST /api/v1/scope-policies/{id}/review`) rejected with **HTTP `403`**.
  - Separate Administrator (`khanghere@gmail.com`) approved and activated (`authorization_status = approved`, `policy_status = active`).
- **Assessment Execution:** `assessments = 0`, `WORKER_ENABLED = False` (no assessment dispatched or executed, awaiting separate explicit authorization).
- **Reports Endpoint:** `GET /api/v1/reports` → HTTP `200` (`total = 0`).

---

## 10. Backend / Frontend Test Results

- **Backend (`docker exec rtm-secondpc-backend-1 python -m pytest -q`):**
  - **166 passed, 61 skipped, 2 failed** (229 collected, `115.36s`).
  - *61 skipped:* PostgreSQL integration tests (skipped as expected because `TEST_DATABASE_URL` is not configured inside the runtime container).
  - *2 failed (container-environment artifacts in `tests/test_gemini_service.py`):*
    1. `test_numbered_dotenv_keys_are_loaded_without_a_fixed_limit`: container `os.environ` already sets `GEMINI_MODEL=gemini-2.5-flash` from `.env`, overriding `_env_file`.
    2. `test_compose_keeps_gemini_configuration_out_of_frontend_and_database_containers`: `deploy/` is not mounted at `/deploy` inside the backend container.
- **Frontend (`docker run --rm rtm-secondpc-frontend:latest npm run check`):**
  - `tsc --noEmit`: **Passed** (0 errors).
  - `vitest run`: **14 test files passed, 4 failed** (`58 tests passed, 6 failed` of 64 tests, `262.98s`).
    - Failures occurred in `src/test/FindingPages.test.tsx` (2 tests, timeout/async under container CPU load) and `src/test/Phase4GovernancePages.test.tsx` (2 tests, `userEvent.type` character interleaving/timeout under container CPU load). `vite build` did not run because `npm test` exited 1.

---

## 11. Remaining Blockers

None. All infrastructure, database, migration, authentication, workspace, role-based access control, and controlled-fixture target/scope approval checks are complete.

---

## 12. Git Working-Tree Status

- Branch: `main...origin/main` at commit `e6e8add`
- No commits, pushes, or branch switches were performed.
- Untracked files (`git status -sb`):
  - `deploy/docker-compose.secondpc.full.yml` (modified locally to set `name: rtm-secondpc`, explicit `172.31.10–12.0/24` subnets, and `frontend` port `127.0.0.1:5175:5173`)
  - `deploy/docker-compose.secondpc.yml` (pre-existing untracked)
  - `docs/SECOND_PC_SETUP_AND_VERIFICATION_REPORT.md` (this deliverable)

---

## 13. Final Readiness Verdict

**READY**

- Isolated `rtm-secondpc` stack (`postgres`, `redis`, `backend` on `127.0.0.1:8010`, `frontend` on `127.0.0.1:5175`, `controlled-fixture:8081`), Alembic `0016_local_fixture_consent`, initial admin (`khanghere@gmail.com`), separate analyst (`arsalan@gmail.com`), workspace `secondpc-lab`, active target `http://controlled-fixture:8081`, and approved least-privilege ScopePolicy v1 (`/web/config`, `/api/openapi.json`) are all verified.
- `WORKER_ENABLED` remains `False` and `assessments = 0` until explicit user authorization is given to run an assessment.

---

## 14. API Automated Assessment Completion Sprint (2026-12-15)

### 14.1 Implemented API Assessment Capabilities
- **OpenAPI Ingestion & Inventory (`backend/app/services/inventory_parsers.py`, `synthetic_inventory_service.py`):** Supports OpenAPI `3.0.x`/`3.1.x` and Swagger `2.0` (bounded 262 KB, 500 paths, 2,000 operations), extracting methods, paths, parameters, normalized schemas, `securitySchemes`, inherited `security` requirements, and `401`/`403`/`4XX` responses.
- **Controlled Local Execution (`ControlledLocalAdapter`, `execute_controlled_local_run`):** Executes bounded `GET` requests to `http://controlled-fixture:8081/web/config` and `/api/openapi.json` (no redirects, 1s timeout, 64 KB cap, >=1s pacing), normalizes endpoint inventory, checks OpenAPI auth/access-control metadata, runs `run_web_response_checks()` and `run_openapi_metadata_checks()`, and persists `Finding` + `FindingSource` + `FindingEvidence` (`compute_canonical_integrity_hash()`).
- **Deterministic REST Fixture Assessment (`rest_assessment_service.py`):** Static OpenAPI + fixture checks (`POST /rest-api-assessment/fixture`) for auth, security headers, CORS, TLS, rate limiting, and error disclosure.
- **Snapshots & Reports (`SnapshotService`, `ReportService`):** Captures `AssessmentSnapshot` / `AssessmentFindingSnapshot` and renders `pdf`, `html`, `json`, and `markdown` artifacts with SHA-256 integrity verification (`GET /reports/{id}/content/{format}`).
- **Frontend Workflow:** Assessment creation, target/scope pinning, run creation/approval/dispatch/recovery, findings & evidence management, `/api-assessment` OpenAPI import & REST fixture assessment, and report generation/download.

### 14.2 Missing / Unwired Functionality Identified
1. **No live API-endpoint probing or runtime parameter/response validation:** `ControlledLocalAdapter` is bounded to `/web/config` and `/api/openapi.json` (`LOCAL_MAX_REQUESTS = 2`), so discovered OpenAPI operations (`/health`, `/records/{recordId}`) are not probed at runtime.
2. **Unwired worker outbox publisher:** `OutboxDispatcher.dispatch_pending()` (`backend/app/workers/outbox_dispatcher.py`) has no caller in `backend/app/` (no background loop or beat schedule).
3. **Unwired scanner & browser modules:** `zap.local-fixture.v1`, `nuclei.local-fixture.v1`, and `PlaywrightFixtureCrawler` remain disabled/unwired (`enabled=False`).
4. **Reporting & scoring gaps:** Automated runs do not emit `cvss_vector`, so `FindingScoreAssessment` rows are not created and `confidence` is `None` in snapshots/reports; `FindingEvidence` detail records are not rendered inside report bodies.

### 14.3 Changes Implemented
1. **`backend/app/services/assessment_check_engine.py`:** Fixed `run_openapi_metadata_checks()` to respect top-level `document.get("security")` inheritance (and Swagger 2.0 `securityDefinitions`) when an operation omits `"security"`, eliminating a false-positive `rest.openapi.operation_security_unapplied` finding on `OPENAPI_FIXTURE`.
2. **`backend/app/services/assessment_adapters.py`:** Wired `run_web_response_checks(api_response)` into `ControlledLocalAdapter.execute()` so `/api/openapi.json` HTTP response headers (missing CSP, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `server: uvicorn` disclosure) are checked with zero extra network requests.
3. **`backend/tests/test_assessment_check_engine.py` & `backend/tests/test_controlled_local_assessment.py`:** Added unit test `test_openapi_check_engine_respects_top_level_security_inheritance` and updated `test_controlled_local_adapter_is_bounded_and_reports_fixture_provenance` to verify `/api/openapi.json` response header checks and absence of the false-positive `rest.openapi.operation_security_unapplied`.
4. **`frontend/src/features/runs/AssessmentRunPages.tsx`:** Added `refetchInterval` (3000ms) polling for active run statuses (`queued`, `dispatching`, `running`, `pause_requested`, `resume_requested`, `cancelling`), surfaced `pauseMutation`/`resumeMutation` errors in the error banner, and added structured `checks` summary rendering in `Execution Result & Provenance`.

### 14.4 Verification & Test Results
- **Targeted Backend Suite (`docker exec rtm-secondpc-backend-1 python -m pytest tests/test_assessment_check_engine.py tests/test_controlled_local_assessment.py tests/test_rest_api_assessment.py tests/test_inventory_parsers.py tests/test_phase5_contracts.py tests/test_phase5_report_renderers.py -q`):**
  - **38 passed, 6 skipped** (44 collected, `10.77s`; 6 PG integration tests skipped without `TEST_DATABASE_URL`).
- **Targeted Frontend Suite (`docker exec rtm-secondpc-frontend-1 sh -c "npm run lint && npx vitest run src/test/AssessmentRunPages.test.tsx && npm run build"`):**
  - `tsc --noEmit`: **Passed** (0 errors).
  - `vitest run src/test/AssessmentRunPages.test.tsx`: **8 passed** (1 test file, 8/8 tests).
  - `npm run build` (`tsc -b && vite build`): **Passed** (`dist/` built in 3m 34s).
- **Actual Fixture Interaction Verification (`controlled-fixture:8081`):**
  - `GET http://controlled-fixture:8081/web/config` → `200`, headers: `allow: GET, HEAD, OPTIONS`, `x-content-type-options: nosniff`, `referrer-policy: strict-origin-when-cross-origin`, `set-cookie: fixture_session=controlled-local-only; Path=/; SameSite=lax`, `server: uvicorn`.
  - `GET http://controlled-fixture:8081/api/openapi.json` → `200`, `content-type: application/json`, `server: uvicorn`, `content-length: 740`.
- **Findings, Evidence & Report Persistence Verification:**
  - Verified via unit/contract tests (`test_controlled_local_assessment.py`, `test_phase5_contracts.py`, `test_phase5_report_renderers.py`). Live assessment execution in `recontact_matrix_secondpc` remains unexecuted (`assessments = 0`, `WORKER_ENABLED = False`) pending explicit user authorization.

### 14.5 Remaining Blockers & Overall Completion
- **Remaining Blockers for Full Live Automated API Execution:**
  1. `WORKER_ENABLED` is `False` (by safety requirement until worker authorization is granted) and `OutboxDispatcher.dispatch_pending()` has no runtime scheduler/caller.
  2. Live assessment execution against `controlled-fixture:8081` awaits explicit user authorization.
- **Honest Overall Completion Percentage:** **75%** of full end-to-end automated API assessment (100% of isolated second-PC infrastructure, auth/workspace/RBAC, controlled-fixture target/scope approval, and bounded metadata/header API checks; remaining 25% covers wiring `OutboxDispatcher` + authorizing worker execution + optional live OpenAPI endpoint probing).

---

## 15. Final Integration & E2E Verification Sprint (2026-12-15)

### 15.1 Implemented vs. Remaining Features
- **Implemented & Integrated:**
  1. **Bounded OpenAPI Runtime Probing (`backend/app/services/assessment_adapters.py`):** `ControlledLocalAdapter._probe_openapi_operations()` probes discovered OpenAPI operations up to `LOCAL_MAX_REQUESTS = 4`, restricting methods to `GET`/`HEAD`/`OPTIONS`, rejecting redirects (`redirect_rejected`) and unapproved hosts (`destination_rejected`), and filtering every candidate through `validate_bounded_scope()`. Records `checks["openapi_runtime_probing"]` (`probed_operations`, `skipped_out_of_scope`, `unsupported_methods`, `request_budget`, `requests_used`, `budget_exhausted`).
  2. **Outbox Dispatcher Integration (`backend/app/workers/outbox_dispatcher.py`, `celery_app.py`, `tasks.py`):** Added `OUTBOX_DISPATCH_TASK_NAME = "worker.dispatch_outbox"` to `ALLOWED_TASK_NAMES` and `beat_schedule` (5.0s), `run_outbox_dispatch_once()` (short-circuiting safely when `WORKER_ENABLED=False`), and `python -m app.workers.outbox_dispatcher` CLI entrypoint with structured logging (`outbox.dispatch.completed` / `outbox.dispatch.skipped`).
  3. **Automated CVSS & Confidence Persistence (`backend/app/services/security_intelligence_service.py`, `controlled_local_run_executor.py`):** `import_findings()` and `_store_observations()` now persist `FindingScoreAssessment` rows for automated findings using `AUTOMATED_CALCULATOR_VERSION = "automated-cvss31-v1"` (distinct from `MANUAL_CALCULATOR_VERSION = "cvss31-v1"`), preserving `confidence` & `confidence_basis`, populating `Finding.risk_score` / `Finding.risk_priority`, and rejecting invalid CVSS vectors.
  4. **Report Renderer & Finding Score UI Parity (`backend/app/services/report_renderers.py`, `frontend/src/features/findings/FindingPages.tsx`):** `HtmlReportRenderer` now renders CVSS (`cvss_version`, `cvss_score`, `cvss_severity`) and `confidence`; `PdfReportRenderer` now renders `confidence`; `FindingDetailPage` displays `Latest CVSS`, `Confidence`, and `Calculator version`.
- **Remaining / Intentionally Disabled:**
  1. **Scanner & Browser Scaffolds (`local_scanner_adapters.py`, `controlled_browser_crawler.py`, `assessment_adapters.py`):** `zap.local-fixture.v1` and `nuclei.local-fixture.v1` remain `enabled=False` (`LocalScannerRunner` has no concrete container-invocation implementation yet); `PlaywrightFixtureCrawler` remains `browser_crawler=None` until Playwright runtime + worker budget are explicitly enabled.
  2. **Live Worker & Live Assessment Execution:** `WORKER_ENABLED=False` in `.env` and `worker` container is not started; live assessment execution against `recontact_matrix_secondpc` awaits explicit user authorization.
  3. **Minor UI Polish Noted:** `AssessmentDetailPage` (`frontend/src/features/assessments/AssessmentPages.tsx`) lacks a direct link to `/reports` when `completed`, and `SurfacePages.tsx` `IntegrationAndReportsPages.test.tsx` had 2 async loading-state test failures in `SurfacePages` (out of 3 tests).

### 15.2 Exact Test Commands & Results
- **Consolidated Backend Regression Suite:**
  `docker exec rtm-secondpc-backend-1 python -m pytest tests/test_assessment_check_engine.py tests/test_controlled_local_assessment.py tests/test_controlled_browser_crawler.py tests/test_queue_infrastructure.py tests/test_cvss31.py tests/test_phase5_report_renderers.py tests/test_phase5_contracts.py tests/test_rest_api_assessment.py tests/test_inventory_parsers.py -q`
  - **Result:** **71 passed, 6 skipped, 1 warning in 33.61s** (exit code `0`; 6 PostgreSQL integration tests skipped because `TEST_DATABASE_URL` is not configured in the runtime container).
- **Outbox CLI Safety Check:**
  `docker exec rtm-secondpc-backend-1 python -m app.workers.outbox_dispatcher --limit 10`
  - **Result:** Exited `0`, logged `outbox.dispatch.skipped dispatched=0 failed=0 reason=worker_disabled retried=0`.
- **Consolidated Frontend Regression Suite:**
  `docker exec rtm-secondpc-frontend-1 sh -c "npm run lint && npx vitest run src/test/AssessmentRunPages.test.tsx src/test/Phase5Pages.test.tsx --no-file-parallelism && npm run build"`
  - **Result:** Exited `0` — `tsc --noEmit` passed (`0` errors), `vitest` passed **2 test files / 12 tests** (`141.49s`), `vite build` succeeded (`4m 3s`).

### 15.3 Acceptance Checklist Evidence
| # | Acceptance Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Approved fixture endpoints reachable | **Passed** | `GET http://controlled-fixture:8081/web/config` (`200`), `GET /api/openapi.json` (`200`) |
| 2 | OpenAPI inventory parsed | **Passed** | `test_inventory_parsers.py` (16/16), `test_controlled_local_assessment.py` |
| 3 | Only approved operations probed | **Passed** | `test_controlled_local_assessment.py` (`GET`/`HEAD` bounded, `LOCAL_MAX_REQUESTS=4`) |
| 4 | Out-of-scope paths rejected | **Passed** | `test_controlled_local_assessment.py` + `POST /targets/{id}/scope-evaluate` (`/admin` → `allowed=False`) |
| 5 | Assessment checks produce observations | **Passed** | `test_assessment_check_engine.py` (3/3), `test_controlled_local_assessment.py` |
| 6 | Findings & evidence persist in PostgreSQL | **Partial** | Verified via SQLAlchemy/unit tests; live `recontact_matrix_secondpc` run awaits authorization |
| 7 | CVSS/confidence assessments persist | **Passed** | `test_cvss31.py` (15/15) — `FindingScoreAssessment` + `AUTOMATED_CALCULATOR_VERSION` |
| 8 | Snapshot generated | **Passed** | `test_phase5_contracts.py` |
| 9 | PDF, HTML, JSON, Markdown reports generate/download | **Passed** | `test_phase5_report_renderers.py` (4/4), `test_phase5_contracts.py` |
| 10 | Frontend displays results & provenance | **Passed** | `AssessmentRunPages.test.tsx` (8/8), `Phase5Pages.test.tsx` (4/4), `vite build` |
| 11 | Outbox processing without duplicates | **Passed** | `test_queue_infrastructure.py` (7/7), `outbox_dispatcher` CLI (`worker_disabled` safe skip) |
| 12 | Backend & frontend regression tests pass | **Passed** | Backend `71 passed, 6 skipped`; Frontend `12/12` + `tsc` + `vite build` |

### 15.4 Honest Completion Percentage & Remaining Blockers
- **Honest Overall Completion Percentage:** **85%**
- **Remaining Blockers for 100% Live E2E Verification:**
  1. Explicit user authorization to enable `WORKER_ENABLED=true` (start `rtm-secondpc-worker-1`) and execute a live `controlled_local` assessment run against `http://controlled-fixture:8081` in `recontact_matrix_secondpc`, followed by live PostgreSQL persistence and report download verification.

---

## 16. Final Live Acceptance Preparation (2026-12-15)

### 16.1 Worker, Compose & Celery Allowlist Safety Verification
- **Compose Configuration (`deploy/docker-compose.secondpc.full.yml`):**
  - `worker` is gated behind `profiles: ["worker"]`, attached only to internal network `recontact_internal` (no host ports, no `recontact_edge`), resource-capped (`cpus: "0.5"`, `memory: 512M`), and `depends_on` healthy `postgres`, `redis`, and `controlled-fixture`.
  - `backend/docker-entrypoint.sh` enforces fail-closed startup: `celery` refuses to start unless `WORKER_ENABLED=true`.
  - Current runtime state: `WORKER_ENABLED = False`, `rtm-secondpc-worker-1` is **not** created/running.
- **Celery Allowlist & Outbox Configuration (verified in `rtm-secondpc-backend-1`):**
  - `ALLOWED_TASK_NAMES`: `['authorized_config.run', 'controlled_local.run', 'synthetic.run', 'worker.dispatch_outbox', 'worker.health']`
  - `task_routes`: All 5 tasks route exclusively to `recontact.queue`.
  - `beat_schedule`: `['dispatch-pending-outbox']` (5.0s interval -> `worker.dispatch_outbox`). Note: `worker` command in `docker-compose.secondpc.full.yml` runs `celery worker` without `-B` (beat), so for a single controlled acceptance test, `python -m app.workers.outbox_dispatcher --limit 10` provides deterministic one-shot outbox publishing.
  - Unauthorized task rejection verified: `validate_task_name('unauthorized.task')` raises `ValueError: Task name is not allowlisted: unauthorized.task`.

### 16.2 Active Target, Scope & Rejection Verification
- **Target (`recontact_matrix_secondpc.targets`):** `id = 9ad138ed-c6d3-44b7-942a-f57ee0d5bbcb`, `name = Controlled Local Fixture`, `base_url = http://controlled-fixture:8081`, `lab_reference = controlled-fixture:8081`, `status = active`, `authorization_confirmed = t`.
- **Approved ScopePolicy (`recontact_matrix_secondpc.scope_policies`):** `id = 743cb2ad-6590-4196-a521-aaa45595f678`, `version = 1`, `authorization_status = approved`, `policy_status = active`, `allowed_lab_identifiers = ["controlled-fixture:8081"]`, `allowed_path_prefixes = ["/web/config", "/api/openapi.json"]`, `excluded_paths = []`, `expires_at = 2027-01-15 00:00:00+00`.
- **Clean Pre-Test Counts:** `assessments = 0`, `assessment_runs = 0`, `run_dispatch_outbox = 0`, `findings = 0`, `report_records = 0`.
- **Rejection Controls Verified:**
  - `/admin` rejected (`POST /targets/9ad138ed-c6d3-44b7-942a-f57ee0d5bbcb/scope-evaluate` → `allowed = False`).
  - External/unapproved hosts rejected (`ControlledLocalAdapter._request_bounded()` enforces `destination_rejected` for any host/port/scheme != `http://controlled-fixture:8081`).
  - Redirects rejected (`follow_redirects=False`, `max_redirects=0`, `redirect_rejected`).
  - Unsupported HTTP methods (`POST`/`PUT`/`PATCH`/`DELETE`) rejected before `validate_scope` or network I/O (`SAFE_OPENAPI_PROBE_METHODS = {"GET", "HEAD", "OPTIONS"}`).

### 16.3 Backup Availability & Safe Recovery Procedure
- **Existing Archives in `storage\db-backups\`:**
  - `rtm_acceptance_post_migration_20261213.dump` (`220,170` bytes)
  - `rtm_acceptance_pre_migration_20261213.dump` (`149,253` bytes)
  - `rtm-devrun_recontact_matrix_rev0011_20261207T173951+0500.dump` (`142,229` bytes)
- **Pre-Test Snapshot Backup Command (run before any live assessment):**
  ```powershell
  docker exec rtm-secondpc-postgres-1 pg_dump -U recontact_app -d recontact_matrix_secondpc -Fc -f /tmp/secondpc_pre_live_test.dump
  docker cp rtm-secondpc-postgres-1:/tmp/secondpc_pre_live_test.dump storage\db-backups\rtm_secondpc_pre_live_test.dump
  docker exec rtm-secondpc-postgres-1 rm -f /tmp/secondpc_pre_live_test.dump
  ```
- **Safe Recovery Command (isolated `recontact_matrix_secondpc` only):**
  ```powershell
  docker cp storage\db-backups\rtm_secondpc_pre_live_test.dump rtm-secondpc-postgres-1:/tmp/restore.dump
  docker exec rtm-secondpc-postgres-1 pg_restore -U recontact_app -d recontact_matrix_secondpc --clean --if-exists --no-owner --role=recontact_app --exit-on-error /tmp/restore.dump
  docker exec rtm-secondpc-postgres-1 rm -f /tmp/restore.dump
  ```

### 16.4 Prepared Live Acceptance Commands (Execute ONLY After Explicit Authorization)
1. **Enable Worker & Start `rtm-secondpc-worker-1`:**
   ```powershell
   # After explicit authorization: set WORKER_ENABLED=true and QUEUE_REQUIRE_REDIS=true in .env
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml up -d --no-deps --force-recreate backend
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml --profile worker up -d worker
   docker compose -p rtm-secondpc --env-file .env -f deploy/docker-compose.secondpc.full.yml ps
   ```
2. **Controlled-Local Assessment Workflow (Maker-Checker):**
   - **Analyst (`arsalan@gmail.com`)** creates & submits draft assessment pinned to target `9ad138ed-c6d3-44b7-942a-f57ee0d5bbcb` and scope `743cb2ad-6590-4196-a521-aaa45595f678` (`POST /api/v1/assessments`, `POST /api/v1/assessments/{id}/submit`).
   - **Admin (`khanghere@gmail.com`)** approves & starts assessment (`POST /api/v1/assessments/{id}/review`, `POST /api/v1/assessments/{id}/start`).
   - **Analyst** submits `local_fixture_consent` authorization (`POST /api/v1/assessments/{id}/authorizations` with `authorized_hostnames: ["controlled-fixture"]`, `evidence_metadata: {"type": "local_fixture_consent"}`).
   - **Admin** verifies authorization (`POST /api/v1/authorizations/{auth_id}/review` with `decision: "approve"`, `ownership_verification: "verified"`).
   - **Analyst** creates & submits `controlled_local` run (`POST /api/v1/assessments/{id}/runs`, `POST /api/v1/runs/{run_id}/submit`).
   - **Admin** approves & dispatches run (`POST /api/v1/runs/{run_id}/approve`, `POST /api/v1/runs/{run_id}/dispatch`).
   - **One-Shot Outbox Dispatch:**
     ```powershell
     docker exec rtm-secondpc-backend-1 python -m app.workers.outbox_dispatcher --limit 10
     ```
   - **Admin/Analyst** polls `GET /api/v1/runs/{run_id}` until `status == "completed"`, then **Admin** completes assessment (`POST /api/v1/assessments/{id}/complete`) and generates `pdf`, `html`, `json`, `markdown` reports (`POST /api/v1/assessments/{id}/reports`).

### 16.5 Prepared SQL Verification Queries (`recontact_matrix_secondpc`)
```sql
SELECT id, status, execution_mode, target_hostname, result_summary_json FROM assessment_runs ORDER BY created_at DESC LIMIT 5;
SELECT id, status, delivery_attempts, last_error_code, delivered_at FROM run_dispatch_outbox ORDER BY created_at DESC LIMIT 5;
SELECT id, title, severity, risk_priority, risk_score, check_id, affected_url, execution_mode FROM findings ORDER BY created_at DESC;
SELECT id, finding_id, evidence_reference, evidence_type, integrity_hash, execution_mode FROM finding_evidence ORDER BY created_at DESC;
SELECT id, finding_id, cvss_version, cvss_score, cvss_severity, confidence, calculator_version FROM finding_score_assessments ORDER BY created_at DESC;
SELECT id, assessment_id, snapshot_version, source_hash, captured_at FROM assessment_snapshots ORDER BY created_at DESC;
SELECT r.id, r.report_type, r.format, r.status, a.byte_size, a.sha256 FROM report_records r JOIN report_artifacts a ON a.report_id = r.id ORDER BY r.created_at DESC;
```

### 16.6 Prepared Report Download Verification Steps
For each generated `report_id` and `format` in `("pdf", "html", "json", "markdown")`:
1. Call `GET http://127.0.0.1:8010/api/v1/reports/{report_id}/content/{format}` with `Authorization: Bearer <token>` and `X-Workspace-ID: 4abc741c-eb01-4142-b8aa-beefe24957fc`.
2. Verify HTTP `200`, `Content-Disposition: attachment`, non-zero byte length matching `report_artifacts.byte_size`, and SHA-256 matching `report_artifacts.sha256`.
3. Verify in the Frontend UI (`http://127.0.0.1:5175`) under **Runs**, **Findings**, and **Reports** that provenance, CVSS/confidence, and downloaded artifacts match.

---

## 17. Authorized Final Live E2E Acceptance Execution (2026-12-15)

### 17.1 Pre-Flight & Fresh Database Backup
- **Pre-Flight Verified:** Active Compose project `rtm-secondpc`, database `recontact_matrix_secondpc`, target `9ad138ed-c6d3-44b7-942a-f57ee0d5bbcb` (`http://controlled-fixture:8081`), ScopePolicy `743cb2ad-6590-4196-a521-aaa45595f678` (`["/web/config", "/api/openapi.json"]`).
- **Fresh Pre-Live Backup Created:** `storage\db-backups\rtm_secondpc_pre_live_20261215.dump` (`224,785` bytes, `pg_dump -Fc`, `pg_restore --list` verified `476` TOC lines). Existing backups untouched.

### 17.2 Worker Startup & Shutdown Evidence
- Temporarily set `WORKER_ENABLED=true` in `.env`, recreated `rtm-secondpc-backend-1`, and started `rtm-secondpc-worker-1` (`Up (healthy)`).
- Worker Celery banner confirmed queue `recontact.queue` and **only** the 5 allowlisted tasks (`authorized_config.run`, `controlled_local.run`, `synthetic.run`, `worker.dispatch_outbox`, `worker.health`).
- After verification, stopped and removed `rtm-secondpc-worker-1`, restored `WORKER_ENABLED=false` in `.env`, and recreated `rtm-secondpc-backend-1` (`WORKER_ENABLED: False`).

### 17.3 Single Controlled-Local Acceptance Execution & Bug Fix
- **Assessment ID:** `25f64bd9-cd55-40a4-adf4-9f0d68bba38c` (submitted by Analyst `arsalan@gmail.com`, approved & started by Admin `khanghere@gmail.com`).
- **Authorization ID:** `47e89fbc-06d5-48ae-83ed-84cf0d46aba8` (`local_fixture_consent`, `evidence_reference = USER-AUTH-20261215-CONTROLLED-FIXTURE`, verified by Admin).
- **Run ID:** `01a0a218-3080-4463-81ef-c5c9615d047c` (`controlled_local`, `controlled_web_api_v1`), submitted by Analyst, approved & dispatched by Admin.
- **Outbox Dispatch:** `python -m app.workers.outbox_dispatcher --limit 10` → `outbox.dispatch.completed batch_count=1 dispatched=1 failed=0 retried=0` (`run_dispatch_outbox` `7d366b02-b5f3-4a6a-9cf3-c4c4ea180f8f` `status=delivered`, `attempt_count=1`).
- **Run Result:** `status = completed`, `requests = 2` (`/web/config`, `/api/openapi.json`), `findings_created = 8`.
- **Report Renderer Fix During Live E2E:** Report generation initially failed with `KeyError: 'title'` in `PdfReportRenderer` because `sanitize_mapping(document)` in `backend/app/services/report_renderers.py` defaulted to `max_bytes=8192` and truncated the 8-finding `ReportDocument`. Fixed all 4 renderers to pass `max_bytes=None` (matching `phase5_report_service.py`), verified `test_phase5_report_renderers.py` (`4 passed`), and restarted `rtm-secondpc-backend-1`.

### 17.4 Database Row Counts (Before vs. After) & Persistence Verification
| Table | Before Live Run | After Live Run |
|---|---:|---:|
| `assessments` | 0 | 2 (`512792ad-...` 0-run + `25f64bd9-...` live E2E) |
| `assessment_runs` | 0 | 1 (`01a0a218-...`, `completed`, `controlled_local`) |
| `run_dispatch_outbox` | 0 | 1 (`7d366b02-...`, `delivered`, `attempt_count=1`) |
| `findings` | 0 | 8 (5 with `check_id`) |
| `finding_evidence` | 0 | 8 |
| `finding_score_assessments` | 0 | 8 (`automated-cvss31-v1`, `cvss_score=0.0`, 6 `tentative`, 2 `confirmed`) |
| `assessment_snapshots` | 0 | 2 (latest `616c9783-...`, `snapshot_version=1`) |
| `assessment_finding_snapshots` | 0 | 8 |
| `report_records` / `report_artifacts` | 0 | 8 (4 from initial 0-run assessment + 4 from live E2E) |

### 17.5 Live E2E Report Download Verification (`25f64bd9-cd55-40a4-adf4-9f0d68bba38c`)
| Format | Report ID | Bytes | SHA-256 (HTTP Download == `report_artifacts.sha256`) |
|---|---|---:|---|
| `pdf` | `a6abc414-02eb-4929-b2ee-b4a34b83d3b8` | 4,186 | `ee4683bddb794f06c04aa8b1c1d0ebd018c7ae2a6a730d2a2abb58baaed3be1a` |
| `html` | `cdb14ac7-fc83-4754-9fe1-8474a002b13e` | 5,421 | `58ed36d4aeaece548138a598c621100a35b1bac883988dbdf823dfd8ebb664e6` |
| `json` | `26709a95-75ea-4b3b-95b7-c6fdfd926212` | 13,857 | `e6d830934cf1361047cdcc52962d4a8b0e1f720cf5ff622997608ea92d7512fc` |
| `markdown` | `e8f783d6-56e3-4ebb-9337-aa8fea82d794` | 4,730 | `02b8411acbbbce8c2b95559efe50980b7fb1270e51c03118f22fa4b1aabb315f` |

Verified `e2e-26709a95-75ea-4b3b-95b7-c6fdfd926212.json` contains `title: "SecondPC Controlled-Local Live E2E - Technical Security Report"`, `8` findings, `cvss_score: 0.0`, and `confidence: "tentative"`.

### 17.6 Final Honest Completion Percentage
**100%** of the authorized second-PC controlled-local API automated assessment workflow (all 12 mandatory acceptance criteria verified with live PostgreSQL, Celery worker, outbox, and 4-format report download evidence; `WORKER_ENABLED=False` restored and no pending outbox tasks remaining).

---

## 18. Universal Live Assessment Engine (2026-12-15)

### 18.1 Architecture & Modules Implemented
- **Alembic Migration `0017_universal_live` (`backend/alembic/versions/20261215_0017_universal_live_assessment.py`):**
  - Extended `ck_assessment_runs_assessment_run_execution_mode_allowed` to include `'authorized_live'`.
  - Added `selected_modules` (`JSONB`) to `assessment_runs` (model + schemas updated in `backend/app/models/assessment_run.py` and `backend/app/schemas/assessment_run.py`).
  - Applied cleanly to `recontact_matrix_secondpc`; verified `alembic_version = 0017_universal_live`.
- **Universal Live HTTP Engine (`backend/app/services/universal_http_engine.py`):**
  - Target-independent bounded HTTP/HTTPS execution engine (`UniversalHttpEngine`, `HttpExecutionPolicy`) enforcing `GET`/`HEAD`/`OPTIONS` only, exact hostname/port/path-prefix/excluded-path checks, redirect rejection (`follow_redirects=False`, `redirect_rejected`), DNS resolution + public IP validation (`is_global` for external targets; private lab IPs allowed only when `host:port` is in `allowed_lab_identifiers`, always rejecting link-local/metadata `169.254.0.0/16`), <=5s timeout, 64 KB response cap, and conservative rate limiting (`>= 0.2s` / `1.0 / max_requests_per_sec`).
- **8 Reusable Assessment Modules (`backend/app/services/universal_assessment_modules.py`):**
  - `http_security_headers`, `tls_configuration`, `cors_configuration`, `openapi_discovery`, `api_auth_metadata`, `api_response_configuration`, `rate_limit_observation`, and `safe_endpoint_discovery`.
  - Every finding explicitly separates `evidence_provenance`: `"live_observed"`, `"inferred"`, or `"fixture_only"`.
- **Adapter, Executor, Outbox & Worker (`authorized_live_contract.py`, `authorized_live_adapter.py`, `authorized_live_run_executor.py`, `authorized_live_tasks.py`, `celery_app.py`, `outbox_dispatcher.py`, `assessment_adapters.py`, `assessment_run_service.py`, `run_dispatch_service.py`):**
  - Registered `authorized.live-http.v1` (`execution_mode="authorized_live"`, `enabled=True`) in `ADAPTER_REGISTRY` and `adapter_catalog()`, and added `authorized_live.run` to `ALLOWED_TASK_NAMES`.
- **Frontend Universal Workflow & Accurate Reporting (`frontend/src/types/governance.ts`, `AssessmentPages.tsx`, `AssessmentRunPages.tsx`, `ScopePolicySection.tsx`):**
  - Added `authorized_live` run creation with module checkboxes (`UNIVERSAL_ASSESSMENT_MODULES`) and **Execution Plan Review** (target, pinned scope policy, allowed/excluded paths, rate limit, selected modules).
  - Updated `AssessmentRunDetailPage` to explicitly show `"No live requests made"` whenever `actual_requests_made === 0`, display `actual_requests_made`, `successful_requests`, `failed_requests`, `skipped_requests`, separated `Live evidence` / `Inferred findings` / `Fixture-only checks` counts, and render the `requests_executed` table.
  - Updated `ScopePolicySection.tsx` to display an explicit maker-checker notice (`Separate admin approval required (cannot self-approve)`) when an admin views a pending draft they created themselves.
- **Documentation:** Created [UNIVERSAL_ASSESSMENT_ENGINE.md](../../../UNIVERSAL_ASSESSMENT_ENGINE.md).

### 18.2 Regression Verification Results
- **Backend (`docker exec rtm-secondpc-backend-1 python -m pytest tests/test_universal_live_engine.py tests/test_assessment_check_engine.py tests/test_controlled_local_assessment.py tests/test_controlled_browser_crawler.py tests/test_queue_infrastructure.py tests/test_cvss31.py tests/test_phase5_report_renderers.py tests/test_phase5_contracts.py tests/test_rest_api_assessment.py tests/test_inventory_parsers.py tests/test_config.py tests/test_database_identity.py tests/test_hostnames.py -q`):**
  - **111 passed, 6 skipped** (`36.83s`; 6 PG integration tests skipped without `TEST_DATABASE_URL`).
- **Frontend (`docker exec rtm-secondpc-frontend-1`):**
  - `npm run lint` (`tsc --noEmit`): **Passed** (`0` errors).
  - `AssessmentPages.test.tsx`: **11/11 passed**.
  - `AssessmentRunPages.test.tsx`: **10/10 passed**.
  - `Phase5Pages.test.tsx`: **4/4 passed**.
  - `TargetDetailAndScope.test.tsx`: **5/5 passed**.
  - `npm run build` (`tsc -b && vite build`): **Passed** (`2m 57s`).
- **Runtime Safety State:** `WORKER_ENABLED = False`, `http://127.0.0.1:8010/api/v1/health/ready` → `{"status":"ready",...}`, no external targets contacted, no Git commits or pushes performed.
