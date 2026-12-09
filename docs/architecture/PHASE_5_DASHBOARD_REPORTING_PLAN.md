# ReconTact Matrix - Phase 5: Dashboard, Reporting, and Assessment History

**Status: Planning only.**

Phase 5 turns stored assessment governance and finding/intelligence records into:

1. A database-derived professional dashboard.
2. Immutable assessment snapshots and cross-assessment comparison.
3. Sanitized, provenance-aware PDF, HTML, JSON, and Markdown reports.

This plan follows the
[ReconTact Matrix Project Proposal.docx](../ReconTact%20Matrix%20Project%20Proposal.docx)
and preserves every Phase 1-4 implementation. It does not authorize, implement, or imply real
target interaction.

## 1. Current Architecture Assessment

### 1.1 Implemented foundation

- **Phase 1:** JWT authentication, `admin`/`analyst`/`viewer` RBAC, PostgreSQL/Alembic, audit
  logging, React/TypeScript, Tailwind, and Docker Compose.
- **Phase 2:** Targets, versioned scope policies, authorization confirmation, a fail-closed
  scope-governance simulator, and protected governance APIs. The simulator performs no network
  I/O and does not grant target execution authority.
- **Phase 3:** Assessment record lifecycle, synthetic findings/evidence, finding status and risk
  acceptance, aggregate risk summaries, and assessment summary queries.
- **Phase 4:** Authorized/synthetic import origins, finding source lineage, deterministic
  normalization fingerprints, CVSS v3.1 records, confidence, advisory runs, authorization
  references, and record-only human review decisions.
- **Shared infrastructure:** Pydantic request validation, SQLAlchemy repositories/services,
  role dependencies, request correlation middleware, strict/normal audit recording, Recharts,
  React Query, loading/error/forbidden UI states, and existing assessment/finding detail views.

### 1.2 Existing data usable by Phase 5

| Existing area | Phase 5 reuse |
|---|---|
| `assessments` | Dashboard status/type totals, history, completed/comparison candidates |
| `targets` | Scope metadata, target labels, target-filtered aggregation |
| `scope_policies` | Pinned scope snapshot metadata and authorization context in reports |
| `findings` | Current finding state, severity, status, priority, contextual risk, remediation |
| `finding_evidence` | Sanitized evidence metadata, type, provenance, origin, and integrity hash |
| `finding_sources` | Stable source identity and normalized fingerprint |
| `finding_score_assessments` | Historical CVSS vector, score, severity, confidence, calculator version |
| `finding_intelligence_runs` | Advisory provider, status, fingerprint, advisory-only structured result |
| `finding_review_items` | Recommendation, submitter, decision, rationale, and timestamps |
| `assessment_authorizations` | Reviewed authorization reference, validity, purpose, and status |
| `audit_logs` | Assessment lifecycle, reporting access/generation, denied operations |

### 1.3 Current limitations

- No report or comparison persistence exists.
- The dashboard is still a platform-health/module-readiness page, not an analytics dashboard.
- The frontend has placeholders for Reports and Assessment History.
- Existing finding state is mutable, so it must not be silently interpreted as a historical
  snapshot.
- The existing roles are coarse; no organization/project/tenant relationship constrains
  cross-assessment access.
- CVSS is appended as a separate assessment, while finding severity and contextual risk remain
  independent fields.
- The app has no object storage, report renderer, report template catalog, or artifact lifecycle.
- `in_progress` remains record-management state only. It is not evidence of execution or testing.

## 2. Proposal-to-Implementation Gap Mapping

| Proposal capability | Phase 1-4 state | Phase 5 response |
|---|---|---|
| Centralized dashboard | Assessment/finding risk summaries exist, but no complete analytics page | Add actual database aggregations, trends, recent records, and role-aware filters |
| Findings and remediation view | Phase 3 finding management is implemented | Reuse and add remediation progress and recent finding views |
| CVSS and confidence | Phase 4 stores versioned CVSS and confidence | Add score-band, confidence, and latest-score distributions to analytics/reports |
| Assessment history | Phase 3 stores lifecycle timestamps and current rows | Add immutable snapshots and a comparison engine |
| Structured reports | No report generation exists | Add reusable JSON/Markdown/HTML/PDF render pipeline |
| Scope and authorization context | Pinned policy and authorization records exist | Include safe snapshot metadata and explicit "record-only" caveats |
| AI advisory distinction | Advisory runs exist and are advisory-only | Reports must label and isolate provider/advisory content |
| Human approval history | Phase 4 review decisions and Phase 3/2 decisions exist | Include sanitized lifecycle, risk-acceptance, authorization, and review history |
| Evidence and provenance | Sanitized metadata and source lineage exist | Include evidence counts/provenance and never expose raw data |
| Final reporting claims | Proposal asks for reports; no verification claim exists | Reports state observation/import origin, limitations, and whether no independent verification occurred |

Phase 5 adds reporting and governance views. It does not implement recon, scanning, exploitation,
credential testing, active validation, workers, target requests, or report-based execution.

## 3. Phase 5 Objectives and Boundaries

### 3.1 Objectives

- Calculate all dashboard metrics from PostgreSQL records.
- Support date, target, assessment type, and assessment-status filters.
- Preserve assessment completion snapshots.
- Compare exactly two assessment records and classify stable findings.
- Add immutable report records and sanitized downloadable report formats.
- Keep the current modular monolith and existing user/migration architecture.
- Preserve strict audit and correlation behavior for reporting and access.

### 3.2 Explicit boundaries

Phase 5 will not:

- Contact targets or resolve DNS names.
- Crawl or browse applications.
- Run ZAP, Nuclei, Playwright, custom probes, or credentials.
- Execute exploit, authorization, or payload tests.
- Dispatch Celery/jobs or create active-test tasks.
- Interpret a report or review decision as evidence of target verification.
- Store raw HTTP requests/responses, credentials, cookies, or binary evidence.
- Imply that synthetic fixtures or authorized imports are independently validated.

## 4. Database Design

A new forward-only migration is required:
`20261204_0005_dashboard_history_reports.py`, with `down_revision = "0004_security_intelligence"`.
No earlier migration will be modified.

### 4.1 `assessment_snapshots`

Append-only state snapshot created:

- On assessment completion.
- On report generation for an assessment, where a completed assessment snapshot may be required.
- As a migration backfill for already-completed assessments, if the migration can derive stable
  aggregate data without rewriting current assessment rows.

| Column | Design |
|---|---|
| `id` | UUID primary key |
| `assessment_id` | UUID, FK restricted or cascade per lifecycle policy |
| `snapshot_version` | Positive integer |
| `captured_at` | UTC timestamp |
| `assessment_status` | Snapshot enum/string |
| `assessment_type` | Snapshot enum/string |
| `target_id` / `scope_policy_id` | IDs from the assessment at capture |
| `scope_policy_version` | Snapshot integer |
| `aggregate_payload` | JSONB sanitized counts, severity/status/provenance/CVSS/confidence distributions |
| `timeline_payload` | JSONB sanitized lifecycle timestamps and actors where available |
| `source_hash` | SHA-256 hash of canonical snapshot payload |
| `created_by` | User FK |

Constraints:

- Positive `snapshot_version`.
- Unique `(assessment_id, snapshot_version)`.
- JSONB payload size bounded before persistence.
- No raw finding text, evidence prose, secrets, authorization documents, or AI prompts.

Multiple snapshots are allowed. Re-computing report data must never update an older snapshot.

### 4.2 `assessment_finding_snapshots`

Immutable finding state associated with an assessment snapshot.

| Column | Purpose |
|---|---|
| `id` | UUID primary key |
| `assessment_snapshot_id` | Parent snapshot |
| `finding_id` | Nullable source finding reference |
| `fingerprint` | Stable normalized or deterministic fallback fingerprint |
| `title`, `category`, `affected_component` | Sanitized bounded metadata |
| `severity`, `status`, `risk_priority`, `risk_score` | Snapshot values |
| `origin` | `synthetic_fixture` or `authorized_import` |
| `cvss_vector`, `cvss_score`, `cvss_severity`, `cvss_version` | Latest stored CVSS at snapshot time |
| `confidence`, `confidence_basis` | Snapshot confidence metadata |
| `remediation_guidance` | Sanitized bounded remediation text |
| `captured_at` | UTC timestamp |

Indexes:

- `(assessment_snapshot_id, fingerprint)`
- `(fingerprint)`
- `(severity, status)`

The source fingerprint preference is:

1. `finding_sources.fingerprint` for imported/normalized source identity.
2. A versioned canonical fallback SHA-256 derived from assessment ID, category, title,
   affected component, origin, and normalization version.

No fallback may silently merge findings of different origin or assessment.

### 4.3 `assessment_comparisons`

Server-created result linking two assessment snapshot IDs.

| Column | Purpose |
|---|---|
| `id` | UUID primary key |
| `baseline_assessment_id` | Earlier/comparison reference |
| `current_assessment_id` | Later/comparison reference |
| `baseline_snapshot_id` | Exact immutable baseline |
| `current_snapshot_id` | Exact immutable current snapshot |
| `result_payload` | JSONB classification and severity/risk changes |
| `result_hash` | Canonical SHA-256 of result payload |
| `calculated_by` | User |
| `calculated_at` | UTC timestamp |

Result payload classes:

- `new`
- `persistent`
- `remediated`
- `accepted_risk`
- `false_positive`
- `severity_changed`
- `risk_score_changed`
- `cvss_changed`
- `origin_changed` (never silently reclassified; normally a data-integrity warning)

Persistence is optional for cached/reproducible comparisons; before persistence, the service must
verify both snapshots and that cross-assessment exposure is permitted.

### 4.4 `report_records`

Logical report record.

| Column | Purpose |
|---|---|
| `id` | UUID primary key |
| `assessment_id` | Assessment FK |
| `report_type` | `technical`, `executive`, `remediation`, or `full` |
| `format` | `pdf`, `html`, `json`, or `markdown` |
| `template_version` | Renderer/template version |
| `snapshot_id` | Exact assessment snapshot used |
| `status` | `generating`, `completed`, `failed` |
| `parameters_payload` | Bounded normalized report options |
| `canonical_payload_hash` | SHA-256 for reproducibility |
| `created_by` | User |
| `completed_at` / `expires_at` | Lifecycle timestamps |

No report may reference mutable current findings as the sole source after report generation.
Failed report attempts record only bounded reasons and do not persist report body/error traces.

### 4.5 `report_artifacts`

Optional artifact metadata. It is not a binary evidence table.

| Column | Purpose |
|---|---|
| `id` | UUID primary key |
| `report_id` | Report FK |
| `mime_type` | Allowlisted MIME |
| `storage_key` | Storage adapter key or opaque object ID |
| `byte_size` | Bounded generated size |
| `sha256` | Artifact integrity |
| `created_at` | UTC timestamp |

The storage key and bytes are server-side. URLs are not signed until requested and must expire.

### 4.6 Migration constraints

- Additive and forward-only.
- Add PostgreSQL indexes for dashboard date/status/severity/report timestamps.
- Backfill only aggregate/snapshot-safe metadata, never claim verification.
- Add check constraints for positive snapshot versions, hash lengths, allowed formats/types,
  and bounded artifact size.
- No raw report body column and no evidence binary/bytea column.

## 5. API Specifications

All routes use `/api/v1`, JWT authentication, Pydantic schemas, role dependencies, correlation
IDs, and sanitized audit metadata. Existing error envelopes apply.

### 5.1 Dashboard

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `GET` | `/dashboard/summary` | All authenticated | Database-derived totals and distributions |
| `GET` | `/dashboard/trends` | All authenticated | Daily/weekly/monthly finding/risk activity within date bounds |
| `GET` | `/dashboard/recent-assessments` | All authenticated | Recent assessments, bounded and paginated |
| `GET` | `/dashboard/recent-findings` | All authenticated | Recent findings, bounded and paginated |
| `GET` | `/dashboard/remediation-progress` | All authenticated | Open/triaged/remediated/accepted/false-positive remediation totals |

Shared filters:

- `date_from`, `date_to`
- `target_id`
- `assessment_type`
- `assessment_status`
- `finding_status`
- `finding_severity`
- `origin`
- `limit`, `offset`

`summary.total_assessments` means stored assessment records. `summary.total_findings` means stored
finding records. No demo, mock, or synthetic production statistic is fabricated.

Required CVSS distribution fields use canonical latest score bands:

- none: 0
- low: 0.1-3.9
- medium: 4.0-6.9
- high: 7.0-8.9
- critical: 9.0-10.0

If no CVSS record exists, the finding is `not_scored`, not zero. Confidence distribution comes from
the latest confidence record. No AI result is allowed to confirm confidence.

### 5.2 Assessment history

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `GET` | `/assessments/history` | All authenticated | Filtered/paginated historical assessment summaries |
| `GET` | `/assessments/{assessment_id}/history` | All authenticated | Lifecycle and snapshot timeline |
| `GET` | `/assessments/{assessment_id}/snapshots` | All authenticated | Immutable snapshot metadata |
| `GET` | `/assessment-snapshots/{snapshot_id}` | All authenticated | Sanitized snapshot detail |

Filters:

- date range
- target
- type
- status
- completion/cancellation timestamps
- search

History must never rewrite assessment or finding values. Existing mutable records remain separate
from snapshots.

### 5.3 Comparison

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/assessments/compare` | All authenticated | Calculate and optionally persist a comparison |
| `GET` | `/assessment-comparisons/{comparison_id}` | All authenticated | Retrieve immutable comparison |

Payload:

```json
{
  "baseline_assessment_id": "uuid",
  "current_assessment_id": "uuid",
  "baseline_snapshot_id": "uuid|null",
  "current_snapshot_id": "uuid|null",
  "persist": false
}
```

Rules:

- Both assessments must be accessible to the caller.
- At least one finding state may be compared only if both snapshots exist.
- By default, select the latest snapshot at or before each assessment completion timestamp.
- Neither snapshot may be overwritten.
- Cross-target comparisons require an explicit `allow_cross_target` field defaulting to false.
- An ambiguous or missing fingerprint produces `unmatched`, not a silent merge.

### 5.4 Reports

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/assessments/{assessment_id}/reports` | `admin`, `analyst` | Create report request from a snapshot |
| `GET` | `/reports` | All authenticated | Paginated report records |
| `GET` | `/reports/{report_id}` | All authenticated | Report metadata and status |
| `GET` | `/reports/{report_id}/content/{format}` | All authenticated | Download/render approved format |
| `DELETE` | `/reports/{report_id}` | `admin` | Retire report and artifact access |

Report formats are allowlisted. One report request produces one snapshot-bound logical report.
Generation is synchronous initially unless a separately approved queue/worker phase is introduced.
No report endpoint performs assessment data collection.

Report access must verify that the assessment and snapshot are accessible. Denials are strictly
audited. Expired artifacts return 410; missing artifacts return 404.

## 6. Report Render and Snapshot Architecture

### 6.1 Shared service contract

Create a `ReportService` that:

1. Validates assessment access and report options.
2. Creates or selects an immutable snapshot.
3. Minimizes and sanitizes the report data document.
4. Produces canonical JSON for deterministic hashing.
5. Dispatches to a format-specific renderer behind a shared interface.
6. Records artifact metadata and strict audit events.

Suggested interface:

```python
class ReportRenderer(Protocol):
    format: ReportFormat

    def render(self, document: ReportDocument) -> bytes:
        ...
```

Renderers:

- `JsonReportRenderer`: canonical JSON, sorted keys, UTC timestamps.
- `MarkdownReportRenderer`: bounded escaped Markdown.
- `HtmlReportRenderer`: server Jinja template, autoescape, CSP-friendly asset references.
- `PdfReportRenderer`: generate from the approved HTML template using a pinned renderer.

Implementation dependencies must be added through the normal dependency manifest. Proposed libraries
are Jinja2 for HTML/Markdown templates and a pinned PDF engine; a final renderer must be chosen
without shelling out to untrusted binaries or accepting HTML from users. PDF must not fetch
external fonts, images, or URLs.

### 6.2 Storage adapter

Add a `ReportArtifactStore` interface with implementations:

- Development/local filesystem adapter protected by an allowlisted storage root.
- Future PostgreSQL/object-storage adapter selected by configuration.

No API response exposes an artifact's storage path. Upload/download routes remain server-mediated.

### 6.3 Report document sections

Every report includes:

- Title, report type, template version, generated time.
- Assessment metadata and immutable snapshot time.
- Target display name and pinned scope-policy summary.
- Authorization reference summary and validity state.
- Assessment methodology and explicit record-only limitations.
- Executive summary for executive/full reports.
- Severity/status/risk-priority distributions.
- Findings summary.
- Latest CVSS vector, score, severity, confidence, and confidence basis.
- Sanitized evidence metadata and provenance counts.
- Source lineage and fingerprint metadata.
- Remediation recommendations.
- Risk acceptance records and rationale where permitted.
- Human review history and decision records.
- Assessment timeline.
- Origin/provenance legend:
  - synthetic fixture
  - authorized import
  - CVSS server calculation
  - local/deterministic or external AI advisory
- Limitations and exclusions.

Report types do not alter provenance facts. An executive report summarizes findings; it must not
remove the limitations section.

### 6.4 Verification language controls

The report renderer must use a finding-status/verification map:

- Synthetic fixture: "simulated or synthetic record; not independently verified"
- Authorized import: "imported record; verification status reflects the supplied source"
- Confirmed confidence: "confirmed by the platform's recorded confidence basis; not an independent
  claim unless the evidence and source explicitly support it"
- Advisory: "AI/provider-generated suggestion; no finding or test status is altered"

A report must not state "vulnerability verified" merely because a finding exists or a snapshot was
generated.

### 6.5 Sanitization

- Reuse `sanitize_string()` and `sanitize_mapping()`.
- Reject raw HTTP/status lines, sensitive headers, credentials, cookies, tokens, private keys,
  secrets, binary markers, and unsafe URLs.
- Redact or omit report option values that can contain secrets.
- Escape HTML/Markdown/JSON field content.
- Preserve only bounded identifier, enum, count, timestamp, and assessment metadata in audit logs.

## 7. Frontend Architecture

### 7.1 Routes

| Route | Component | Purpose |
|---|---|---|
| `/dashboard` | `DashboardPage` replacement/extension | Canonical analytics dashboard |
| `/` | redirect to `/dashboard` | Preserve existing entry URL |
| `/assessment-history` | `AssessmentHistoryPage` | Paginated/filterable history |
| `/assessment-history/:id` | `AssessmentHistoryDetailPage` | Timeline and snapshots |
| `/assessments/compare` | `AssessmentComparisonPage` | Compare two assessment snapshots |
| `/reports` | `ReportsPage` | Report list and generation |
| `/reports/:id` | `ReportDetailPage` | Metadata and format downloads |

Existing `/assessments/:id` remains the live assessment record view.

### 7.2 Dashboard components

Create focused components:

- `DashboardFilterBar`
- `MetricCard`
- `AssessmentStatusChart`
- `FindingSeverityChart`
- `CvssDistributionChart`
- `ConfidenceDistributionChart`
- `FindingStatusChart`
- `RiskTrendChart`
- `RemediationProgress`
- `AssessmentActivityList`
- `RecentAssessmentsTable`
- `RecentFindingsTable`

Reuse:

- `Card`, `Badge`, `DataTable`, `SkeletonBlock`, `ErrorState`, `PermissionDenied`
- React Query
- Existing Recharts patterns
- Existing Phase 3/4 types and API error handling

### 7.3 Comparison UI

- Two assessment selectors restricted to completed assessment IDs.
- Optional snapshot selectors.
- Cross-target comparison opt-in.
- Summary cards for new/persistent/remediated/accepted/false-positive findings.
- Severity/risk/CVSS change table.
- Provenance column and capture timestamps.
- Empty, loading, ambiguous, forbidden, and API error states.

### 7.4 Reports UI

- Assessment and report type selectors.
- Format multi-select or format-specific action.
- Snapshot selector with latest snapshot indicated.
- Generation confirmation showing that reports are derived from stored records only.
- Status, template version, generated time, format, and checksum display.
- Download action through a server-mediated route.
- Forbidden and expired-artifact states.
- Analyst/admin generation controls; viewer read-only.

No frontend PDF generation is required. No report content is generated from unsanitized browser
input.

### 7.5 Navigation

Update `navigation.ts`:

- `/dashboard` replaces `/` as the canonical analytics page.
- `/assessment-history` becomes Phase 5 implemented.
- `/reports` becomes Phase 5 implemented.
- `/approvals`, `/reconnaissance`, `/assets`, `/web-assessment`, `/api-assessment`, `/history`,
  `/settings` remain their existing Phase/future status until separately approved.

## 8. RBAC and Audit

### 8.1 Role matrix

| Action | Viewer | Analyst | Admin |
|---|---|---|---|
| View dashboard and metrics | Yes | Yes | Yes |
| Filter dashboard by permitted records | Yes | Yes | Yes |
| View assessment history/snapshots | Yes | Yes | Yes |
| Create comparison | Yes | Yes | Yes |
| View comparison | Yes | Yes | Yes |
| View report records | Yes | Yes | Yes |
| Download report | Yes | Yes | Yes |
| Generate report | No | Yes | Yes |
| Delete/retire report | No | No | Yes |
| Modify historical snapshot/finding | No | No | No |
| Trigger target activity | No | No | No |

Backend role dependencies are authoritative. Frontend controls are only UX affordances.

### 8.2 Audit events

Use strict audit where required to prevent report generation/access success without accountability.

Examples:

- `dashboard.viewed`
- `assessment.history.viewed`
- `assessment.snapshot.created`
- `assessment.comparison.created`
- `assessment.comparison.denied`
- `report.requested`
- `report.generation.succeeded`
- `report.generation.failed`
- `report.accessed`
- `report.access.denied`
- `report.retired`

Audit metadata must contain only:

- report/snapshot/comparison IDs
- format/type/template version
- assessment/target IDs
- counts and bounded status values
- correlation ID
- actor
- outcome

Audit metadata must not contain report text, finding descriptions, CVSS bases, AI output, evidence
prose, secret values, or raw filter/search strings.

## 9. Multi-Agent Workstream Ownership

The lead agent owns shared contracts, migration naming, API schemas, date semantics, snapshot
fingerprints, and integration gates. Workstreams may implement independently only after M0.

| Workstream | Ownership |
|---|---|
| 1. Dashboard analytics | SQL aggregation repository/service, trend/band logic, dashboard API schemas |
| 2. History and comparison | Snapshot models/migration, immutable snapshot repository, fingerprint/classification |
| 3. Reporting architecture | Report data document, renderer protocol, storage adapter, renderer implementations |
| 4. Backend APIs and database | Migration, models, schemas, route registration, role/audit integration |
| 5. Frontend dashboard/reporting | Phase 5 routes, types, React Query hooks, charts, tables, forms, states |
| 6. RBAC, audit, documentation | Permission matrix, strict audit events, API/UI docs, sanitization checks |
| 7. Lead architecture and integration | Shared DTO freeze, repository/service boundaries, merge sequencing, regression gate |

Workstreams must not independently change existing assessment/finding transition semantics or
Phase 4 provider behavior.

## 10. Milestones and Dependency Gates

### M0 - Contracts and migration gate

- Freeze Pydantic response and frontend TypeScript contracts.
- Freeze date filters and pagination defaults.
- Approve migration `0005`.
- Approve snapshot/fingerprint and CVSS confidence rules.
- Define report template versions and artifact storage adapter.

Exit: shared schemas, migration design, and ownership review pass.

### M1 - Snapshot foundation

- Add migration models/repositories.
- Implement snapshot creation and backfill strategy.
- Preserve finding source fingerprints.
- Add snapshot integrity hash and constraints.

Exit: completed assessment snapshots, zero mutation of historical data.

### M2 - Dashboard analytics

- Implement PostgreSQL aggregation endpoints.
- Add trend/date aggregation and CVSS/confidence bands.
- Add recent assessments/findings/remediation progress.
- Use actual stored records and no defaults disguised as production data.

Exit: aggregate API tests pass and charts match database counts.

### M3 - History and comparison

- Implement history/snapshot APIs.
- Implement comparison classifications.
- Add immutable comparison persistence.
- Add cross-target/role/ambiguous-fingerprint defenses.

Exit: new/persistent/remediated/severity/risk/CVSS classifications pass PostgreSQL tests.

### M4 - Reporting architecture

- Implement report data document and canonical hash.
- Implement JSON, Markdown, HTML, and PDF renderers.
- Implement artifact storage adapter and expiry.
- Add report records/access/generation audit events.

Exit: all four formats generate, sanitize, and download safely from snapshots.

### M5 - Frontend integration

- Replace/extend dashboard and add history/comparison/report routes.
- Add filters, pagination, loading/empty/error/403 states.
- Add role-aware controls and provenance labels.
- Add navigation updates.

Exit: UI tests and local browser integration pass for admin/analyst/viewer.

M5 is complete only after M1-M4 integration tests pass.

## 11. Testing and Acceptance Criteria

### 11.1 Backend/PostgreSQL tests

- Dashboard totals match direct PostgreSQL fixture counts.
- Status, severity, origin, CVSS, confidence, and remediation distributions sum correctly.
- Date filters use UTC and inclusive/exclusive boundaries consistently.
- Assessment and target filters do not leak cross-filter mismatches.
- Pagination and invalid filter bounds are tested.
- Snapshot creation does not mutate live rows.
- Snapshot backfill does not fabricate verification or provenance.
- Fingerprint classification handles identical, new, remediated, and ambiguous findings.
- Severity, risk_score, CVSS, confidence, and status changes are classified separately.
- Cross-target comparison requires explicit opt-in.
- Comparison snapshot IDs are exact and immutable.
- Report generation is bound to a snapshot and cannot use mutable live text silently.
- JSON canonicalization and report hashes are deterministic.
- PDF/HTML/Markdown/JSON sanitization rejects unsafe content.
- Report denial, expiry, and missing artifact behavior is audited.
- All report mutations fail closed if strict audit persistence fails.
- Viewer read-only behavior and admin/analyst generation permissions pass.
- Existing Phase 1-4 suites remain passing.

### 11.2 Migration tests

- Upgrade `0004` -> `0005`.
- Downgrade/re-upgrade `0005` after preserving existing Phase 1-4 data.
- Constraint and index verification.
- JSONB snapshot payload bounds and hash constraints.
- Existing completed assessment data remains accessible.
- Backfill never modifies assessment/finding rows.

### 11.3 Frontend/Vitest tests

- Dashboard loading/empty/error/403 states.
- Chart data reflects API values and displays `not_scored` correctly.
- Date and role filters.
- History pagination and snapshot detail.
- Comparison loading, ambiguous, cross-target, empty, and forbidden states.
- Report generation by admin/analyst and denied viewer controls.
- Report download and expired/missing artifact states.
- Provenance and advisory labels are visible.
- TypeScript and route correctness.

### 11.4 Integration/security verification

- Browser-to-backend connectivity for dashboard/history/comparison/report routes.
- Login, session persistence, logout, and role checks.
- PostgreSQL connectivity and actual metric correctness.
- Audit persistence for read/generation/denial/retirement events.
- No report decision or download calls a target or creates a task.
- No outgoing target/network request appears in renderer/storage/report code.
- Reports never expose secrets or raw sensitive metadata.
- PDF output contains no external fetched resources or active scripts.
- HTML output escapes all finding/report text.

### 11.5 Acceptance criteria

- All displayed metrics are traceable to PostgreSQL queries.
- No dashboard number is a constant or fabricated sample in production.
- Historical snapshots preserve exact values and timestamps.
- Comparisons use stable fingerprints and never silently merge origin/assessment mismatch.
- Reports are sanitized and clearly label synthetic/imported/advisory content.
- Report formats share one snapshot-bound data model.
- RBAC is enforced on backend routes.
- Audit events and correlation IDs are present for relevant operations.
- Existing migrations and Phase 1-4 behavior remain unchanged.
- No real-target functionality is introduced.

## 12. Dependencies and Risks

### 12.1 Proposed dependencies

- Backend: existing FastAPI/Pydantic/SQLAlchemy; Jinja2/HTML escaping; a pinned server-side PDF
  renderer; optional object-storage SDK behind an interface.
- Frontend: existing React, React Query, Recharts, React Router, and Tailwind.
- Data: PostgreSQL JSONB, PostgreSQL aggregates, and existing UUID/timestamp conventions.

No dependency is added during planning.

### 12.2 Risks

| Risk | Mitigation |
|---|---|
| Snapshot interpreted as verification | Explicit origin/status labels and "record-only" report limitations |
| Mutable finding state corrupts history | Append-only snapshots and exact snapshot IDs |
| False deduplication | Origin-separated fingerprints, ambiguity class, and no silent merge |
| CVSS/Severity/Risk conflation | Separate fields and distribution bands in APIs/UI |
| Secrets in reports/audit | Existing sanitization, bounded payloads, strict allowlists |
| Cross-assessment data leakage | Snapshot-level assessment access checks and explicit cross-target opt-in |
| PDF or HTML unsafe rendering | Server template escaping, pinned renderer, external resource disabled |
| Large report payload/DoS | Snapshot payload limits, report size limits, pagination, artifact expiry |
| Report format drift | Shared `ReportDocument` model and canonical template/version/hash |
| Report storage loss | Storage adapter, artifact hash/size, report lifecycle, no signed key exposure |
| Dashboard performance | Database aggregates, indexes, bounded date ranges, React Query caching |
| Scope policy changes | Reuse pinned policy snapshot IDs and versions |
| Misleading trend data | Trend windows and source timestamps are clearly labeled |

## 13. Deferred Features

The following remain outside Phase 5:

- Reconnaissance, crawling, target DNS/HTTP clients, ZAP/Nuclei integrations.
- Exploit execution or reproduction, credential attacks, destructive testing, and denial of service.
- Assessment workers, queues, run control, pause/cancel/timeout, active validation.
- Advanced asset/endpoint inventory.
- Continuous assessment or scheduled dashboard refresh.
- Cross-tenant/project authorization.
- Encrypted credential storage.
- External AI provider integrations and AI-generated report claims.
- Signed/externally hosted report systems.
- Advanced scheduled report delivery or email.
- Portfolio benchmarking across organizations.
- GraphQL, WebSocket, CI/CD, and continuous monitoring.

Future target-side phases require separate authorization, scope enforcement, safe profiles,
resource controls, cancellation, and activity-audit design before implementation.

## 14. Documentation Updates

After implementation and verification:

- Update `docs/roadmap.md` with actual Phase 5 status.
- Update `docs/architecture/database-design.md` with migration `0005`.
- Add dashboard/history/report API documentation.
- Update frontend governance/UI documentation.
- Add report snapshot/renderer/storage documentation.
- Record test counts and known limitations only after independent verification.
- Add Phase 5 completion report with exact implemented/deferred distinctions.

The original proposal remains the product intent, but the Phase 5 plan does not turn that proposal
into a claim that real target assessments, active validation, or report verification are currently
implemented.
