# Phase 5 Dashboard, History, Comparison, and Reporting UI

Phase 5 adds:

- `/dashboard`: database-derived metrics, charts, recent assessments/findings, and remediation
  progress.
- `/assessment-history`: paginated stored assessment history.
- `/assessment-history/:id`: lifecycle and immutable snapshot versions.
- `/assessments/compare`: exact-snapshot comparison with provenance and unmatched findings.
- `/reports`: report generation and lifecycle.
- `/reports/:id`: report metadata and server-mediated downloads.

The UI reuses React Query, Recharts, routing, `Card`, `DataTable`, loading/empty/error states,
and role-aware permission components.

Viewers may read permitted dashboards, history, comparisons, and reports. Analysts and admins may
generate reports. Only admins may retire reports. Backend authorization remains authoritative.

UI labels distinguish synthetic fixtures, authorized imports, legacy/unknown provenance, CVSS,
confidence, advisory content, and limitations. It does not present a report or snapshot as proof
of real-world target testing.
