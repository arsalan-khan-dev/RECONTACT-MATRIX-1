# ReconTact Matrix — Phase 4: Security Intelligence & Review Workflow

## Status and Corrected Direction

**Status: Implementation complete; automated and focused integration verification passed.** The
scoped Phase 4 work was verified against isolated local services. This does not establish production
readiness or authorize target interaction; the full Compose deployment was not tested.

**Gemini integration update:** Security Intelligence now has optional Google Gemini-only finding
assistance and assessment summaries. Numbered backend environment keys rotate on key-specific
limits; shared project/account quota blocks the full key ring. The deterministic local advisory is
retained as a separate non-AI fallback. Mocked tests do not establish live Gemini connectivity.

The original [ReconTact Matrix Project Proposal.docx](../ReconTact%20Matrix%20Project%20Proposal.docx)
is the primary source for product intent. It describes an integrated, explicitly authorized
Web and REST API assessment platform, including scope management, assessment data collection,
finding normalization, AI-assisted analysis, human oversight, CVSS, reporting, and history.
The proposal also states its modules are planned work, not implemented facts.

This plan corrects the earlier synthetic-only framing: synthetic fixtures and mock providers are
development/testing modes, not the product's permanent data model. The architecture must support
both synthetic records and sanitized records/evidence from authorized assessments. The existing
Phase 1–3 implementation remains intact and its current limitations remain accurately documented.

This plan includes production architecture, real authorized assessment data ingestion, and
high-level governance for future safe assessment capabilities. It does **not** implement
target-interacting functionality. Any future target interaction is a separate, explicitly gated
phase and requires its own approved design and verification. The boundary excludes exploit
execution, credential attacks, destructive testing, denial-of-service, and uncontrolled or
out-of-scope interaction.

See the companion [proposal-to-implementation gap analysis](PROPOSAL_IMPLEMENTATION_GAP_ANALYSIS.md)
and [development roadmap](../roadmap.md).

## 1. Current Architecture Assessment

### Implemented foundation

- **Backend:** FastAPI modular monolith with Pydantic schemas, services, repositories, SQLAlchemy,
  PostgreSQL, and Alembic.
- **Frontend:** React/TypeScript, React Router, shared API client, TanStack Query, role-aware
  controls, and lazy-loaded assessment/finding pages.
- **Identity and authorization:** JWT authentication and coarse `admin`, `analyst`, and `viewer`
  roles enforced by backend dependencies.
- **Governance:** Phase 2 stores targets and versioned, deny-by-default scope policies. Its
  `ScopeGovernanceService` evaluates simulated metadata only; it performs no network I/O or DNS
  lookup. Phase 3 pins and revalidates a policy on assessment record transitions.
- **Assessment records:** Phase 3's `draft → pending_approval → approved → in_progress → completed`
  lifecycle is record-management only. Do not reinterpret `in_progress` as a running scan.
- **Findings and evidence:** Phase 3 stores synthetic findings and sanitized metadata-only
  evidence, with severity/status/priority, optional contextual `risk_score` (0.0–10.0), remediation,
  risk acceptance, and database-aggregated summaries. There is no source import, deduplication,
  CVSS, confidence, or real-evidence workflow.
- **Audit:** Request correlation, sanitized metadata, append-only application-level audit
  operations, and strict audit persistence for governed mutations exist. Direct privileged
  database access is not protected by an application-level append-only interface.
- **Infrastructure gap:** Redis is in Docker Compose but there is no Celery worker or assessment
  execution plane. Docker Compose/Redis integration was not verified in the final Phase 3
  environment due the unavailable Docker Desktop Linux engine.

### Important design distinction

The existing target authorization boolean and lab-oriented `ScopePolicy` are governance records,
not proof that an external organization authorized a real assessment, and not a network request
authorization mechanism. The existing simulated evaluator must not be described or used as a
production request gate until a separately reviewed enforcement design and tests exist.

## 2. Proposal-to-Implementation Mapping

The detailed feature-by-feature comparison is in the companion gap analysis. The material Phase 4
inputs are:

| Proposal capability | Current state | Phase 4 response |
|---|---|---|
| Explicit authorization and scope enforcement (§3.1) | Target attestation and scope metadata exist; decisions are simulated. | Specify the future authorization record and scope-gate contract; do not claim real traffic is governed yet. |
| Reconnaissance and asset inventory (§3.2) | No crawler, asset inventory, or endpoint inventory. | Define adapter/data contracts; execution and collection remain out of Phase 4. |
| Web/API assessment (§§3.3–3.4) | No assessment engine, worker, or target interaction. | Keep these behind future safe adapter interfaces and a separate Phase 5 approval gate. |
| AI security intelligence (§3.5) | Gemini-based advisory assistance is optional and configured only on the backend; local deterministic advisory remains available. | Use the Gemini endpoints and multi-key limits described in the integration/API guides. |
| Human oversight (§3.6) | Assessment review exists but authorizes no test; no finding recommendation queue. | Add record-only recommendation review. Approval never dispatches work. |
| Normalization, CVSS, confidence, evidence (§3.7) | Synthetic Phase 3 records only; no CVSS/confidence/source lineage. | Support synthetic and authorized sanitized imports, versioned normalization, CVSS v3.1, and confidence. |
| Reporting and history (§3.7) | No export or cross-assessment comparison. | Keep professional reports and history in Phase 6. |
| Proposed stack (§4) | React, FastAPI, PostgreSQL, Redis exist; no Celery, scanner adapters, AI provider, or report renderer. | Preserve the modular monolith; introduce explicit interfaces and dependencies before future adapters. |

Phase 0 contains architecture-era recommendations that are not implemented. Phase 2 and Phase 3
plans accurately describe their respective non-operational boundaries. The revised roadmap
reassigns future planning only; it does not rewrite milestone history.

## 3. Product Goals, Assumptions, and Scope

### Phase 4 goals

1. Make finding and evidence provenance first-class so records can originate from synthetic
   fixtures, authorized manual entry, or sanitized authorized assessment imports.
2. Normalize and deduplicate imported records without losing source lineage or overwriting
   analyst decisions.
3. Implement server-authoritative CVSS v3.1 calculation and independent confidence metadata.
4. Establish a production-capable, provider-independent AI interface with advisory-only output.
   The mock is a test/development adapter, not the only permitted implementation.
5. Add a human review queue for proposed recommendations as records only.
6. Define the data, authorization, scope, adapter, audit, and run-control interfaces required
   before a future safe assessment capability can be implemented.
7. Preserve Phase 1–3 APIs, states, and database history; all schema changes are additive and
   linear.

### Phase 4 data and processing in scope

- Synthetic fixtures and sanitized, authorized assessment records imported as bounded structured
  data; importing records does not contact the source target.
- Evidence provenance and sanitized evidence references/structured excerpts; no unrestricted raw
  request/response capture or credential storage.
- Normalization, deduplication, CVSS v3.1, confidence metadata, AI advisory records, and review
  decisions.
- Local test/mock adapters and production-ready service interfaces.
- Authorization-record design and explicit scope/profile contracts for future assessment work.

### Out of scope

- Any target scanning, reconnaissance, crawling, probing, DNS lookup, or outbound target request
  in Phase 4.
- Exploit execution or reproduction, credential attacks/testing, destructive checks, denial of
  service, stealth/evasion, or any uncontrolled target interaction.
- A generic shell, arbitrary scanner command, arbitrary URL fetcher, or route that can bypass
  policy and directly contact a target.
- Automatically executing an AI suggestion or a human-approved review record.
- Treating synthetic-only sample data as proof of real-environment compatibility or claiming
  real assessment capability before it has been built and verified.

## 4. Production-Extensible Architecture

Keep the current modular monolith. Separate domain contracts and logical planes without
introducing unnecessary services or a live execution path during Phase 4.

```text
React workbench
      │ typed API + authenticated actor + correlation ID
      ▼
FastAPI control plane ── RBAC / audit / authorization records
      │
      ├── Finding ingestion → provenance → normalizer/deduplicator
      ├── CVSS/confidence service → versioned score assessments
      ├── AI provider port → configured provider → advisory records
      ├── Review workflow → human decision records only
      └── Future assessment capability port (not executable in Phase 4)
              │
              └── Future policy gate / approved profile / bounded adapter
                   (Phase 5 proposal; no target calls in Phase 4)
      │
      ▼
PostgreSQL: domain records + strict audit trail
```

### Domain boundaries and stable interfaces

The implementation adds typed record/context contracts and a provider protocol:

- **`AssessmentContext`** — assessment identity, target identity, authorization-record reference,
  immutable scope-policy ID/version, approved profile ID/version, actor, and correlation ID.
  Future adapters must receive a server-validated context and may not construct or widen scope.
- **`AssessmentCapability`** — a future adapter's declared capability class, safety class,
  required authorization conditions, data products, and supported cancellation/resource controls.
  Phase 4 defines and validates the contract with an offline test adapter only.
- **`FindingSourceEnvelope`** — source kind (`synthetic_fixture`, `authorized_manual`,
  `authorized_import`, future adapter output), source record identifier, schema version,
  authorization/assessment reference where applicable, provenance, and ingestion timestamp.
- **`NormalizedFinding`** — stable domain fields plus source links, normalization version,
  severity, CVSS assessment reference, confidence, evidence references, and remediation. It must
  preserve source lineage and human decisions.
- **`EvidenceRecord`** — evidence kind, provenance, capture/import actor and time, sanitization
  status, integrity metadata, retention classification, and a safe content/reference boundary.
  The Phase 4 implementation stores metadata only and classifies origin separately.
- **`AIAdvisory`** — provider/model/version, input provenance, validated typed advisory result,
  limitations, created time, and an invariant advisory marker. It has no tools or mutation API.
- **`ReviewItem` / `ReviewDecision`** — typed recommendation, submitter, reviewer, decision,
  rationale reference, and timestamps. Decisions do not start a job or grant network access.

The same validated normalizer accepts synthetic and authorized-import envelopes; a fixture adapter
is a source implementation, not a separate permanent findings schema. Keep provider/scanner
specific fields in provenance or a bounded extension object, not in the shared core contract.

### Future authorized assessment control boundary

The future architecture must require all of the following before any separately approved
target-interacting capability exists:

1. A recorded, attributable, time-bounded authorization for the target and assessment purpose;
   free-form attestation alone is not sufficient for a real operation.
2. A pinned, reviewed scope-policy snapshot and a fixed, approved safe assessment profile.
   Missing, expired, revoked, ambiguous, or mismatched authorization denies the operation.
3. One server-side policy boundary that validates each intended interaction and cannot be
   bypassed by UI, AI output, imported data, or adapter choice. Infrastructure exclusions and
   redirects must fail closed.
4. Bounded resource/rate/time limits, cancellation/stop semantics, and a durable activity record.
   A future run record must be separate from Phase 3's `AssessmentStatus.IN_PROGRESS`.
5. A least-privilege, isolated adapter boundary. No arbitrary commands, unrestricted URL access,
   or direct database changes from adapters. High-impact actions remain unsupported unless
   separately reviewed and approved; exploit, credential-attack, destructive, and denial-of-
   service capabilities remain prohibited by this project direction.
6. Human review where policy requires it. Approval is bound to the exact assessment, profile,
   scope version, and validity window and cannot be replayed as general authorization.

Phase 4 defines these contracts and tests the deny-by-default behavior with inert inputs. It does
not add a network client, scanner, crawler, worker, or target-execution endpoint. Phase 5 requires
its own user approval before any target-interacting implementation begins.

### Data classification and evidence handling

- Persist a clear origin classification for every assessment, finding, and evidence record.
  Synthetic and authorized-real records must not be presented as interchangeable or be silently
  relabeled.
- Real imported records require an authorized assessment reference and source provenance; the
  importer validates, sanitizes, and rejects unsupported/raw content before persistence.
- Minimize data: no credentials, tokens, cookies, unnecessary personal data, or unredacted secrets.
  AI receives only the smallest validated, sanitized structured subset.
- Phase 4 accepts structured metadata and safe sanitized excerpts/references only. Binary evidence
  and raw request/response dumps are not part of this phase. A future evidence store requires
  access control, encryption, retention/deletion policy, audit, and separate review.
- Preserve integrity hashes only over canonical metadata or approved sanitized content and record
  the canonicalization version.

## 5. Database and Migration Plan

Do not alter or rewrite migrations `0001`–`0003`. If approved, introduce additive Alembic
migrations after `0003_assessments_findings`; maintain a single linear head and preserve existing
data. Final table names, indexes, retention, and constraints are confirmed before implementation.

### Proposed Phase 4 entities

| Entity | Purpose |
|---|---|
| `assessment_authorizations` | Authorization reference, authorized party, purpose, valid period, review/revocation state, and actor timestamps. No authorization documents are uploaded. |
| `finding_import_batches` | Source, assessment, origin, authorization reference, submitter, and total/created/linked counts. Raw payloads and rejected rows are not retained. |
| `finding_sources` | Source classification, stable source record ID, finding link, source provenance, normalization version, and canonical fingerprint; enforce source-level idempotency. |
| `finding_evidence.origin` | Additive origin classification for existing evidence metadata; no binary evidence object store. |
| `finding_score_assessments` | Versioned CVSS 3.1 base vector, server-calculated score and severity band, scoring version, confidence level/basis, assessor and timestamps. |
| `finding_intelligence_runs` | Provider identifier, sanitized input fingerprint, validated advisory result, completion status, advisory marker, and timestamps. No raw prompts or unvalidated completions. |
| `finding_review_items` | Bounded recommendation type, linked finding/AI run, submitter, status, reviewer, rationale, and decision timestamps. No execution/job foreign key. |

### Future-phase entities (not Phase 4 execution)

- `assessment_runs`/`assessment_activity` for separate operational run state, lifecycle,
  cancellation, resource limits, checkpoints, and outcomes.
- `discovered_assets`/`endpoints` for authorized inventory if a later approved assessment phase
  requires them.
- A secure evidence object store only after retention, encryption, access, and data-minimization
  requirements are approved.

### Score and deduplication invariants

- CVSS v3.1 base score is calculated server-side from a canonical base vector and validated
  against known specification vectors. Store it separately from Phase 3's contextual
  `risk_score`, `risk_priority`, and manually managed finding severity.
- Confidence is independent from severity and CVSS. Proposed values are `tentative`, `firm`, and
  `confirmed`; AI can suggest but cannot set `confirmed`. Confirmation requires an attributable
  human workflow and supporting evidence provenance.
- Re-import of the same stable source record is idempotent. Fingerprints use versioned canonical
  identity fields, scoped to an assessment, and exclude mutable state, prose, evidence contents,
  risk rationale, and scores.
- Exact duplicates add source lineage to the canonical record without overwriting status, severity,
  evidence, score history, or reviewer decisions. Ambiguous fingerprint matches are surfaced for
  human review, never silently merged.

## 6. API Endpoint Design

Phase 4 endpoints are under `/api/v1` and follow existing typed schemas, backend
RBAC, pagination/error conventions, correlation IDs, and strict auditing.

| Endpoint | Role/purpose |
|---|---|
| `POST /assessments/{id}/authorizations` | Analyst submits an authorization reference and bounded metadata for admin review; it does not start an assessment. |
| `GET /assessments/{id}/authorizations` | Authorized roles retrieve authorization status and safe metadata. |
| `POST /authorizations/{id}/review` | Admin approves or rejects the reference record; submitter cannot self-review. |
| `POST /authorizations/{id}/revoke` | Admin revokes a pending or approved reference record with rationale. |
| `POST /finding-import-batches` | Analyst imports bounded JSON records from a synthetic fixture or authorized source; no file upload, URL fetch, or target connection. |
| `GET /finding-import-batches/{id}` | Retrieve saved total, created, and linked counts; invalid rows reject the whole request. |
| `GET /findings/{id}/sources` | Retrieve provenance and source lineage. |
| `GET /findings/{id}/scores` / `POST /findings/{id}/scores` | Read history or submit a vector/confidence assessment; server calculates CVSS. |
| `GET /findings/{id}/intelligence-runs` / `POST /findings/{id}/intelligence-runs` | Read or request the retained record-only deterministic advisory. |
| `POST /findings/{id}/gemini-assistance` / `POST /assessments/{id}/gemini-summary` | Optional Google Gemini-only analysis of stored finding and assessment records. |
| `GET /intelligence-runs/{id}` | Retrieve a validated advisory result with provenance and limitations. |
| `POST /findings/{id}/review-items` | Submit a bounded recommendation for review as a record. |
| `GET /review-items` / `GET /review-items/{id}` | List/filter and retrieve review records. |
| `POST /review-items/{id}/decision` | Record an admin decision and rationale; never dispatch or enqueue work. |

The current assessment/finding/evidence APIs remain compatible. Phase 4 does not define or expose a
target scan/start endpoint. Future run-control API contracts are deferred to Phase 5 and must not
be inferred from the interfaces above.

## 7. RBAC and Audit Requirements

Reuse current roles and keep backend authorization authoritative.

| Capability | Viewer | Analyst | Admin |
|---|---|---|---|
| Read findings, sources, scores, advisories, review and authorization status | Yes | Yes | Yes |
| Create/import synthetic or authorized sanitized finding records | No | Yes | Yes |
| Submit authorization metadata | No | Yes | Yes |
| Approve/revoke authorization record | No | No | Yes |
| Create CVSS/confidence record | No | Yes; cannot confirm | Yes |
| Confirm confidence or override finding severity | No | No | Yes, with rationale |
| Request advisory analysis / submit recommendation | No | Yes | Yes |
| Approve/reject a recommendation record | No | No | Yes |
| Execute target action from an approved review item | Never | Never | Never |

Prevent self-approval of a submitted authorization or review item. If no independent admin is
available, leave it pending. Scope authorization is not inherited from UI visibility or role.
Future adapter execution requires a separate capability-specific authorization gate.

All mutations and denied privileged attempts use existing `AuditService`, correlation IDs, and
strict persistence. Audit metadata is limited to actor/resource identifiers, state transitions,
source type, counts, versions, and safe outcome codes. Do not write raw imported data, evidence
text, credentials, provider prompts, full AI responses, or sensitive authorization documents to
audit metadata. Define the Phase 4 event catalog before implementation and verify failure/transaction
ordering for every governed write.

## 8. AI Provider Abstraction

The implementation defines a typed `AdvisoryProvider` protocol and uses a deterministic local
rule-based provider in development/test environments. Production currently fails closed with
`503` because no external provider is configured. The project proposal names Gemini API or a
compatible provider; selecting and enabling one remains a separate decision and is not claimed
implemented.

- Use a deterministic local advisory only in development/test. Do not make it the permanent
  production implementation.
- A production adapter may receive only minimized, validated, sanitized finding/evidence fields.
  It has no direct target access, no scanner tools, no database mutation permission, and no
  approval/dispatch capability.
- Require explicit provider configuration, server-side secret storage, opt-in/data-transfer
  disclosure, bounded timeouts/retries, and no secret-bearing logs. Fail closed if the provider is
  unavailable; do not silently substitute mock output in production.
- Validate provider results against a strict schema, sanitize text, store provider/model and schema
  versions, label all output advisory, and preserve the original human-authored finding.
- AI output may explain, summarize, propose remediation, flag a possible false positive, or suggest
  a review item. It cannot mark a finding confirmed, accept risk, alter scope, approve itself, or
  initiate any target interaction.

## 9. Frontend and Reporting Design

### Phase 4 UI

- Extend `/findings` and `/findings/:id` with source provenance, CVSS/confidence history, and
  explicitly labeled advisory analysis.
- Add a structured authorized/synthetic import workflow with validation, preview, duplicate
  outcomes, source traceability, and clear data-origin labels. Do not add a target URL fetch,
  scanner selector, or raw request/response file upload.
- Add an authorization-record review view and a `/review-queue` (or deliberate reuse of the
  existing `/approvals` placeholder) for recommendation decisions as records only.
- Preserve backend authority; viewers remain read-only; show loading, empty, error, and 403 states.
- Reuse React Query and shared API-client patterns; do not compute CVSS/risk in the browser.

### Phase 6 reporting

Plan professional technical/executive/API/remediation reports and assessment history comparison
after normalized data, provenance, scoring, and review semantics stabilize. Reports must label
source origin and confidence, distinguish CVSS from contextual risk, include scope/time context,
redact sensitive evidence, and state limitations. No report export is claimed implemented.

## 10. Coordinated Multi-Agent Workstreams

Before any parallel implementation, the integration lead owns and publishes the shared contracts in
§4, migration ownership, API schemas, audit event catalog, dependency order, and file/module
boundaries. Agents do not independently redefine shared models or edit the same owned modules.

| Workstream | Ownership | Required collaboration/interface |
|---|---|---|
| 1. Architecture and proposal alignment | Maintain gap analysis, ADRs, phase boundaries, and source-of-truth mapping. | Owns cross-workstream contract review; no application code until approved. |
| 2. Database and backend services | Additive Alembic models, repositories, schemas, and service transactions. | Coordinates migration and domain contracts with workstreams 3, 5, 6, and 7. |
| 3. Assessment lifecycle and scope enforcement | Authorization records, policy snapshots, deny-by-default decision boundary, and future run-state separation. | Defines `AssessmentContext`; no target I/O implementation in Phase 4. |
| 4. Safe assessment integration architecture | Capability manifests, adapter contract, safety profiles, cancellation/resource-control requirements. | Consumes the approved context from workstream 3; Phase 4 uses offline fixtures only. |
| 5. Findings, CVSS, and confidence | Source lineage, normalization/deduplication, server scoring, confidence history. | Owns `NormalizedFinding`/score contracts shared with ingestion, AI, and UI. |
| 6. AI intelligence and provider abstraction | Provider port, production configuration boundary, sanitization, typed advisory records. | Consumes normalized findings; depends on workstream 5 and cannot mutate domain findings. |
| 7. Human review and approval | Review-item state machine, separation-of-duties rules, audit events. | Consumes typed recommendations; must remain disconnected from execution. |
| 8. Frontend and dashboard | Findings/intelligence/import/review/authorization UI and API-client types. | Implements against finalized OpenAPI/schema contracts; no frontend-calculated risk. |
| 9. Reporting and documentation | User/API/architecture documentation and Phase 6 report design. | Documents only verified implementation; reporting implementation remains Phase 6. |
| 10. Integration coordination (lead) | Assign ownership, manage dependencies, resolve interface changes, integrate, and report status. | Keeps single migration head, regression compatibility, and security-boundary decisions visible. |

For a small agent limit, combine workstreams 1+10, 2+3, 4+5, 6+7, and 8+9, while preserving
the ownership rules above. Do not start parallel coding until the user approves this plan.

## 11. Execution-Ready Implementation Sequence

This sequence defines the order of implementation after explicit approval. It is not an instruction
to begin coding now. Shared contracts are frozen before API or UI work, migrations remain additive,
and no implementation milestone may introduce network target access.

### Gate 0 — Contract freeze and implementation baseline

1. Approve the source-origin vocabulary, authorization model, evidence-data boundary, normalized
   finding schema, CVSS/confidence rules, provider port, review state machine, and audit event
   catalog.
2. Add no migration or code until migration ownership and a single linear head are confirmed.
3. Reuse existing `Base`, UUID/timestamp conventions, Pydantic v2 schemas, service/repository
   layering, `AuditService`, role dependencies, React Query, and API-client patterns.
4. Create only implementation-test, migration, backend, frontend, and directly related documentation
   changes in the approved diff. Preserve Phase 1–3 endpoints and state machines.

### Gate 1 — Backend foundation

The following work is proposed in dependency order:

1. Add one forward-only migration after `0003_assessments_findings`, defining the proposed
   authorization, import/source, CVSS/confidence, intelligence-run, and review tables.
2. Add SQLAlchemy model modules under `backend/app/models/`, with explicit enums, constraints,
   indexes, foreign keys, and relationship ownership. No direct target interaction model or
   execution/job foreign key is added.
3. Add Pydantic schemas under `backend/app/schemas/` for authorization metadata, import batches,
   source lineage, CVSS/confidence, AI advisory, and review decisions. Reject unknown operational
   fields, oversize input, and unsupported source classes.
4. Add repositories under `backend/app/repositories/` for typed CRUD/list/filter/idempotency
   queries. Keep fingerprints and PostgreSQL aggregation in repositories where appropriate.
5. Add service modules under `backend/app/services/` for:
   - authorization record validation and review;
   - bounded fixture/authorized JSON normalization and import;
   - source lineage and deduplication;
   - server-authoritative CVSS v3.1 calculation;
   - confidence and confirmation rules;
   - AI provider selection, sanitization, validation, and advisory persistence;
   - record-only review decisions.
6. Extend `backend/app/api/v1/router.py` and add thin routers for the approved Phase 4 endpoints.
   Keep route handlers free of domain algorithm or direct network logic.
7. Reuse `require_roles` and strict `AuditService`; add the event catalog and transaction-failure
   tests before declaring mutation endpoints complete.

### Gate 2 — Normalization, score, and AI

Implement normalization and score calculation before AI or review UI work:

1. Define a versioned canonicalization function and stable source/finding identity fields.
2. Implement exact-source idempotency and exact fingerprint duplicate linking. Add ambiguous
   candidate handling for human review rather than automatic merging.
3. Implement CVSS 3.1 base-vector parsing and calculation in the backend. Publish canonical
   vectors, score/band, calculator version, and test-vector coverage.
4. Implement a typed provider protocol plus an in-process deterministic development/test provider.
   A provider is a pure advisory service and receives only sanitized, allowlisted fields.
5. Add provider configuration that fails closed and never silently falls back to the mock in
   production. Store only provider/model/schema provenance and validated output.
6. Add advisory immutability and a finding-review state that cannot set confirmed confidence,
   accept risk, change assessment/scope, or dispatch work.

### Gate 3 — Record-only review and frontend

1. Implement review item creation and independent-admin decision APIs after normalized finding
   and advisory contracts exist.
2. Bind review items to a finding/source/AI run as applicable and prove that no run, job, queue,
   command, URL, or adapter field can be stored or executed.
3. Add the frontend types and shared API-client methods for authorization, imports, sources,
   scores, AI runs, and review decisions.
4. Extend `frontend/src/features/findings/` and the existing navigation with imports, provenance,
   CVSS/confidence, advisory output, and record-only review views. Add a dedicated review route only
   after the route contract is approved.
5. Reuse existing cards, tables, pagination, role hooks, loading/empty/error/permission primitives,
   and React Query invalidation. Do not calculate CVSS or infer risk in the browser.
6. Keep backend authorization authoritative and maintain explicit 403 handling. Add origin and
   advisory labels to every relevant UI view.

### Gate 4 — Verification package

Testing is a separate verification stage, but test files are prepared during implementation:

1. Add PostgreSQL migration/API/repository/service tests for all Phase 4 entities and constraints.
2. Add CVSS known-vector tests, normalization/dedup tests, import idempotency tests, provider
   sanitization/failover tests, and review/no-execution tests.
3. Add frontend Vitest tests for loading, empty, error, 403, role-aware controls, import outcomes,
   score/advisory labels, and review decisions.
4. Run the complete backend suite, complete Vitest suite, TypeScript check, migration upgrade/
   downgrade verification, production build, and advisory/security review only in the verification
   stage. Do not claim pass or production readiness before independent execution of those checks.

### Proposed implementation file ownership

The exact names can change only with a documented interface review. The ownership boundaries are:

| Area | Proposed files/modules |
|---|---|
| Migration | `backend/alembic/versions/2026..._0004_security_intelligence.py` after migration convention review |
| Backend models | New modules for authorization, import/source, score/confidence, intelligence, and review, plus existing model exports |
| Backend schemas | New Pydantic modules for source/import, score/confidence, intelligence, authorization, and review |
| Backend repositories | New repositories paired with the new models; reuse existing finding/assessment repositories only for reads and invariants |
| Backend services | New domain services for import/normalization/dedup, CVSS/confidence, provider abstraction/advisory, authorization, and review |
| Backend APIs | New thin routers registered in `backend/app/api/v1/router.py`; existing finding/assessment/evidence routes remain compatible |
| Frontend types | Extend `frontend/src/types/phase3.ts` or split into a Phase 4 type module only if it improves contract boundaries |
| Frontend API client | Add typed methods to `frontend/src/lib/apiClient.ts` |
| Frontend features | Extend findings or add dedicated intelligence/review feature modules under `frontend/src/features/` |
| Frontend routing | Update `frontend/src/App.tsx` and navigation only for approved Phase 4 routes |
| Tests | Additive backend test modules and frontend Vitest files following existing repository conventions |
| Documentation | API guide, frontend governance guide, database design, roadmap status, and Phase 4 completion report after verification |

## 13. Milestones and Dependency Sequence

The milestones below define the approved dependency order. Implementation and its separate
verification phase are complete for this scope. No milestone authorizes target interaction.

| Milestone | Scope and exit criteria |
|---|---|
| **M1 — Contracts and authorization foundation** | Implemented as typed authorization/context records and additive schema design; context checks are records only and do not authorize traffic. |
| **M2 — Authorized record ingestion** | Implemented for bounded structured finding/evidence metadata, source lineage, normalization, origin-separated exact deduplication, and audit. Backend API tests passed. |
| **M3 — CVSS and confidence** | Implemented server-side for CVSS v3.1 and separate confidence records; known-vector tests passed. |
| **M4 — AI provider boundary** | Local rule-based advisory is retained; Google Gemini is the only external AI provider and is enabled only with backend environment keys. |
| **M5 — Human review records** | Implemented with admin decisions, rationale, self-approval prevention, and audit; backend tests passed and decisions have no execution side effects. |
| **M6 — Frontend workflows** | Authorization records, structured import, provenance, scores/advisories, and review queue UI implemented; frontend tests and focused browser role checks passed. |
| **M7 — Integration handoff** | Backend (50 passed) and frontend (31 passed) suites, migration checks, TypeScript check, production build, and dependency audit passed. Browser auth/RBAC workflows and PostgreSQL/Redis health passed using isolated services. Full Compose deployment and production readiness were not assessed. |

**Phase 5 handoff:** only after Phase 4 review/acceptance may the team separately plan safe authorized
assessment adapters, target-side run controls, and any non-destructive interaction. No Phase 5
capability is implicitly approved by completing Phase 4.

## 14. Testing and Acceptance Plan

Verification was performed separately after implementation. Passing checks establish the tested
scoped workflows only and do not imply production readiness.

Verification results (2026-12-04):

- Backend suite: 50 passed. Frontend Vitest suite: 31 passed.
- TypeScript check, production frontend build, and dependency audit passed; `npm audit` reported
  zero vulnerabilities.
- Migration history upgraded through `0004_security_intelligence` on a disposable PostgreSQL
  database. Upgrade/downgrade/re-upgrade checks passed during the separate migration verification.
- Browser checks passed for test-only registration, login, restored authentication, logout,
  protected-route redirect, and admin/analyst/viewer access to `/intelligence` and `/reviews`.
- The health endpoint reported PostgreSQL and Redis healthy against disposable local services.
- The full Docker Compose stack was not run. No real target interaction or production-readiness
  assessment was performed.

Planned test coverage:

- PostgreSQL migration compatibility and linear `0001 → 0002 → 0003 → 0004` history.
- Both synthetic and authorized sanitized import origins, provenance validation, idempotency,
  duplicate/collision handling, and preservation of analyst decisions.
- CVSS v3.1 parser/calculator vectors and distinction from contextual score/severity.
- Confidence changes, human confirmation attribution, and AI inability to confirm.
- Provider schema validation, fail-closed configuration, sanitization, and no silent production
  mock substitution.
- Review permissions, rationale, independent reviewer, denied-operation audit, and no execution
  side effect from any decision.
- Strict audit persistence failure behavior and correlation propagation.
- Viewer/analyst/admin UI permissions, response handling, pagination, and 403/loading/empty/error
  states.
- Security-boundary checks demonstrating Phase 4 ingestion/intelligence paths do not initiate
  target network/DNS activity.
- Existing Phase 1–3 backend/frontend regression suites and migration/API compatibility.

Phase 5 must add a separate authorization/scope enforcement verification plan before any
target-interacting adapter is considered.

## 15. Dependencies and Risks

| Risk/dependency | Planned mitigation |
|---|---|
| Importing sensitive or unauthorized records | Require authorization reference, actor attribution, explicit source classification, strict allowlists, sanitization, and rejection of raw secrets. |
| False deduplication or source collision | Version fingerprints, preserve source IDs, avoid overwriting mutable decisions, and route ambiguity to human review. |
| CVSS scoring defects | Use the v3.1 base specification and verified test vectors; keep score and contextual risk separate. |
| AI provider privacy and reliability | Minimize and sanitize inputs, require explicit provider configuration, strict schema validation, advisory labeling, and no production mock fallback. |
| Review confused with execution approval | No run/job relation or dispatch code; explicit record-only API/UI text and integration tests. |
| Simulated policy mistaken for real enforcement | Label existing evaluator as simulation; future adapter gate is a distinct Phase 5 design/acceptance item. |
| Schema churn across parallel workstreams | Freeze shared DTOs, ownership, migration responsibility, and dependency order before parallel implementation. |
| Audit/state transaction ordering | Test strict audit failure and ensure governed writes cannot report success without required persisted audit events. |
| Prior phase documentation ambiguity | Keep milestone reports historically accurate; update only forward-looking roadmap/README and link this plan/gap analysis. |
| Deployment limitations | Record Docker/Redis verification constraints; do not claim unverified Compose or real-environment behavior. |

## 16. Explicit Phase 5 and Phase 6 Deferrals

### Phase 5 — Safe authorized assessment capabilities

Deferred until a separate reviewed plan and explicit approval:

- Actual target-side collection or assessment, including any network-enabled adapter.
- Safe profile catalog, authorization verification, real request enforcement, outbound egress
  controls, adapter isolation, run records, pause/cancel/timeout, and activity logging.
- Any third-party assessment tool integration or API security interaction.
- Additional data stores for discovered assets/endpoints and securely retained real evidence.

Any approved Phase 5 scope must remain non-destructive and explicitly authorized. Exploit execution
or reproduction, credential attacks, destructive testing, denial-of-service, stealth/evasion,
uncontrolled testing, and scope bypass remain prohibited by this project direction.

### Phase 6 — Reporting and longitudinal analysis

- Professional HTML/PDF/JSON/Markdown report generation and exports.
- Assessment history and cross-run finding comparison.
- Contextual risk overrides, remediation tracking, portfolio views, and expanded dashboards.

### Beyond this plan

GraphQL/WebSocket assessment, CI/CD automation, continuous monitoring, multi-organization tenancy,
and autonomous multi-agent testing remain unplanned unless explicitly scoped and reviewed later.

## 17. Documentation and Approval Gate

Implementation-stage updates have been made to README, roadmap, database design, and the Phase 4
API guide. The status in this plan and the companion gap analysis reflects the scoped verification
results above; it does not claim production readiness. Deferred work remains explicitly identified.

Preserve all Phase 1–3 code, migrations, tests, and historical reports. This Phase 4 implementation
stops short of target interaction; any later assessment adapter requires a separately approved
phase and security review.
