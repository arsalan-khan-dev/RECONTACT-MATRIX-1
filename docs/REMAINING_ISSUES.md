# ReconTact Matrix — Remaining Issues & Blockers

**Date:** 2026-12-15

## 1. Intentional Operational Gates (Not Code Defects)
1. **`Auto-1test` Run #1 (`626a8a78-11aa-4a7a-a695-6fce97452d91`) Not Yet Dispatched:**
   - **Status:** `approved` (`revision=3`, `0` outbox rows), awaiting explicit operator authorization.
   - **Required Operator Steps to Execute:**
     1. Resolve public IPv4 address(es) for `auttokeys.com` and set `ALLOWED_EGRESS_HOST=auttokeys.com`, `ALLOWED_EGRESS_IPS=<ip(s)>`, and `WORKER_ENABLED=true` in `.env` (isolated to `rtm-secondpc`).
     2. Recreate `backend` and start `worker` with `deploy/docker-compose.secondpc.egress.yml` (`--profile worker up -d backend worker`).
     3. Trigger `Dispatch` on Run #1 and run `docker exec rtm-secondpc-backend-1 python -m app.workers.outbox_dispatcher --limit 10`.
     4. Stop/remove `worker` and restore `WORKER_ENABLED=false` after the single run completes.

## 2. Known Limitations & Non-Blocking Observations
1. **No Standalone Beat / Outbox-Dispatcher Service in `deploy/docker-compose.secondpc.full.yml`:**
   - Outbox rows created by `POST /api/v1/runs/{id}/dispatch` remain `pending` until `python -m app.workers.outbox_dispatcher --limit 10` (or Celery Beat `worker.dispatch_outbox`) is invoked.
2. **PostgreSQL Integration Tests Skipped Without `TEST_DATABASE_URL`:**
   - 61 of 263 backend `pytest` tests require a dedicated `TEST_DATABASE_URL` PostgreSQL instance and were skipped during the container run so `recontact_matrix_secondpc` data remained untouched.
3. **Uncommitted Local Working Tree:**
   - All SecondPC configuration, migrations (`0017`–`0019`), universal engine, and UI fixes remain uncommitted in the local Git working tree per project rules.
4. **UI Maker-Checker Notice on Run Detail Page:**
   - `AssessmentRunDetailPage` shows `Approve run` / `Reject run` to any `admin`; backend `AssessmentRunService.review_run` still strictly enforces maker-checker separation (`403` + `run.review_self_approval_denied` audit log).
