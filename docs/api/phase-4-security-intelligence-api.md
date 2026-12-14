# Phase 4 Security Intelligence & Review API

Phase 4 adds provenance-aware finding records, CVSS/confidence assessments, advisory records, and
human review. All routes are under `/api/v1`. The security-intelligence routes below are
record-only; an authorized HTTPS configuration request can be created only through the separate
assessment-run workflow after its authorization, scope, and maker-checker requirements pass.
Authentication and backend role checks are authoritative.

## Assessment Authorization Records

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/assessments/{assessment_id}/authorizations` | `analyst` | Submit exact hostnames, purpose, validity, and evidence metadata for independent review. Creates a record only. |
| `GET` | `/assessments/{assessment_id}/authorizations` | All authenticated roles | List authorization-record state and safe metadata for the assessment. |
| `POST` | `/authorizations/{authorization_id}/review` | `admin` | Independently approve or reject a record and verify or reject ownership. |
| `POST` | `/authorizations/{authorization_id}/revoke` | `admin` | Revoke a pending or approved record with a meaningful reason. |

An Analyst must submit the authorization; a distinct Admin must review it and verify ownership.
The metadata references authorization evidence but does not independently prove legal authority.
An approved record alone does not dispatch network work: the exact HTTPS hostname must also be in
the approved, version-pinned scope policy, and a separate run approval is required. Revocation or
expiry prevents use by later runs and is revalidated by the worker before a request.

## Finding Import and Provenance

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/finding-import-batches` | `admin`, `analyst` | Submit a bounded JSON batch with origin `synthetic_fixture` or `authorized_import`. |
| `GET` | `/finding-import-batches/{batch_id}` | All authenticated roles | Retrieve batch totals and created/linked counts. Invalid records reject the entire request; rejected-row details are not persisted. |
| `GET` | `/findings/{finding_id}/sources` | Authenticated roles with finding access | List source lineage and normalization/fingerprint metadata. |

Each import record must have a stable source record ID and the normalized finding fields. An
`authorized_import` must reference an approved, valid authorization record associated with the
same assessment. The API accepts structured records only: it does not fetch URLs, accept binary
uploads, or accept raw request/response exchanges, credentials, or tokens. Repeated source IDs are
idempotent. Exact duplicates add provenance without replacing existing finding state; ambiguous
matches are not silently merged.

An import record may include up to 20 metadata-only evidence entries using the existing evidence
types. They retain the import origin and source name. Evidence references must be safe identifiers;
descriptions containing raw HTTP request/status lines or sensitive headers are rejected. Optional
integrity hashes are computed from canonical metadata only. The existing Phase 3 evidence CRUD
routes remain synthetic-only.

Informational imports may use `confidence: "confirmed"` when evidence metadata is attached, but
they must not include a CVSS vector. Confirmed vulnerability imports and confirmed CVSS assessments
remain restricted to Administrators.

## CVSS and Confidence

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `GET` | `/findings/{finding_id}/scores` | Authenticated roles with finding access | List versioned CVSS/confidence assessments. |
| `POST` | `/findings/{finding_id}/scores` | `admin`, `analyst` | Validate a CVSS v3.1 base vector and record the server-calculated result and confidence. |

The backend calculates the CVSS base score from a validated vector. CVSS is separate from the
Phase 3 finding severity, `risk_priority`, and contextual `risk_score` (0.0–10.0). Analysts may not set confidence to `confirmed`; an administrator must provide a confidence basis
and the finding must have attached evidence metadata. AI output cannot confirm a finding.

## Advisory Intelligence

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/findings/{finding_id}/intelligence-runs` | `admin`, `analyst` | Request an advisory record based on minimized, sanitized finding data. |
| `POST` | `/findings/{finding_id}/gemini-assistance` | `admin`, `analyst` | Generate a Google Gemini-only explanation and remediation recommendation from stored finding, assessment, CVSS, and evidence data. |
| `POST` | `/assessments/{assessment_id}/gemini-summary` | `admin`, `analyst` | Summarize the selected assessment and its stored findings (maximum 50 findings). |
| `GET` | `/findings/{finding_id}/intelligence-runs` | Authenticated roles with finding access | List advisory runs. |
| `GET` | `/intelligence-runs/{run_id}` | Authenticated roles with finding access | Retrieve a validated result and its provider provenance. |

Results are advisory, preserve the original finding, and cannot change finding state, accept risk,
alter scope, or initiate target interaction. The Gemini endpoints send minimized existing records
to Google's Gemini API; the response labels generated explanations separately from the unchanged
application source records, which Gemini does not independently verify. The existing deterministic
local advisory remains an offline, non-AI option. Gemini errors
are returned through the standard API error envelope; missing configuration, exhausted keys,
shared quota, provider outages, and malformed responses do not fabricate successful output. See
the [Gemini integration guide](../guides/gemini-integration.md) for backend-only secrets,
multi-key rotation, cooldowns, and shared quota behavior.

## Record-Only Review Queue

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/findings/{finding_id}/review-items` | `admin`, `analyst` | Submit an allowlisted recommendation record. |
| `GET` | `/review-items` | Authenticated roles | Paginated/filterable review queue. |
| `GET` | `/review-items/{review_item_id}` | Authenticated roles | Retrieve recommendation and decision metadata. |
| `POST` | `/review-items/{review_item_id}/decision` | `admin` | Approve or reject a recommendation record with rationale. |

Review items are limited to record-only recommendation kinds. A decision creates no job, task,
worker message, target request, or execution authority. Self-approval is not permitted.

## Roles, Audit, and Error Handling

- **Viewer:** read-only access to permitted records.
- **Analyst:** may submit authorization records, import permitted records, create score/advisory
  records, and submit recommendations.
- **Admin:** may review authorization/recommendation records and perform permitted confidence
  confirmation.
- Backend authorization remains authoritative; denied privileged attempts are audited.
- Mutations use the existing request correlation and strict audit infrastructure. Audit metadata
  contains bounded identifiers, enums, versions, and counts, not raw input, credentials, provider
  prompts, or finding/evidence prose.
- Requests use the existing API error envelope and validation behavior. Callers must handle
  authentication, authorization (`403`), conflict, not-found, and validation responses.

## Compatibility and Boundary

Phase 1–3 routes, finding lifecycle, risk acceptance, and assessment `in_progress` semantics remain
unchanged. No endpoint in this guide starts or stops an assessment run. Google Gemini is the only
external AI provider. Any future target-side
capability requires a separately approved phase, verified authorization and scope enforcement,
fixed safe profiles, bounded resource controls, cancellation, and activity auditing.
