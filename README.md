# ReconTact Matrix

**Authorized Web and REST API Security Assessment Platform**

> **Current Implementation:** Synthetic assessments remain data-only. Controlled-local runs use
> only the built-in internal fixture. A separately governed authorized HTTPS configuration adapter
> can inspect one exact, independently approved public hostname's HTTPS homepage using a single
> read-only GET. The default Compose worker is on an internal-only network and cannot reach
> external targets; no external request was performed during implementation or verification.
>
> **Product Direction:** The proposal describes a broader platform for explicitly authorized web
> and REST API assessments. The authorized HTTPS adapter is limited to homepage configuration
> observations; it is not a crawler or exploit scanner and has not been verified against an
> external target.

## Reference Documents

- Project Proposal (Primary Source of Truth): [ReconTact Matrix Project Proposal.docx](docs/ReconTact%20Matrix%20Project%20Proposal.docx)
- Phase 0 Architecture & Planning: [PHASE_0_ARCHITECTURE_AND_PLAN.md](docs/architecture/PHASE_0_ARCHITECTURE_AND_PLAN.md)
- Phase 2 Plan & Completion Report: [PHASE_2_TARGET_SCOPE_AUDIT_PLAN.md](docs/architecture/PHASE_2_TARGET_SCOPE_AUDIT_PLAN.md) | [PHASE_2_COMPLETION_REPORT.md](docs/architecture/PHASE_2_COMPLETION_REPORT.md)
- Phase 3 Plan & Completion Report: [PHASE_3_ASSESSMENT_FINDINGS_PLAN.md](docs/architecture/PHASE_3_ASSESSMENT_FINDINGS_PLAN.md) | [PHASE_3_COMPLETION_REPORT.md](docs/architecture/PHASE_3_COMPLETION_REPORT.md)
- Proposal-to-implementation gap analysis: [PROPOSAL_IMPLEMENTATION_GAP_ANALYSIS.md](docs/architecture/PROPOSAL_IMPLEMENTATION_GAP_ANALYSIS.md)
- Phase 4 Security Intelligence & Review Workflow Plan: [PHASE_4_SECURITY_INTELLIGENCE_PLAN.md](docs/architecture/PHASE_4_SECURITY_INTELLIGENCE_PLAN.md)
- Scope Governance & Audit Architecture: [scope-governance.md](docs/architecture/scope-governance.md) | [audit-and-correlation.md](docs/architecture/audit-and-correlation.md)
- Phase 2 Governance API & UI Guides: [phase-2-governance-api.md](docs/api/phase-2-governance-api.md) | [frontend-governance-ui.md](docs/guides/frontend-governance-ui.md)
- Phase 3 Assessment, Findings & UI Guides: [phase-3-assessments-api.md](docs/api/phase-3-assessments-api.md) | [phase-3-findings-evidence-api.md](docs/api/phase-3-findings-evidence-api.md) | [phase-3-assessments-findings-ui.md](docs/frontend/phase-3-assessments-findings-ui.md)
- Phase 4 Security Intelligence API: [phase-4-security-intelligence-api.md](docs/api/phase-4-security-intelligence-api.md)
- Phase 5 Dashboard, History, and Reports API: [phase-5-dashboard-history-reports-api.md](docs/api/phase-5-dashboard-history-reports-api.md)
- Setup & Environment Guide: [setup-and-environment.md](docs/guides/setup-and-environment.md)
- Google Gemini API Integration: [gemini-integration.md](docs/guides/gemini-integration.md)
- Production Deployment Foundation: [production-deployment.md](docs/guides/production-deployment.md)
- Scheduled Assessment Governance (design only): [scheduled-assessment-governance.md](docs/architecture/scheduled-assessment-governance.md)
- Database Design: [database-design.md](docs/architecture/database-design.md)
- Development Roadmap: [roadmap.md](docs/roadmap.md)

## Quick Start (Docker Compose)

1. Copy the environment template and generate strong secrets:
   ```bash
   cp .env.example .env
   ```
   Update `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` in `.env` (never use `CHANGE_ME` placeholders).

2. Start the local stack (`postgres`, `redis`, `backend`, `frontend`, and an unexposed internal
   fixture service; worker opt-in):
   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml up --build
   ```
   To enable the synthetic and controlled-local fixture workers, set `WORKER_ENABLED=true` and start with
   `docker compose --env-file .env -f deploy/docker-compose.yml --profile worker up --build`.

3. Access local services (bound to `127.0.0.1` only):
   - **Frontend Dashboard:** http://localhost:5173
   - **Backend API Docs (dev only):** http://localhost:8000/docs
   - **Health Check:** http://localhost:8000/api/v1/health
   - **Liveness:** http://localhost:8000/api/v1/health/live
   - **Readiness:** http://localhost:8000/api/v1/health/ready

PostgreSQL (`5432`) and Redis (`6379`) remain on the internal Docker bridge network (`recontact_internal`) and are not exposed to the host.
The fixed worker allowlist contains `worker.health`, `synthetic.run`, `controlled_local.run`, and
`authorized_config.run`; arbitrary task names and user-supplied commands are rejected.
Synthetic runs remain network-free. Controlled-local runs use at most two sequential GET requests,
with short timeouts and response-size limits, to `controlled-fixture:8081` on the Docker
`recontact_internal` network. That fixture has no host-published port. Non-synthetic runs require an
approved authorization record with an evidence identifier, maker-checker run approval, and a scope
policy allowing the exact fixture service and `/web` and `/api` paths. TLS/HSTS results remain
unverified because the fixture uses HTTP. `authorized_architecture` is governance-only and cannot
be dispatched.

`authorized_config` is separate from the local fixture. It requires a verified, current
Analyst-submitted authorization reviewed by an independent Admin, an exact HTTPS homepage hostname
allowlisted in both that authorization and the pinned scope version, and independent run approval.
It performs one bounded GET to `/` on port 443, rejects redirects and non-public DNS destinations,
and does not crawl, authenticate, submit forms, or change target state. The default Compose worker
remains attached only to the internal network, so it has no external egress; do not broaden that
network without an explicit egress-control review. See
[Authorized HTTPS configuration guide](docs/guides/authorized-https-configuration.md) for
boundaries and deployment limitations.

See [Controlled-local assessment guide](docs/guides/controlled-local-assessment.md) for workflow
details and limitations.

## Workspace and Static REST Assessment

Workspace ownership is implemented as a partial, explicit backend boundary. Send
`X-Workspace-ID` for authenticated workspace operations. The backend independently validates
active membership and workspace role; frontend selection is not authorization.

The API assessment page supports local OpenAPI JSON import and deterministic static fixture
assessment. Static findings distinguish configuration evidence, inferred risks, and unverified
runtime behavior. It makes no live HTTP requests and must not be interpreted as proof of a
runtime vulnerability.

## Project Structure

- `backend/` — FastAPI application, PostgreSQL-backed SQLAlchemy models and Alembic migrations, authenticated APIs for governance and provenance-aware finding records, and strict audit logging.
- `frontend/` — React + TypeScript + Vite + Tailwind CSS workbench, React Router, TanStack Query, React Hook Form + Zod, and Recharts risk summaries.
- `deploy/` — Docker Compose development environment (`docker-compose.yml`).
- `docs/` — Architecture, API specifications, guides, project records, current verification reports, and dated archives of superseded execution artifacts.

## Completion and Handover

- [Project Completion Report](docs/PROJECT_COMPLETION_REPORT.md)
- [User Run and Operation Manual](docs/USER_RUN_AND_OPERATION_MANUAL.md)
- [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md)
- [Environment Setup Report](docs/ENVIRONMENT_SETUP_REPORT.md)
- [Authoritative Final Verifications](docs/FINAL_VERIFICATIONS.md)
- [Repository Cleanup Report](docs/REPOSITORY_CLEANUP_REPORT.md)

# RECONTACT-MATRIX-1
