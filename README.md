# ReconTact Matrix

**AI-Assisted Autonomous Web and API Security Assessment Platform**

> **Current Stage:** Phase 1 — Foundation & Core Platform Setup.  
> Reconnaissance crawlers, OWASP ZAP/Nuclei scanner integrations, custom REST API security checks, AI intelligence, and reporting are scheduled for Phases 2–7 and are intentionally not implemented yet.

## Reference Documents

- Project Proposal (Primary Source of Truth): [ReconTact Matrix Project Proposal.docx](docs/ReconTact%20Matrix%20Project%20Proposal.docx)
- Phase 0 Architecture & Planning: [PHASE_0_ARCHITECTURE_AND_PLAN.md](docs/architecture/PHASE_0_ARCHITECTURE_AND_PLAN.md)
- Setup & Environment Guide: [setup-and-environment.md](docs/guides/setup-and-environment.md)
- Database Design: [database-design.md](docs/architecture/database-design.md)
- Development Roadmap: [roadmap.md](docs/roadmap.md)

## Quick Start (Docker Compose)

1. Copy the environment template and generate strong secrets:
   ```bash
   cp .env.example .env
   ```
   Update `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` in `.env` (never use `CHANGE_ME` placeholders).

2. Start the Phase 1 stack (`postgres`, `redis`, `backend`, `frontend`):
   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml up --build
   ```

3. Access local services (bound to `127.0.0.1` only):
   - **Frontend Dashboard:** http://localhost:5173
   - **Backend API Docs (dev only):** http://localhost:8000/docs
   - **Health Check:** http://localhost:8000/api/v1/health

PostgreSQL (`5432`) and Redis (`6379`) remain on the internal Docker bridge network (`recontact_internal`) and are not exposed to the host.

## Project Structure (Phase 1)

- `backend/` — FastAPI application, Pydantic settings, SQLAlchemy 2.0 ORM, Alembic migrations, Argon2id + PyJWT auth, `structlog` JSON logging, and `pytest` tests.
- `frontend/` — React + TypeScript + Vite + Tailwind CSS workbench shell, React Router, TanStack Query, React Hook Form + Zod, and Vitest tests.
- `deploy/` — Docker Compose development environment (`docker-compose.yml`).
- `docs/` — Preserved project proposal, Phase 0 plan, architecture specs, guides, and roadmap.
