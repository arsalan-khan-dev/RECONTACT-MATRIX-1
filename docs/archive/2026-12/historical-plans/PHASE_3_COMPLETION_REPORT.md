# ReconTact Matrix — Phase 3 Completion Report

## Summary

Phase 3 delivers assessment governance, synthetic finding/evidence record management, database risk
summaries, and role-aware frontend workflows. M1–M5 are approved. The milestone does not implement
scanning or other operational testing.

## Completed Functionality and APIs

- **Assessment management:** `GET/POST /api/v1/assessments`,
  `GET/PATCH /api/v1/assessments/{id}`, and `POST` actions
  `/{id}/submit`, `/{id}/review`, `/{id}/start`, `/{id}/complete`, `/{id}/cancel`;
  `GET /api/v1/assessments/{id}/summary`.
- **Findings:** `GET /api/v1/findings`, `POST
  /api/v1/assessments/{assessment_id}/findings`, `GET/PATCH /api/v1/findings/{id}`, and
  `POST /api/v1/findings/{id}/status`.
- **Synthetic evidence metadata:** `POST /api/v1/findings/{id}/evidence`,
  `GET/PATCH/DELETE /api/v1/evidence/{id}`.
- **Risk summary:** `GET /api/v1/risk-summary` with optional assessment and target filters.
- **Frontend:** `/assessments`, `/assessments/:id`, `/findings`, and `/findings/:id`; paginated
  filtering, lifecycle and status actions, sanitized metadata forms, evidence CRUD, permission
  handling, and backend-provided risk distribution charts.

## Architecture, RBAC, and State

Migration `0003` adds `assessments`, `findings`, and `finding_evidence`. Assessment creation pins an
eligible active target and approved scope policy; policy changes do not rewrite the snapshot, and
workflow revalidation blocks start when the pinned policy is no longer valid.

| Capability | Viewer | Analyst | Admin |
| --- | --- | --- | --- |
| Read assessments, findings, evidence, and summaries | Yes | Yes | Yes |
| Create/update permitted assessment and synthetic records | No | Yes | Yes |
| Run permitted assessment record lifecycle actions | No | Yes | Yes |
| Approve/reject assessments | No | No | Yes |
| Override finding severity | No | No | Yes |
| Accept finding risk with rationale | No | No | Yes |

Assessment states are `draft -> pending_approval -> approved -> in_progress -> completed`, with
admin rejection returning a pending assessment to draft and cancellation of nonterminal records.
Finding states are `open -> triaged -> remediated | false_positive | accepted_risk`; remediated and
false-positive findings may reopen, while accepted risk is terminal.

Risk acceptance records rationale, reviewer, and timestamp. Severity, priority, and risk-score
values are validated; scores are bounded to `0.0..10.0`. Risk summary counts and distributions are
computed by database queries, not invented in the frontend.

## Evidence and Audit

Evidence stores only a safe reference, supported evidence type, sanitized description, allowlisted
synthetic provenance, and optional SHA-256 hash. The hash is generated from canonical sanitized
metadata. References are unique per finding. No uploads, binaries, raw request/response dumps,
credentials, or real user data are accepted.

Mutations use strict `AuditService` persistence and correlation IDs. Audit entries avoid storing
finding/evidence prose or risk rationale content; denied admin-only attempts are audited. Audit
records do not expose sensitive values.

## Verification

| Check | Result |
| --- | --- |
| Backend regression suite (PostgreSQL) | **38 passed** |
| Frontend Vitest | **25 passed, 8 files** |
| TypeScript check (`npm run lint`) | Passed |
| Production build (`npm run build`) | Passed |
| npm advisory review (`npm audit`) | **0 vulnerabilities** after remediation |
| Local API + PostgreSQL integration | Passed for synthetic auth/RBAC, targets, scope policy approval/pinning/revalidation, assessment lifecycle, findings, evidence CRUD/sanitization/hash/uniqueness, risk acceptance/summary, audit persistence, and completed/cancelled restrictions |
| Frontend route/CORS smoke check | `/assessments` served successfully; local-origin CORS preflight accepted |
| Docker Compose full-stack run | **Not run**: Docker Desktop Linux engine unavailable; Redis/container health and full Compose integration remain unverified |

The local API workflow used an isolated PostgreSQL 18 cluster and loopback services only. Viewer
role setup used a direct update in that disposable test database because no user-role management
API exists. No external targets were contacted.

## npm Security Advisory Remediation

The initial audit reported **4 moderate, 3 high, and 2 critical** vulnerable package nodes. Safe
compatible fixes were applied and validated with the tests/build and final `npm audit`:

| Package | Vulnerable version | Dependency path / classification | Severity | Patched resolution | Dependency scope |
| --- | --- | --- | --- | --- | --- |
| `@vitest/mocker` | 2.1.9 | `vitest -> @vitest/mocker` (transitive) | Moderate | 4.1.12 | Development |
| `esbuild` | 0.21.5 | `vite -> esbuild` (transitive) | Moderate | 0.25.12 | Development |
| `react-router` | 6.30.6 | `react-router-dom -> react-router` (transitive) | High | 7.18.7 | Production |
| `react-router-dom` | 6.30.6 | Direct | Moderate | 7.18.7 | Production |
| `tinypool` | 1.1.1 | `vitest -> tinypool` (transitive) | Critical | Removed from resolved tree by Vitest 4.1.12 | Development |
| `vite` | 5.4.21 | Direct | High | 6.4.6 | Development |
| `vite-node` | 2.1.9 | `vitest -> vite-node` (transitive) | Moderate | Removed from resolved tree by Vitest 4.1.12 | Development |
| `vitest` | 2.1.9 | Direct | Critical | 4.1.12 | Development |
| `zod` | 3.25.76 | Direct | High | 4.6.7 | Production |

The Zod 4 migration uses explicit input/output form types; `@hookform/resolvers` was upgraded to
5.2.2 for compatibility. React Router, Vite, and Vitest were upgraded to compatible major versions;
route and test suites pass. No advisory remains in `npm audit`.

## Frontend Bundle

Lazy route loading and deferred chart loading split the original monolithic JavaScript entry:

| Measurement | Before | After |
| --- | ---: | ---: |
| Initial JS entry, minified | 864.83 kB | 445.97 kB |
| Initial JS entry, gzip | 247.32 kB | 133.85 kB |
| Deferred Recharts chunk | Included in initial bundle | 434.10 kB minified / 125.68 kB gzip |

Assessment and finding route chunks are emitted separately (17.29 kB and 24.60 kB respectively).
The UI design and dependency set were not otherwise expanded.

## Security-Boundary Review

The security review of the changed backend and frontend found no exploitable vulnerabilities. The implementation
does not scan, crawl, probe, resolve DNS for, or send requests to targets; does not execute exploits
or test credentials; and does not store raw evidence uploads. `in_progress` is record-management
only. Scope governance fails closed, backend authorization remains authoritative, risk acceptance
is admin-only, and audit metadata is sanitized.

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| — | — | — | — | No security vulnerabilities found in reviewed changes | — |

## Final Repository Audit Follow-up

The pre-commit audit identified that assessment submit and approval denial events used best-effort
audit persistence, and scope revalidation failures during start were not audited. Denial events now
use strict persistence, and start revalidation denials emit `assessment.start_denied`. A PostgreSQL
API test verifies the start-denial event is persisted.

## Documentation Updated

- README and roadmap.
- Database design.
- Assessment API and findings/evidence API references.
- Frontend governance and Phase 3 UI guides.
- Restored Phase 3 assessment/findings plan from verified implementation and proposal context.
- This completion report.

## Known Limitations and Deferred Work

- The Docker Compose stack could not be launched because the Docker Desktop Linux engine pipe/daemon
  was unavailable. Compose-level PostgreSQL/Redis/backend/frontend behavior remains unverified.
- Redis was unavailable outside Docker; the local health endpoint reported degraded (`database: ok`,
  `redis: unavailable`), so the Redis-connected healthy state could not be validated.
- The production build completes successfully with non-fatal Rollup warnings about Zod `@__PURE__`
  comment placement. Pytest also reports the existing unset `pytest-asyncio` fixture-loop-scope
  deprecation warning.
- API integration verification used local PostgreSQL and the backend/frontend dev servers, not a
  running Docker Compose deployment.
- Phase 3 does not implement reconnaissance, discovered assets, ZAP/Nuclei/custom scanners, AI,
  Celery workers, HITL active-test approvals, CVSS calculations, credential vaults, reports, or
  continuous monitoring. These remain deferred to later phases.
- Phase 4 work is not included and remains out of scope for this approved milestone.
