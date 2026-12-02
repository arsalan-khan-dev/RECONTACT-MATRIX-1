# Phase 3 Milestone 3 — Findings, Synthetic Evidence & Risk Summary API

## Overview

Phase 3 Milestone 3 implements application-level CRUD, status workflow governance, risk acceptance, inert synthetic evidence metadata management, and database-aggregated risk summaries for **ReconTact Matrix**.

**Synthetic-Only Boundary:** All records managed by these endpoints are strictly synthetic/simulated assessment artifacts. No real target probing, scanning, crawling, DNS resolution, or outbound HTTP requests are performed.

---

## Endpoints

### Findings

| Method | Path | Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/findings` | `admin`, `analyst`, `viewer` | List paginated synthetic findings with optional `assessment_id`, `target_id`, `severity`, `status`, `category`, and `search` filters. |
| `POST` | `/api/v1/assessments/{assessment_id}/findings` | `admin`, `analyst` | Create a synthetic finding on a non-terminal assessment (`draft`, `pending_approval`, `approved`, or `in_progress`). |
| `GET` | `/api/v1/findings/{finding_id}` | `admin`, `analyst`, `viewer` | Retrieve finding detail including attached `evidence_items`. |
| `GET` | `/api/v1/evidence/{evidence_id}` | `admin`, `analyst`, `viewer` | Retrieve one sanitized synthetic evidence metadata record. |
| `PATCH` | `/api/v1/findings/{finding_id}` | `admin`, `analyst` | Update finding metadata (`severity` override is `admin`-only; non-admin attempts return `403` and emit `finding.severity_change_denied`). |
| `POST` | `/api/v1/findings/{finding_id}/status` | `admin`, `analyst` | Transition finding status. Transitioning to `accepted_risk` is `admin`-only and requires `risk_rationale` (>= 10 characters). |

### Synthetic Evidence Metadata

| Method | Path | Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/findings/{finding_id}/evidence` | `admin`, `analyst` | Attach inert, sanitized synthetic evidence metadata to a finding on a non-terminal assessment. Types are `synthetic_observation`, `configuration_note`, `header_snapshot`, and `schema_reference`; provenance must be `documentation_example`, `manual_simulation`, `synthetic_dataset`, `synthetic_fixture`, or `test_harness`. Computes a canonical SHA-256 `integrity_hash` when `generate_integrity_hash` is `true`. |
| `PATCH` | `/api/v1/evidence/{evidence_id}` | `admin`, `analyst` | Update evidence metadata and recompute `integrity_hash` if previously generated. |
| `DELETE` | `/api/v1/evidence/{evidence_id}` | `admin`, `analyst` | Delete synthetic evidence metadata from a non-terminal assessment. |

### Risk Summary Aggregation

| Method | Path | Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/risk-summary` | `admin`, `analyst`, `viewer` | Return database-aggregated counts (`total_findings`, `total_evidence`, `accepted_risk_count`, `by_severity`, `by_status`, `by_priority`) optionally filtered by `target_id` and/or `assessment_id`. |

---

## Status Transitions & Governance

Allowed transitions enforced by `FindingService`:

- `open` -> `triaged`
- `triaged` -> `remediated`, `false_positive`, `accepted_risk`
- `remediated` -> `open`
- `false_positive` -> `open`
- `accepted_risk` -> *(terminal)*

### Risk Acceptance Rules

1. Only `admin` users may transition a finding to `accepted_risk`. Non-admin attempts return `403 Forbidden` and emit a `finding.risk_accept_denied` audit log (`outcome = denied`).
2. `risk_rationale` is mandatory and must be at least 10 characters after sanitization (`422` otherwise). The rationale is retained on the finding; audit metadata records only its length.
3. On acceptance, `reviewed_by` and `reviewed_at` are recorded and `finding.risk_accepted` is audited.

---

## Audit & Sanitization

All finding and evidence mutations use `AuditService(..., strict=True)` so operations fail closed if audit persistence fails. Denied severity overrides and risk-acceptance attempts are also strictly audited. User-provided finding labels, prose, evidence descriptions, and risk rationales pass through `sanitize_string()` to redact credential patterns. Evidence provenance is allowlisted to synthetic and test-only sources. Hashes are computed only over canonical sanitized evidence metadata; no binary evidence or raw requests/responses are accepted.

## Validation and Verification

- Finding risk scores are optional decimals bounded to `0.0..10.0`; priorities are `p1` through `p4`. Admins may override severity; analysts may manage other permitted synthetic metadata.
- Evidence references are safe metadata identifiers and unique per finding. Evidence types and provenance are allowlisted. When requested, the SHA-256 digest covers canonical, sanitized metadata only; metadata updates recompute an existing hash.
- Finding creation and evidence mutations are blocked for completed or cancelled assessments. Risk summary filters are applied by the database query and remain subject to authenticated read access.
- Audit events contain identifiers and safe event metadata, not finding/evidence prose or risk rationale contents. Correlation IDs are propagated by the existing request/audit infrastructure.
- M5 verification passed the PostgreSQL-backed API suite (38 backend tests) and a local authenticated workflow exercising filtering, analyst/admin/viewer permissions, risk acceptance, evidence sanitization/hash/uniqueness/CRUD, summary aggregation, audit persistence, and terminal-assessment restrictions. No external targets were contacted.
