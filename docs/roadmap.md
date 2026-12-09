# ReconTact Matrix — Development Roadmap

Aligned to the product intent in [ReconTact Matrix Project Proposal.docx](../ReconTact%20Matrix%20Project%20Proposal.docx), while distinguishing completed implementation from planned capabilities. See the [proposal-to-implementation gap analysis](architecture/PROPOSAL_IMPLEMENTATION_GAP_ANALYSIS.md) and [Phase 4 plan](architecture/PHASE_4_SECURITY_INTELLIGENCE_PLAN.md).

| Phase | Scope | Status |
| :--- | :--- | :---: |
| **Phase 0** | Workspace analysis, proposal review, and system architecture plan | **Completed** |
| **Phase 1** | Git init, Docker Compose (`postgres`, `redis`, `backend`, `frontend`), FastAPI core, SQLAlchemy + Alembic `users` foundation, JWT auth, React/Tailwind shell, tests & docs | **Completed** |
| **Phase 2** | Target registry, versioned scope policies, `ScopeGovernanceService` simulator, request correlation, sanitized audit infrastructure, governance UI, and full verification | **Completed** |
| **Phase 3** | Assessment governance, safe synthetic assessment profiles/finding fixtures, provenance-aware finding/evidence records, risk summaries, and UI: **M1–M5** approved | **Completed** |
| **Phase 4** | Security intelligence & review foundation: provenance-aware finding/evidence ingestion, normalization/deduplication, CVSS v3.1 and confidence, local advisory provider, and record-only human review. No target execution. | **Implemented; scoped automated and local integration verification passed** |
| **Phase 5** | Dashboard, assessment history/comparison, and snapshot-bound security reporting: PDF/HTML/JSON/Markdown renderers, report lifecycle/audit, RBAC, and no target execution. | **Implemented; dedicated verification pending** |
| **Phase 6** | Safe authorized assessment capabilities: explicit authorization records, scoped assessment profiles, lifecycle/run controls, bounded non-destructive adapter interfaces, cancellation, activity audit, and isolated integration evaluation. No exploit execution, credential attacks, destructive testing, denial of service, or scope bypass. | Planned |
| **Phase 7** | Professional reporting extensions, continuous monitoring, and longitudinal portfolio history remain separately scoped. | Planned |
| **Phase 8** | Isolated lab evaluation, end-to-end safeguard verification, deployment/readiness review, and final documentation/demo. | Planned |

### Product Direction and Scope Notes

- The original proposal remains the product-vision source. Synthetic fixtures and mock providers
  support development and testing; they are not permanent limits on the intended product data
  model.
- Phase 1–3 are implemented and committed. In particular, Phase 2 scope evaluation is a pure
  simulation, and Phase 3 assessment `in_progress` is record-management only. Neither authorizes
  or performs real target interaction.
- Phase 4 is limited to data/workflow foundations and sanitized record ingestion. Real target
  collection or testing is not part of Phase 4 or 5 and requires a separately approved later phase.
- Phase 4 includes authorization reference records, bounded structured imports, CVSS/confidence
  records, a local rule-based advisory, and a review queue. Backend tests (50) and frontend tests
  (31) passed; TypeScript, production build, migration checks, and dependency audit passed. Focused
  browser authentication/RBAC workflows and PostgreSQL/Redis health also passed against isolated
  local services. The full Compose deployment and production readiness were not assessed. The phase
  does not include a configured external AI provider, actual target-side collection, or secure
  raw-evidence storage.
- Any future authorized assessment capability must fail closed on missing, expired, revoked, or
  out-of-scope authorization; apply approved safety profiles and resource limits; support
  cancellation; and produce attributable activity audit records. This roadmap does not authorize
  implementation of an unrestricted scanner or prohibited testing.
- The Phase 0 architecture is a proposal-era design, not an inventory of implemented services.
  Phase assignments in that document are superseded by this roadmap for future planning only;
  completed Phase 1–3 work and their historical reports remain intact.

### Phase 3 Verification Note

The Phase 3 backend and frontend suites passed, and the authenticated API workflow was exercised against an isolated local PostgreSQL database using synthetic records. Docker Compose integration could not be run because the Docker Desktop Linux engine was unavailable in the verification environment; the Compose stack and Redis-dependent health behavior therefore remain unverified here. Phase 4 adds offline ingestion and local advisory workflows only; no reconnaissance, scanner, external AI provider, or target-interaction capability is implemented.
