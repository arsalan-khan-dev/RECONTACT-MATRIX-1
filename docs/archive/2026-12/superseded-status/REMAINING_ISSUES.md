# ReconTact Matrix — Remaining Issues & Blockers

**Date:** 2026-12-16

## 1. Intentional Operational Gates (Not Code Defects)
1. **`Auto-1test` Run #1 (`626a8a78-11aa-4a7a-a695-6fce97452d91`) Not Yet Dispatched:**
   - **Status:** `approved` (`revision=3`, `0` outbox rows), awaiting explicit operator authorization.
   - **Verification boundary:** This release-readiness pass leaves the run untouched. It does not resolve or contact `auttokeys.com`, enable `WORKER_ENABLED`, start a worker, or dispatch the run. Any live-target execution requires a separate explicit authorization and review.

## 2. Known Limitations & Non-Blocking Observations
1. **No Standalone Beat / Outbox-Dispatcher Service in `deploy/docker-compose.secondpc.full.yml`:**
   - Outbox rows created by `POST /api/v1/runs/{id}/dispatch` remain `pending` until `python -m app.workers.outbox_dispatcher --limit 10` (or Celery Beat `worker.dispatch_outbox`) is invoked.
2. **PostgreSQL Integration Verification Completed:**
   - The final run passed all 263 tests with no skips or failures against `rtm_test_20261214` through loopback port `55432`. The earlier 202 passed / 61 skipped result is historical and was superseded by this run. `recontact_matrix_secondpc` was not the test target.
3. **Uncommitted Local Working Tree:**
   - SecondPC configuration, migrations (`0017`–`0020`), authorized-live changes, and the controlled-local test expectation update remain uncommitted in the local Git working tree per project rules.
4. **UI Maker-Checker Notice on Run Detail Page:**
   - `AssessmentRunDetailPage` shows `Approve run` / `Reject run` to any `admin`; backend `AssessmentRunService.review_run` still strictly enforces maker-checker separation (`403` + `run.review_self_approval_denied` audit log).
