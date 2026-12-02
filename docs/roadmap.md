# ReconTact Matrix — Development Roadmap

Aligned to the 16-week semester plan in [ReconTact Matrix Project Proposal.docx](../ReconTact%20Matrix%20Project%20Proposal.docx) and [PHASE_0_ARCHITECTURE_AND_PLAN.md](architecture/PHASE_0_ARCHITECTURE_AND_PLAN.md).

| Phase | Scope | Status |
| :--- | :--- | :---: |
| **Phase 0** | Workspace analysis, proposal review, and system architecture plan | **Completed** |
| **Phase 1** | Git init, Docker Compose (`postgres`, `redis`, `backend`, `frontend`), FastAPI core, SQLAlchemy + Alembic `users` foundation, JWT auth, React/Tailwind shell, tests & docs | **Completed (Pending Review)** |
| **Phase 2** | Target registry, versioned scope policies, `ScopeGovernanceService` simulator, request correlation, sanitized audit infrastructure, governance UI, and full verification | **Completed** |
| **Phase 3** | Assessment governance, synthetic findings/evidence, risk summaries, and UI: **M1–M5** approved | **Completed** |
| **Phase 4** | OWASP ZAP + approved Nuclei adapters, custom Python REST API engine (auth, headers, exposure, BOLA/BFLA), Result Normalizer & CVSS v3.1 | Planned |
| **Phase 5** | Provider-neutral AI Security Intelligence (`AiPayloadSanitizer`, `GeminiProvider`), Human-in-the-Loop Approval Queue, controlled Tier 2 validation | Planned |
| **Phase 6** | Findings workbench, contextual risk overrides, cross-run history comparison, Recharts dashboard, HTML/PDF/JSON/MD report exports | Planned |
| **Phase 7** | Isolated lab evaluation against OWASP Juice Shop (`docker-compose.lab.yml`), safeguard verification, final academic documentation & demo | Planned |

### Phase 3 Verification Note

The backend and frontend suites pass, and the authenticated API workflow was exercised against an isolated local PostgreSQL database using loopback-only synthetic records. Docker Compose integration could not be run because the Docker Desktop Linux engine was unavailable in the verification environment; the Compose stack and Redis-dependent health behavior therefore remain unverified here. Phase 4 scanner integrations and all other operational assessment features remain planned, not implemented.
