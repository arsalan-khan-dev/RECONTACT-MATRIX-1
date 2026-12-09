# ReconTact Matrix - Complete MVP Execution Plan

**Status: Planning document only.**

This is the first stage of a complete implementation plan for an MVP that is honest about
implemented, partial, planned, and deferred capabilities. It does not add application code.
Real target testing remains deferred until separately reviewed scope-enforcement and execution
architecture is implemented.

## 1. Executive Objective

Build a coherent demonstration MVP around the existing governance and reporting control plane,
then add bounded synthetic assessment workflows and a real run/queue foundation. The MVP must
not imply that synthetic fixtures, mocks, or advisory output prove real security testing.

The implementation sequence is:

1. Stabilize existing P0 controls.
2. Complete run and synthetic worker workflows.
3. Add synthetic reconnaissance, asset, and OpenAPI inventory.
4. Add mock/disabled web/API assessment profiles.
5. Integrate local advisory AI and reporting.
6. Finish deployment, UI, and testing.

## 2. Repository Baseline

Migration head: `0008_run_dispatch_outbox`.

Current implementation includes:

- FastAPI/Pydantic modular backend.
- PostgreSQL/Alembic.
- Redis and a health-only Celery task.
- JWT and admin/analyst/viewer roles.
- Target, scope-policy, assessment, finding/evidence, CVSS/confidence, and import models.
- Human review, risk acceptance, and synthetic/advisory records.
- Assessment run and dispatch outbox models/APIs.
- Dashboard, snapshots, comparisons, report renderers, and report storage.
- React/TypeScript/Tailwind/React Query frontend.

Known status limitations:

- Redis and Compose runtime verification is incomplete.
- Live PostgreSQL integration tests are skipped without `TEST_DATABASE_URL`.
- 0008 and B2 implementation remains unverified end-to-end.
- Run UI is absent.
- Asset and OpenAPI inventory is absent.
- Reconnaissance, ZAP, Nuclei, Playwright, scanners, credentials, and target HTTP execution are
  absent.
- External AI provider support is absent.
- The proposal is a broader product vision, not evidence of existing behavior.

## 3. Proposal Compliance Matrix

| Module | Already implemented | Partially implemented | Missing or deferred |
|---|---|---|---|
| Target/scope | Target CRUD, authorization metadata, scope-policy lifecycle, pinned scope, deny-by-default simulation | Domain/subdomain and effective-host scope not connected to a network client | Real DNS/effective-host/redirect enforcement and outbound scoped HTTP |
| Reconnaissance | Synthetic target/fixture records | Run and finding provenance | Playwright crawl, DOM/form discovery, technology fingerprinting, asset/endpoint inventory |
| Web assessment | Finding/evidence framework | Synthetic finding templates and scoring | ZAP/Nuclei, active checks, scanner adapters, exploit prevention/execution |
| REST API assessment | Finding and import APIs | Sanitized source/schema metadata only | OpenAPI parser, endpoint inventory, auth replay, BOLA/BFLA/mass-assignment/excessive disclosure checks |
| AI | Local deterministic advisory provider | Sanitization and advisory labels | External provider, provider configuration, false-positive analysis, assessment summary |
| Human approval | Scope/assessment/risk/review records | Distinct run approval exists in models/API | Worker checkpoints, active-test approval and execution |
| Findings/reporting | Findings, CVSS, evidence, confidence, reports, history | Synthetic/imported provenance and comparisons | Real observation evidence, report verification provenance, secure object storage |

## 4. Complete Architecture Plan

### 4.1 Backend module boundaries

1. Authentication/configuration/bootstrap.
2. Targets and scope governance.
3. Assessments and run planning.
4. Assets, API endpoints, and supplied OpenAPI metadata.
5. Synthetic assessment profiles and finding templates.
6. Queue/outbox and synthetic worker.
7. Security intelligence and provider abstraction.
8. Findings/evidence/deduplication/CVSS/confidence.
9. Snapshots/comparison/reporting.
10. Audit, correlation, RBAC, and health.

### 4.2 Frontend module boundaries

1. Auth and configuration.
2. Dashboard.
3. Targets and scope.
4. Assessments.
5. Assets/endpoints.
6. Synthetic assessment profiles/fixtures.
7. Findings/intelligence/review.
8. Run history/detail.
9. Reports/history/comparison.
10. Audit logs.

### 4.3 Database additions

Next candidate entities:

- Discovered asset.
- API endpoint/operation.
- OpenAPI import batch.
- Synthetic assessment fixture/profile.
- Assessment run result summary.
- Worker task metadata/heartbeat.
- Effective scope snapshot.
- Provider configuration record, if explicitly approved.

Avoid credentials, raw HTTP exchanges, binary files, and secret fields.

### 4.4 API versioning

Continue `/api/v1` and preserve existing schemas. Add additive routes only. No breaking
changes to assessment, finding, evidence, report, or run payloads.

### 4.5 Queue architecture

Redis and Celery are infrastructure-only until a synthetic worker is activated.

- PostgreSQL is authoritative.
- Outbox row is published transactionally.
- Worker receives only bounded run/profile/fixture identifiers.
- Task names are allowlisted.
- Health task is the only dispatch path until B3.
- No HTTP/DNS/subprocess/scanner/credential capability in worker imports.

### 4.6 Synthetic worker

The first worker task should:

- Read a synthetic fixture from PostgreSQL or a local allowlisted fixture catalog.
- Create a bounded run event and result summary.
- Generate synthetic finding metadata.
- Never contact a target or external provider.
- Persist record-only provenance.

### 4.7 AI architecture

- Keep deterministic local provider as fallback.
- Use a provider protocol.
- Sanitize and minimize inputs.
- Label every result advisory.
- Do not allow provider output to create findings or execute actions without separate
  human-review records.
- External provider activation requires credentials, privacy review, strict response validation,
  and fail-closed behavior.

## 5. P0/P1/P2/P3 Priority Plan

### P0 — Reliability and integrity

Work:

- Complete migration 0008 verification and end-to-end queue tests.
- Complete run queue/UI contract gaps.
- Finish production environment validation and `.env.production`.
- Separate liveness/readiness.
- Add backup/restore procedure.
- Add CI-only static and integration commands.
- Fix stale navigation and route mismatches.

Acceptance:

- 0001→0008 upgrade/downgrade/re-upgrade passes on disposable PostgreSQL.
- Backend suite passes completely with `TEST_DATABASE_URL`.
- Frontend suite passes complete serially.
- Redis unavailable handling is verified.
- Production startup fails closed on placeholders.

### P1 — Synthetic run end-to-end MVP

Work:

- Complete run approval/dispatch/result/lease lifecycle.
- Add `/runs` and `/runs/:id`.
- Add synthetic worker task and fixture catalog.
- Persist run events and result summary.
- Add synthetic finding creation.
- Add cancellation and pause contracts only if deterministic worker checkpoint support exists.

Acceptance:

- Synthetic target → assessment → run → approval → dispatch → synthetic result → finding →
  review → report works without network output.
- Duplicate delivery and cancellation races are safe.
- UI shows only server-authoritative state.

### P2 — Inventory and safe assessment profiles

Work:

- Asset inventory.
- API endpoint/operation inventory.
- OpenAPI/Swagger local document parser.
- Synthetic finding templates.
- Passive/mock web/API assessment profiles.
- Disabled ZAP/Nuclei/provider adapter interfaces.

Acceptance:

- Supplied synthetic OpenAPI creates endpoints and findings only in local records.
- No adapter makes network calls.
- Review/provenance distinguishes synthetic, imported, and fixture evidence.

### P3 — Production polish

Work:

- Full navigation consistency.
- Loading/empty/error/forbidden states.
- Persistent report storage.
- Production Compose and nginx/TLS design.
- Metrics, structured logs, backup, restore, and CI.
- Documentation and demo script.

## 6. Proposal Module Execution Map

| Module | MVP implementation |
|---|---|
| Target/scope | Existing governance plus synthetic scope only |
| Reconnaissance | Synthetic fixtures and optional local OpenAPI import |
| Web assessment | Mock/fixture profiles and finding templates |
| REST API assessment | Local OpenAPI parsing and synthetic endpoint/finding records |
| AI | Deterministic local provider |
| Human approval | Run/finding/review records; no active execution |
| Findings/reporting | Existing complete control plane |

This MVP must not claim real web or API assessment capability.

## 7. Data and Migration Plan

Add only additive migrations after `0008_run_dispatch_outbox`:

- Asset inventory.
- API operation/parameter inventory.
- OpenAPI import batch.
- Synthetic fixture/profile catalog.
- Run result summary and stage metadata.
- Optional worker heartbeat/lease metadata.

Do not modify earlier migrations.

## 8. API Contract Plan

Reuse `/api/v1` and existing error envelope.

Add:

- Asset CRUD/import routes.
- Endpoint inventory routes.
- OpenAPI import route.
- Synthetic profile/fixture routes.
- Synthetic run result routes.
- Run event/result endpoints.

All mutations use strict audit and correlation IDs.

## 9. Frontend Plan

Required routes:

- `/assets`
- `/assets/:id`
- `/api-inventory`
- `/assessment-profiles`
- `/runs`
- `/runs/:id`

Existing placeholder modules should remain placeholders until backend contracts exist.

Do not add fake progress or fake task results.

## 10. Security Plan

- No real target interaction in the MVP.
- Fail closed on missing/expired/revoked scope and authorization.
- Separate review decisions from execution capability.
- Enforce maker-checker for scope, assessment, run, and risk decisions.
- Reject malformed, oversized, secret-bearing, or arbitrary task payloads.
- Keep external AI advisory-only.
- Keep report data snapshot-bound and sanitized.
- Store credentials only in server environment/secrets management when a future feature
  explicitly requires them.

## 11. Six-Hour Sequencing

0:00-0:30: Repository and proposal audit.

0:30-1:15: P0 configuration/audit/migration verification.

1:15-2:30: P1 run lifecycle/UI-contract completion.

2:30-3:30: Synthetic worker and result persistence.

3:30-4:30: Asset/OpenAPI/synthetic fixture inventory.

4:30-5:15: Mock web/API assessment profiles and finding integration.

5:15-5:35: AI/report integration verification.

5:35-6:00: Regression tests, deployment review, final report.

Stop after verification if six hours are exhausted.

## 12. Testing Plan

Backend:

- Complete PostgreSQL suite.
- Migration upgrade/downgrade/re-upgrade.
- Run state, queue, outbox, duplicate, cancellation, and audit tests.
- Synthetic fixture and OpenAPI parser tests.
- Scope/authorization revalidation tests.
- Report and snapshot compatibility tests.

Frontend:

- Complete Vitest suite.
- TypeScript and build.
- Run, asset, inventory, profile, review, and report UI tests.

Security:

- Secret scan.
- Task payload allowlist.
- Worker source scan for forbidden imports.
- Route/RBAC tests.
- Transaction rollback tests.
- External network call scan.

## 13. Deployment Plan

- Keep development Compose for local use.
- Use a production Dockerfile and persistent PostgreSQL/report volumes.
- Add worker only with `WORKER_ENABLED=true` and the synthetic-only allowlisted task.
- Use Redis internally with authentication/persistence decisions documented.
- Add reverse proxy/TLS before public exposure.
- Separate liveness and readiness.
- Do not claim deployment is production-ready until an actual isolated deployment is tested.

## 14. Final MVP Criteria

The MVP is complete when:

- Existing Phase 1–5 and Milestone A/B data remain compatible.
- Synthetic runs can be created, approved, dispatch-recorded, and completed as synthetic work.
- Assets/endpoints can be imported from local fixtures/OpenAPI documents.
- Synthetic findings are connected to evidence, review, snapshots, and reports.
- Run UI shows server-authoritative state.
- Celery worker cannot execute active assessment network tasks.
- Full backend and frontend suites pass.
- No real target or external network action exists.
