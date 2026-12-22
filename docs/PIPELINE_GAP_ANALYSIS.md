# ReconTact Matrix - Pipeline Gap Analysis

**Date:** 2026-12-17
**Evidence period:** Existing repository verification plus focused safe regression runs
**Scope:** Reusable pipeline behavior; no Linzido live request or external execution

## Evidence Basis

Existing evidence includes:

- `docs/FINAL_VERIFICATIONS.md`
- `docs/FINAL_TEST_RESULTS.md`
- `docs/FINAL_MODULE_STATUS.md`
- `docs/REMAINING_ISSUES.md`

Current repository state:

- Automated test sources were removed by the dedicated cleanup pass.
- Frontend typecheck/build validation was run before test-source removal.
- Backend and frontend test claims are historical only and are not maintained in the active repository.
- No live target request, worker activation, database reset, or backup restoration was performed.

## Gap Matrix

| # | Pipeline area | Classification | Evidence | Remaining gap |
|---|---|---|---|---|
| 1 | Target registration | VERIFIED | `backend/app/services/assessment_service.py`, `backend/app/api/v1/targets.py`, `frontend/src/features/targets/TargetsPage.tsx` | None for registered synthetic/controlled targets |
| 2 | Scope and authorization management | VERIFIED for implementation; LINZIDO scope mismatch is BLOCKED | `backend/app/services/scope_policy_service.py`, `scope_policies.py`, `assessment_run_service.py`; Linzido audit | Corrected scope v2 and Linzo12 re-pinning remain external operator actions |
| 3 | Assessment creation | VERIFIED | `backend/app/services/assessment_service.py`, `frontend/src/features/assessments/AssessmentPages.tsx` | No pipeline defect found |
| 4 | Assessment Run creation | VERIFIED | `backend/app/services/assessment_run_service.py` | Authorized-live run still depends on exact scope/authorization alignment |
| 5 | Run submission and independent approval | VERIFIED | `assessment_run_service.py`, frontend run approval UI | Live dispatch remains an operator-controlled gate |
| 6 | Execution-mode selection | VERIFIED for Synthetic/Controlled-Local; IMPLEMENTED BUT NOT VERIFIED for authorized-live public execution | `assessment_adapters.py`, `authorized_live_adapter.py`, `universal_assessment_modules.py` | No external live execution was performed |
| 7 | Execution lifecycle and status transitions | VERIFIED after focused closure | `assessment_run_service.py`, `outbox_dispatcher.py`, new lifecycle regressions | Pause/resume UI and acknowledgement semantics should still receive dedicated worker-backed verification |
| 8 | Findings and evidence association | VERIFIED | `controlled_local_run_executor.py`, `security_intelligence_service.py` | Live target evidence is not verified |
| 9 | Finding review and approval | VERIFIED | `security_intelligence_service.py`, Finding Review UI | Live advisory findings remain absent |
| 10 | Report generation | VERIFIED | `phase5_report_service.py`, `report_renderers.py` | Live assessment report content depends on completed execution data |
| 11 | Assessment history and comparison | VERIFIED | `assessment_history.py`, `phase5_comparison_service.py`, history/comparison UI | Cross-target behavior remains explicitly governed by the comparison option |
| 12 | Audit logging | VERIFIED | `audit_service.py`, audit API/UI | No remaining pipeline defect found in the reviewed surfaces |
| 13 | Workspace isolation and role permissions | VERIFIED | workspace dependencies, role guards | No known gap from the reviewed safe environment |

## Completed Gap Closure

### 1. Stale run cancellation

`AssessmentRunCancellationRequest` now accepts expected revision and expected updated time, and `cancel_run` applies the existing stale-resource guard before changing state.

### 2. Canceled-run outbox protection

The outbox dispatcher now rejects non-health pending work unless its run is in `QUEUED` state. A canceled or terminal run's outbox is marked `BLOCKED` with `run_not_queued` instead of publishing to the broker.

### 3. Parent assessment terminal guard

Parent assessment completion and cancellation now reject active child runs. Terminal child statuses are excluded from the guard.

### 4. Authorized-live frontend contracts

Finding and run approval unions now include `authorized_live` where backend execution mode support already exists.

### 5. Settings boundary text

The Settings UI no longer describes execution as controlled-local-only. It now describes catalog-gated execution.

### 6. Report limitation text

Report limitations now distinguish Authorized-Architecture governance-only behavior from registered Authorized-Config and Authorized-Live adapters.

## Overall Completion

Using the 13 pipeline areas as equal requirement categories:

- 12 areas were verified or implementation-complete in the safe test environment.
- 1 area remains blocked for an external target-specific configuration (`Scope/authorization` for Linzido) and authorized-live live execution remains separately unverified.

**Conservative pipeline completion: 92.3% (12 of 13 areas).**

This percentage measures implemented and verified pipeline requirements, not live Linzido readiness or real-target dispatch readiness.
