# ReconTact Matrix - Requirements Traceability

## Proposal Scope

The original proposal defines seven functional modules and the final platform architecture.

| Requirement | Implementation | Verification |
|---|---|---|
| Target and scope management | Target, ScopePolicy, Authorization models and APIs | Target/scope/PostgreSQL tests |
| Reconnaissance and attack-surface discovery | Playwright fixture crawler and normalized inventory | 186 backend tests plus live 2-page fixture crawl |
| Web security testing | Controlled ZAP/Nuclei contracts and fixture metadata | Disabled adapter contract tests; no arbitrary target execution |
| REST API security testing | OpenAPI import, endpoint/schema/auth metadata, normalized results | Inventory/parser/API tests |
| AI-assisted security intelligence | Deterministic local fallback with provider-neutral interface | Deferred external provider; local provider tests |
| Human approval and controlled testing | Submit/approve/dispatch, pause/resume/cancel, audit | Assessment-run API and PostgreSQL suite |
| Vulnerability management and reporting | Findings, evidence, CVSS, history, snapshots, reports | Finding/report/snapshot tests and frontend build |

## Platform Features

- PostgreSQL persistence and Alembic migration `0013_merge_heads`.
- Redis/Celery background dispatch with JSON-only task contracts.
- Encrypted credential vault with AES-256-GCM and secret-redaction boundaries.
- GraphQL SDL and WebSocket inventory via local fixture parsers.
- CI workflow for backend/frontend tests and builds.
- Scheduled assessment architecture documented; automatic execution intentionally disabled.
- Production CORS, auth, key, audit, TLS, and ingress requirements documented.

## Deferred or Excluded

The proposal does not mark GraphQL/WebSocket as initial scope. Gemini/OpenAI external calls remain deferred. ZAP/Nuclei live execution, credential replay, BOLA/BFLA exploitation, public deployment, and external AI data transmission are excluded until safe reviewed wiring and authorized environments exist.
