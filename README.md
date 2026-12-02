# ReconTact Matrix

**AI-Assisted Autonomous Web and API Security Assessment Platform**

> **Current Stage:** Phase 3 — Assessment Governance, Synthetic Findings & UI (M1–M5 approved).
>
> Assessment workflows are record-management only. Findings and evidence are synthetic metadata; no target scanning, crawling, probing, DNS lookups, or outbound target requests are implemented. Reconnaissance, scanner integrations, AI analysis, controlled validation, and report generation remain deferred.

## Reference Documents

- Project Proposal (Primary Source of Truth): [ReconTact Matrix Project Proposal.docx](docs/ReconTact%20Matrix%20Project%20Proposal.docx)
- Phase 0 Architecture & Planning: [PHASE_0_ARCHITECTURE_AND_PLAN.md](docs/architecture/PHASE_0_ARCHITECTURE_AND_PLAN.md)
- Phase 2 Plan & Completion Report: [PHASE_2_TARGET_SCOPE_AUDIT_PLAN.md](docs/architecture/PHASE_2_TARGET_SCOPE_AUDIT_PLAN.md) | [PHASE_2_COMPLETION_REPORT.md](docs/architecture/PHASE_2_COMPLETION_REPORT.md)
- Phase 3 Plan & Completion Report: [PHASE_3_ASSESSMENT_FINDINGS_PLAN.md](docs/architecture/PHASE_3_ASSESSMENT_FINDINGS_PLAN.md) | [PHASE_3_COMPLETION_REPORT.md](docs/architecture/PHASE_3_COMPLETION_REPORT.md)
- Scope Governance & Audit Architecture: [scope-governance.md](docs/architecture/scope-governance.md) | [audit-and-correlation.md](docs/architecture/audit-and-correlation.md)
- Phase 2 Governance API & UI Guides: [phase-2-governance-api.md](docs/api/phase-2-governance-api.md) | [frontend-governance-ui.md](docs/guides/frontend-governance-ui.md)
- Phase 3 Assessment, Findings & UI Guides: [phase-3-assessments-api.md](docs/api/phase-3-assessments-api.md) | [phase-3-findings-evidence-api.md](docs/api/phase-3-findings-evidence-api.md) | [phase-3-assessments-findings-ui.md](docs/frontend/phase-3-assessments-findings-ui.md)
- Setup & Environment Guide: [setup-and-environment.md](docs/guides/setup-and-environment.md)
- Database Design: [database-design.md](docs/architecture/database-design.md)
- Development Roadmap: [roadmap.md](docs/roadmap.md)

## Quick Start (Docker Compose)

1. Copy the environment template and generate strong secrets:
   ```bash
   cp .env.example .env
   ```
   Update `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` in `.env` (never use `CHANGE_ME` placeholders).

2. Start the local stack (`postgres`, `redis`, `backend`, `frontend`):
   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml up --build
   ```

3. Access local services (bound to `127.0.0.1` only):
   - **Frontend Dashboard:** http://localhost:5173
   - **Backend API Docs (dev only):** http://localhost:8000/docs
   - **Health Check:** http://localhost:8000/api/v1/health

PostgreSQL (`5432`) and Redis (`6379`) remain on the internal Docker bridge network (`recontact_internal`) and are not exposed to the host.

## Project Structure

- `backend/` — FastAPI application, PostgreSQL-backed SQLAlchemy models and Alembic migrations, authenticated APIs for governance and synthetic records, strict audit logging, and `pytest` tests.
- `frontend/` — React + TypeScript + Vite + Tailwind CSS workbench, React Router, TanStack Query, React Hook Form + Zod, Recharts risk summaries, and Vitest tests.
- `deploy/` — Docker Compose development environment (`docker-compose.yml`).
- `docs/` — Preserved project proposal, Phase 0–3 plans and reports, API references, architecture specs, guides, and roadmap.
