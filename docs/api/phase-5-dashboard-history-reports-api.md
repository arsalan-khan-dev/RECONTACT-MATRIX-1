# Phase 5 Dashboard, History, Comparison, and Report API

All routes are under `/api/v1` and require JWT authentication. The backend remains authoritative
for RBAC. Phase 5 only reads stored governance/finding records and creates reports; it creates no
assessment job or target request.

## Dashboard

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `GET` | `/dashboard/summary` | All authenticated | Database-aggregated assessment/finding/CVSS/confidence metrics |
| `GET` | `/dashboard/trends` | All authenticated | Stored assessment/finding/remediation activity trends |
| `GET` | `/dashboard/recent-assessments` | All authenticated | Paginated recent assessment records |
| `GET` | `/dashboard/recent-findings` | All authenticated | Paginated recent finding records |
| `GET` | `/dashboard/remediation-progress` | All authenticated | Stored remediation status totals |

Dashboard summary accepts date range and assessment/finding filter parameters; recent/list routes
accept `limit` and `offset`. Trends accept date range and granularity. Dates use timezone-aware UTC
values. CVSS `not_scored` means no latest CVSS record exists; it is not a score of zero.

## History and snapshots

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `GET` | `/assessments/history` | All authenticated | Paginated assessment history |
| `GET` | `/assessments/{assessment_id}/history` | All authenticated | Assessment lifecycle/timeline |
| `GET` | `/assessments/{assessment_id}/snapshots` | All authenticated | Snapshot metadata |
| `GET` | `/assessment-snapshots/{snapshot_id}` | All authenticated | Exact snapshot and finding-state detail |

Snapshots are append-only and never rewritten when current findings change.

## Comparison

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/assessments/compare` | All authenticated | Compare exact baseline/current snapshots |
| `GET` | `/assessment-comparisons/{comparison_id}` | All authenticated | Retrieve a persisted comparison |

The comparison identifies new, persistent, remediated, accepted-risk, false-positive,
severity/risk/CVSS, origin, and unmatched findings. Missing or ambiguous fingerprints remain
unmatched. Cross-target comparisons require explicit opt-in.

## Reports

| Method | Route | Roles | Purpose |
|---|---|---|---|
| `POST` | `/assessments/{assessment_id}/reports` | Admin/Analyst | Generate a completed-assessment snapshot-bound report |
| `GET` | `/reports` | All authenticated | List report records |
| `GET` | `/reports/{report_id}` | All authenticated | Retrieve report metadata |
| `GET` | `/reports/{report_id}/content/{format}` | All authenticated | Server-mediated sanitized artifact download |
| `DELETE` | `/reports/{report_id}` | Admin | Retire report and artifact |

Allowed formats are `pdf`, `html`, `json`, and `markdown`. Current report eligibility is completed
assessments only. Reports contain provenance/limitations and must not claim real-world verification
for synthetic fixtures or imported records.

## Security and audit

- Report text and audit metadata are sanitized.
- Artifact downloads verify stored SHA-256 integrity.
- Report access/generation/retirement and denied operations are audited with correlation IDs.
- Viewer role is read-only.
- No endpoint executes a target request, scan, exploit, credential test, or validation worker.
