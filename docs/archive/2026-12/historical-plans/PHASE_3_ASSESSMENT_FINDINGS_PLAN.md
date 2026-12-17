# ReconTact Matrix — Phase 3 Assessment and Findings Plan

## Purpose and Source of Truth

This document records the verified Phase 3 implementation state against the project proposal and
the approved Phase 3 milestones. The proposal describes a larger platform that includes automated
reconnaissance, scanner integrations, AI assistance, controlled validation, and reporting. Those
features are **not implemented in Phase 3**. Phase 3 delivers governance records and synthetic
finding/evidence management only.

## Milestone Status

| Milestone | Scope | Status |
| --- | --- | --- |
| M1 | Assessment, finding, and finding-evidence models; Alembic migration `0003` | Approved |
| M2 | Assessment API, lifecycle, scope-policy pinning/revalidation, RBAC, and strict audit | Approved |
| M3 | Synthetic finding/evidence APIs, status and risk acceptance workflow, database risk summaries, and audit | Approved |
| M4 | Assessment/finding frontend pages, role-aware controls, evidence metadata, and risk-summary charts | Approved |
| M5 | Regression/integration verification, security/advisory review, bundle optimization, and documentation | Approved |

## Implemented Architecture

- **Backend:** FastAPI routes delegate to typed Pydantic schemas, services, repositories, SQLAlchemy
  models, and PostgreSQL migration `0003`. All writes use the strict audit service and request
  correlation infrastructure.
- **Frontend:** React/TypeScript pages use the shared API client and TanStack Query patterns.
  Assessment and finding pages and Recharts are lazy-loaded. UI role checks improve usability;
  backend RBAC is authoritative.
- **Persistence:** `assessments` pin their target and scope policy; `findings` link to an
  assessment and target; `finding_evidence` stores metadata with per-finding reference uniqueness.
  Risk summaries are aggregated by database queries.

## Assessment API and Lifecycle

Assessment endpoints provide paginated list, create, retrieve, draft update, submit, admin review,
start, complete, cancel, and summary operations under `/api/v1/assessments`. Creation requires an
active, explicitly authorized target and active approved scope policy. Approval is admin-only.
Pinned scope is revalidated at workflow boundaries; a stale, disabled, expired, or revoked policy
fails closed.

The supported lifecycle is:

`draft -> pending_approval -> approved -> in_progress -> completed`

An admin rejection returns a pending assessment to draft with a required review note. A nonterminal
assessment may be cancelled. Completed and cancelled assessments are terminal and reject new
findings. `in_progress` is only a database/UI state; it triggers no execution.

## Findings, Evidence, and Risk

- Finding endpoints support create/read/list/filter/update, status transitions, and database-backed
  risk summaries. Scores are optional and constrained to `0.0..10.0`; priority uses `p1`–`p4`.
- Finding transitions are `open -> triaged -> remediated | false_positive | accepted_risk`;
  `remediated` and `false_positive` can reopen to `open`; `accepted_risk` is terminal.
- Only an admin may accept risk, with a meaningful rationale; reviewer ID/time are recorded. Admins
  may override severity; viewer is read-only.
- Evidence supports create/read/update/delete of metadata with types `synthetic_observation`,
  `configuration_note`, `header_snapshot`, and `schema_reference`. Provenance is restricted to
  approved synthetic/test-only labels. Descriptions are sanitized, references are unique per
  finding, and an optional SHA-256 hash is calculated from canonical sanitized metadata only.
- Evidence has no binary uploads, files, raw request/response content, credentials, or live captures.
- `/api/v1/risk-summary` aggregates total findings, severity/status/priority distributions, evidence
  counts, and accepted-risk counts, with optional assessment/target filters.

## Role Matrix

| Role | Assessment records | Findings/evidence | Risk acceptance | Assessment review / severity override |
| --- | --- | --- | --- | --- |
| Viewer | Read | Read | No | No |
| Analyst | Create and permitted lifecycle actions | Create/read/update and permitted transitions | No | No |
| Admin | All permitted actions | All permitted actions | Yes | Yes |

All mutation attempts use audit logging; denied admin-only operations are explicitly audited.
Sensitive prose and evidence content are not copied into audit metadata.

## Synthetic-Only Security Boundary

Phase 3 does not contain scanning, crawling, probing, DNS lookup, outbound target HTTP, exploit
execution, credential testing, AI, Celery, or scanner integrations. Scope-policy records govern
assessment eligibility but do not cause any request to be sent. The frontend contains no evidence
upload control. The security review found no boundary violations in the reviewed Phase 3 changes.

## M5 Verification Results

- Backend PostgreSQL suite: **38 passed**.
- Frontend Vitest suite: **25 passed across 8 files**.
- TypeScript check, production build, and `npm audit`: passed; audit reports **0 vulnerabilities**.
- Authenticated local HTTP workflow against isolated PostgreSQL verified registration/login, viewer
  read-only access, target and approved-scope setup, assessment policy pinning and revalidation,
  assessment lifecycle, finding permissions/status, admin risk acceptance, evidence
  sanitization/hash/uniqueness/CRUD, summary counts, audit persistence, and terminal restrictions.
  Only synthetic test data and loopback services were used.
- Docker Compose integration could not be executed: Docker CLI was present, but the Docker Desktop
  Linux engine named pipe/daemon was unavailable. Redis-backed Compose health and the complete
  container stack remain unverified.

For detailed advisory remediation, bundle measurements, exact test scope, and outstanding
limitations, see [PHASE_3_COMPLETION_REPORT.md](PHASE_3_COMPLETION_REPORT.md).

## Deferred Proposal Work

The following are planned for later phases and must not be inferred from Phase 3 completion:

- Reconnaissance crawler, discovered-asset inventory, or endpoint discovery.
- OWASP ZAP/Nuclei or custom REST API scanner execution.
- AI security intelligence, AI-generated suggestions, or provider integrations.
- HITL queues for proposed active tests, controlled validation, and execution workers.
- CVSS calculation, contextual scoring, cross-run comparison, or scanner-result normalization.
- Credentials vault, binary evidence storage, report exports, or continuous monitoring.

No Phase 4 work is included in this milestone.
