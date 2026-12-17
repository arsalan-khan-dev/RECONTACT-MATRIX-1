# ReconTact Matrix — Proposal-to-Implementation Gap Analysis

## Purpose and Evidence Basis

The primary source of product intent is
[ReconTact Matrix Project Proposal.docx](../../../ReconTact%20Matrix%20Project%20Proposal.docx).
The proposal explicitly states that its platform and results are planned work, not implemented
capabilities. This analysis compares that intended platform with the committed Phase 1–3 implementation, the
prior [development roadmap](../../../roadmap.md), and the current Phase 4 implementation and verification
results. The
project proposal is not modified.

The Phase 1–3 state was checked against the Phase 2 and Phase 3 plans/completion reports, API and
frontend guides, database design, scope-governance documentation, and the current backend/frontend
architecture. A planned item in the proposal, Phase 0 design, or roadmap is not treated as an
implemented feature.

## Summary

Phase 1–3 deliver a working authenticated governance application: users and roles, target and
scope-policy records, fail-closed **simulated** scope decisions, correlation-aware audit logs,
assessment lifecycle records, synthetic finding/evidence metadata, risk summaries, and their
frontend. They do not execute assessments or connect to targets.

The current roadmap was over-indexed on a synthetic findings dashboard in Phase 3 and assigned
scanner/API testing to Phase 4, AI and active-test approvals to Phase 5, and findings/reporting to
Phase 6. The user's corrected direction establishes that synthetic data is for development and
testing, not a permanent product constraint. The revised roadmap therefore gives Phase 4 a
production-extensible intelligence and review foundation, places carefully governed authorized
assessment capabilities in a later, separately approved phase, and retains professional
reporting/history as a subsequent phase.

## Proposal Requirements Compared with Implemented State and Prior Roadmap

| Proposal area | Proposal intent | Verified Phase 1–3 implementation | Prior roadmap and resulting gap |
|---|---|---|---|
| Product purpose and workflow (Abstract, §§2–3) | An integrated platform for authorized web and REST API assessments, from scope through findings and reporting. | The application is an authenticated modular monolith with governance, assessment records, and synthetic findings. No target assessment executes. | The roadmap separated features but did not make explicit that the synthetic-only Phase 3 data boundary is an implementation stage, not the final product definition. |
| Target authorization and scope (§3.1) | Explicit target authorization, allowed and excluded scope, conservative limits, and enforcement before every outgoing request. | Phase 2 has target attestations, versioned scope policies, expiry/revocation, and a fail-closed evaluator. `ScopeGovernanceService` evaluates inert metadata only; it performs no network I/O or DNS. Phase 3 pins and revalidates the policy for assessment records. | Prior roadmap placed operational scanning in Phase 4 but did not distinguish the implemented simulator from an enforcement layer on a real request path. A future adapter must not treat the simulator as network authorization without a separate design and verification. |
| Reconnaissance and asset inventory (§3.2) | Discover and normalize pages, inputs, technologies, and API routes within authorized scope. | No crawler, browser assessment, discovered-asset inventory, or endpoint inventory exists. | The current roadmap did not clearly assign the proposal's reconnaissance module; Phase 0 listed it in an earlier phase. This remains unimplemented and needs an approved later-phase scope. |
| Web application assessment (§3.3) | Integrate assessment engines for selected weaknesses using non-destructive, bounded checks. | No scanner, target HTTP client, assessment worker, or target interaction exists. | Prior roadmap assigned named scanner integrations to Phase 4. That assignment is withdrawn from the corrected Phase 4 plan; any future adapter requires its own safety, authorization, scope, and verification gate. |
| REST API assessment (§3.4) | Import API descriptions and assess API security, especially authorization boundaries. | No API assessment engine, API-description ingestion workflow, target credentials, or API endpoint inventory exists. | The prior roadmap assigned a custom API engine to Phase 4. This remains future work; the corrected plan does not implement target-interacting checks. |
| AI security intelligence (§3.5) | Provider-independent advisory analysis of normalized findings; sanitized data; no direct AI network access to targets. | No provider interface, AI analysis records, or AI integration exists. Current finding text is synthetic and sanitized. | Prior roadmap assigned AI to Phase 5. The corrected Phase 4 plans a provider boundary and advisory record model; provider activation and any external data transfer require explicit privacy/configuration review. |
| Human approval and controlled testing (§3.6) | Human decision before sensitive tests; scope and rate constraints, pause/stop, and audit trail. | Phase 2 admin review approves scope-policy records; Phase 3 admin review manages assessments and risk acceptance. Neither authorizes or executes tests. No active-test queue, worker, pause/stop control, or run record exists. | Prior Phase 5 described a queue for active tests, without separating a decision record from an execution capability. Phase 4 will add only recommendation/review records; execution remains deferred and must be designed independently. |
| Findings, severity, confidence, evidence, deduplication (§3.7) | CVSS v3.1 vector and score, confidence, evidence, normalization/deduplication, remediation, history. | Phase 3 has synthetic findings, severity/status/priority, optional contextual `risk_score` (0–10), sanitized metadata-only evidence, and remediation guidance. No CVSS, confidence, imported source lineage, normalization, or deduplication exists. | Prior roadmap put a normalizer/CVSS partly in Phase 4 and a findings workbench in Phase 6. Corrected Phase 4 will establish normalized data, CVSS, confidence, and review integration without conflating CVSS with Phase 3 risk fields. |
| Reports and history (§3.7) | Downloadable professional reports and comparison across assessments. | No report generation/export or cross-assessment history exists. | The prior roadmap assigned these to Phase 6; this remains a sensible later phase and is retained. |
| Stack and service topology (§4) | React, FastAPI, PostgreSQL, Redis/Celery, assessment adapters, and a provider-independent AI layer. | React/TypeScript, FastAPI/Pydantic, PostgreSQL/Alembic, and Redis in Compose exist. The app has no Celery worker, execution plane, scanner adapters, AI SDK/provider, credential vault, or reporting renderer. | The prior roadmap named future tools but did not state which interfaces/data contracts must exist first. Corrected planning establishes modular interfaces and dependencies before any adapter implementation. |
| Authentication and operator accountability (§§3.6, 6.3; Phase 0 recommendations) | Attributable user decisions, protected server-side configuration, and accountable testing. | JWT authentication and coarse `admin`/`analyst`/`viewer` RBAC are implemented, with correlation-linked audit events. There is no per-project permission model or user-managed target credential vault. | Authentication was delivered early, but fine-grained authorization and any test-account handling are not part of Phase 4. |
| Assessment orchestration and resilience (§§4.1–4.2) | Queue long-running work, preserve stage results, and provide pause/stop controls. | No Celery worker, assessment job, run state, checkpointing, pause, or stop mechanism exists. Phase 3 assessment status is a record lifecycle only. | The prior roadmap mentioned controlled validation but not the run-state separation needed to avoid changing Phase 3 semantics. Run control moves to a separately approved Phase 5. |
| Credentials and external secrets (§§4.2, 6.3; Phase 0 recommendation) | Keep provider keys and any authorized assessment credentials server-side, encrypted or in environment configuration, and out of logs/UI. | Platform secrets are configured server-side; there is no target credential store or credential testing. | The Phase 2 completion report's `target_credentials` Phase 3/4 reference is historical planning, not authorization. Credential attacks/testing and target credential storage are excluded from the corrected Phase 4 plan. |
| Data protection and audit (§§3.1, 3.5–3.6, 6.3) | Keep credentials server-side, sanitize AI inputs, record approvals and actions, preserve authorization evidence. | RBAC (`admin`, `analyst`, `viewer`), request correlation, recursive audit metadata sanitization, append-only application audit APIs, and strict audit use for governed mutations exist. Audit immutability is application-level; privileged direct database access is a documented limitation. No target credential store exists. | The prior roadmap did not distinguish current audit coverage from future assessment-activity events, evidence retention, and provider data-transfer controls. These are explicit future requirements, not implemented claims. |
| Evaluation and deployment (§§5–6) | Evaluate in an isolated lab and document limitations; the proposal is not an enterprise-scale guarantee. | Phase 3 recorded PostgreSQL-backed results; full Compose/Redis integration could not be verified in the final Phase 3 environment because the Docker Desktop Linux engine was unavailable. No assessment engine has been evaluated against a lab target. | The current roadmap retains a lab evaluation phase, but should state that no real-environment or scanner capability is verified today. |
| Future extensions (§6.2) | GraphQL, WebSocket, CI/CD, continuous monitoring, and additional engines are outside the initial proposal scope. | Not implemented. | Keep these outside the corrected Phase 4 and do not infer them from extensible interfaces. |

## Phase 4 Implementation and Verification Snapshot

Phase 4 implementation and its separately scheduled verification were completed for the scoped
data/workflow functionality on 2026-12-04. Passing checks do not imply production readiness:

- Additive Alembic revision `0004_security_intelligence` follows `0003`. Migration upgrade through
  `0004` was verified on a disposable PostgreSQL database; upgrade/downgrade/re-upgrade checks
  passed during the separate migration verification.
- Backend routes and services provide authorization reference records, bounded structured finding
  and evidence metadata import, origin/source lineage, normalization/deduplication, server-side
  CVSS v3.1 scoring, confidence metadata, local advisory records, and a record-only review queue.
- The production API does not silently substitute the local advisory provider; advisory requests
  return unavailable until an external provider is explicitly selected/configured. No external
  provider adapter is currently implemented.
- Frontend work provides authorization records, structured imports, provenance and score/advisory
  views, and the admin review queue. Backend tests: 50 passed; frontend tests: 31 passed. TypeScript
  check, production frontend build, and dependency audit passed (`npm audit`: zero vulnerabilities).
  Focused browser authentication/RBAC workflows and PostgreSQL/Redis health passed against isolated
  local services.
- An immutable context/manifest contract supports future design, but it does not enforce target
  network requests. There is still no crawler, scanner, worker, target client, DNS activity, or
  execution path. Real assessment collection remains deferred to separately approved Phase 5.

The concrete API contract is documented in the [Phase 4 API guide](../../../api/phase-4-security-intelligence-api.md).

## Roadmap Discrepancies

1. **Phase numbering:** The prior roadmap put scanner/API testing in Phase 4, AI/HITL in Phase 5,
   and findings/reporting in Phase 6. The Phase 0 plan differed again, placing reconnaissance in
   Phase 3 and treating several later capabilities as part of the MVP. These are plans, not
   implementation evidence.
2. **Synthetic boundary:** Phase 3's synthetic-only contract is correctly implemented and
   documented, but the prior roadmap did not explicitly state that synthetic fixtures are a
   development/testing adapter rather than the long-term product limit.
3. **Authorization versus execution:** Existing target and scope-policy records are governance
   data. Neither their approval nor `AssessmentStatus.IN_PROGRESS` grants an application
   capability to send a request. The prior roadmap's scanner and worker entries could be read as
   though the Phase 2 evaluator already enforced real traffic; it does not.
4. **Review semantics:** Existing assessment approval and risk acceptance are implemented, but
   neither is an approval to execute a test. The prior roadmap did not clearly distinguish a
   record-only review workflow from a future, independently gated run-control plane.
5. **Findings semantics:** The prior roadmap did not explicitly distinguish CVSS base severity
   from the existing contextual risk score, nor source provenance/confidence from severity.
6. **Production architecture:** The prior roadmap listed infrastructure and tools without a
   concrete sequence for authorization records, adapter contracts, safe evidence provenance,
   strict run lifecycle, cancellation, and integration verification.
7. **Operational safety:** The proposal excludes destructive tests, denial-of-service, and
   password guessing and calls for explicit authorization and human oversight. The corrected
   roadmap makes these non-goals explicit and does not authorize an unrestricted scanner or
   bypass of scope governance.

## Reconciled Product Direction

- Preserve the Phase 1–3 code, migrations, APIs, and historical documentation as a truthful record
  of delivered scope.
- Treat synthetic fixtures and mock providers as supported development/test modes, not the
  product's permanent data model.
- Design finding, evidence, authorization, and audit provenance so that sanitized records from
  explicitly authorized assessments can be represented without implying the platform performed
  those assessments.
- Keep target interaction behind a separately reviewed authorization, scope-policy, safe-profile,
  resource-control, cancellation, and audit boundary. No such execution path is implemented by
  Phase 1–3 or authorized by this planning update.
- Separate calculated CVSS, contextual risk, confidence, source evidence, and advisory AI output
  in storage and presentation.
- Require a future capability to prove its authorization and safety properties before claiming
  that real-environment assessment is supported.

See the revised [Phase 4 Security Intelligence & Review Workflow Plan](../../../architecture/PHASE_4_SECURITY_INTELLIGENCE_PLAN.md)
and [development roadmap](../../../roadmap.md) for the approved sequence and status. This gap analysis
distinguishes committed Phase 1–3 work, verified scoped Phase 4 workflows, and planned later
capabilities.
