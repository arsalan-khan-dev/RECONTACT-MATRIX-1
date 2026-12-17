# User Guide Verification Report

**Date:** 2026-12-16
**Deliverable:** `docs/USER_GUIDE.md`

## Chapters Completed

- Chapter 1: Introduction - completed
- Chapter 2: Application Setup and Login - completed
- Chapter 3: Dashboard - completed
- Chapter 4: Sidebar and Navigation - completed
- Chapter 5: User Roles and Permissions - completed
- Chapter 6: Targets & Scope - completed
- Chapter 7: Assessments - completed
- Chapter 8: Assessment Runs - completed
- Chapter 9: Reconnaissance - completed
- Chapter 10: Assets & Endpoints - completed
- Chapter 11: Web Assessment - completed
- Chapter 12: API Assessment - completed
- Chapter 13: Findings - completed
- Chapter 14: Security Intelligence - completed
- Chapter 15: Finding Review Queue - completed
- Chapter 16: Reports - completed
- Chapter 17: Assessment History - completed
- Chapter 18: Assessment Comparison - completed
- Chapter 19: Audit Logs - completed
- Chapter 20: Settings and Operator Workspace - completed
- Chapter 21: Complete Application Workflow - completed
- Chapter 22: Common Problems and Solutions - completed
- Chapter 23: Glossary - completed

## Sidebar Menu Items Inspected

All exact navigation items were inspected in `frontend/src/app/navigation.ts`:

- Dashboard
- Targets & Scope
- Assessments
- Assessment Runs
- Reconnaissance
- Assets & Endpoints
- Web Assessment
- API Assessment
- Findings
- Security Intelligence
- Finding Review Queue
- Reports
- Assessment History
- Assessment Comparison
- Audit Logs
- Settings

## Implementation Verification

### Implemented

- Authentication, logout and optional development registration.
- Workspace selection and workspace membership management.
- Target, scope, authorization and maker-checker workflows.
- Assessment and run lifecycle records.
- Synthetic fixture profiles and controlled-local fixture boundaries.
- Asset and API fixture import.
- Findings, evidence, risk summaries and finding review.
- Structured finding import and server-side CVSS scoring.
- Report generation for PDF, HTML, JSON and Markdown.
- Immutable assessment history and snapshot comparison.
- Audit log filtering and detail inspection.
- Admin/Analyst/Viewer role restrictions.

### Limited

- Reconnaissance imports fixture assets only; it does not perform network discovery.
- Web Assessment provides fixture profiles, not live scanning.
- API Assessment provides OpenAPI, GraphQL SDL, WebSocket and static fixture metadata; it does not perform credential replay or runtime exploit testing.
- Authorized Live uses bounded read-only modules, requires separately approved scope/authorization/run state and an enabled worker/egress configuration.
- Findings and evidence may include synthetic or authorized structured provenance, not unauthorized live vulnerability proof.

### Disabled or Not Available

- ZAP local-fixture and Nuclei local-fixture adapters are disabled in the adapter catalog.
- `authorized.architecture` is governance-only.
- No unrestricted crawler, exploit, brute-force, credential replay or destructive testing workflow is documented as active.
- No live external target activity is instructed in the guide.

## Screenshot Verification

Existing documentation screenshots reviewed:

- `docs/screenshots/acceptance_frontend.png`
- `docs/screenshots/user-guide-login.png`
- `docs/archive/2026-12/first-assessment/evidence/01-login-session-expired.png`

The guide does not claim that any screenshot demonstrates an active external assessment. It documents the pages and UI fields without inventing missing screenshots.

## Documentation Gaps

- No screenshot was fabricated for pages without existing captures.
- The guide does not show real credentials or secrets.
- Live external dispatch instructions are intentionally excluded.
- The guide clearly states that worker activation and target egress require separate responsible operator approval.

## Source Verification

The guide was checked against:

- Frontend navigation and route components.
- Login and Authentication context.
- Dashboard, Targets, Scope, Assessments, Runs, Surface, Findings, Security Intelligence, Reports, History, Comparison, Audit Logs and Settings components.
- Backend API router and role dependencies.
- Assessment run governance and replay prevention.
- Adapter manifests and live execution boundaries.
- Existing setup and deployment guides.

## Safety Confirmation

This guide was created using source and documentation inspection only.

Not performed:

- Application code changes
- Database changes
- Migration changes
- Docker configuration changes
- Environment variable changes
- User account creation or deletion
- Worker activation
- Assessment dispatch or execution
- External target requests
- Commit or push

The two deliverables are documentation-only:

- `docs/USER_GUIDE.md`
- `docs/USER_GUIDE_VERIFICATION_REPORT.md`
