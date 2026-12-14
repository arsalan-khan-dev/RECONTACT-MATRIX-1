# Scheduled-assessment governance and status hooks

## Status and boundary

This document describes a **future, controlled design**, not an implemented scheduler. The
repository has no schedule API, timer, scheduled worker, notification delivery service, or
schedule-to-dispatch integration. The GitHub Actions workflow is limited to tests and builds; it
does not deploy the application, contact assessment targets, or start assessment runs. Do not add a
cron trigger or target execution to CI.

Scheduling must never grant authorization or replace human review. Every proposed occurrence must
remain inert until an authorized person reviews and explicitly approves that exact occurrence.
Approval is mandatory even when the schedule repeats, and must be recorded separately from approval
of the target, scope policy, or assessment record.

## Proposed control flow

1. An authorized user creates or updates a schedule against an existing assessment and pins the
   target, approved scope-policy version, permitted assessment profile, recurrence, and expiration.
   Creation and changes are audited; edits create a new schedule version.
2. A future scheduler may materialize a due occurrence as a **proposal awaiting review**. It has no
   target-network access, credentials, worker permissions, or ability to dispatch tasks.
3. The application revalidates the pinned authorization, scope, schedule version, profile, and
   validity window when an independent reviewer opens and approves the proposal. Missing, stale,
   revoked, or changed inputs fail closed and require a new proposal.
4. A reviewer must explicitly approve the individual occurrence; the submitter cannot approve their
   own proposal. Rejection, expiry, cancellation, and revocation are terminal for that occurrence.
5. Approval does not automatically start work. A separately authorized operator must explicitly
   start it through the normal, audited run workflow, where the run plan receives its own
   independent approval and final policy revalidation. There is no unattended repeat dispatch.

The proposal identity should bind an immutable schedule version and an occurrence key, with the
approved run plan bound to the exact assessment, profile, target, scope version, and validity
window. Approval is single-use, cannot be replayed for another occurrence, and expires when any
bound input changes. Do not equate assessment record status such as `in_progress` with scheduler or
worker execution state.

## Status and notification hooks

If implemented, publish status changes from durable application state through a transactional
outbox. A minimal event vocabulary could include:

- `schedule.created`, `schedule.updated`, `schedule.paused`, `schedule.disabled`
- `occurrence.awaiting_review`, `occurrence.approved`, `occurrence.rejected`,
  `occurrence.expired`, `occurrence.cancelled`
- `run.started`, `run.completed`, `run.failed`, `run.cancelled`

These are proposed hook names, not existing events or endpoints. Include a stable event ID,
occurrence/run ID, bounded status, UTC timestamp, correlation ID, and an authenticated application
link. Exclude credentials, authorization evidence, raw findings, request/response data, and
unnecessary target details. Consumers must deduplicate by event ID; delivery should be at-least-once
with bounded retries and visible delivery health. A failed notification must never approve,
dispatch, or change the status of an occurrence.

The application UI and audit log remain the authoritative status source. Optional email or
webhook adapters may notify reviewers of pending decisions and operators of state changes, but
must not provide an approval-by-reply or execution control path. Future webhooks require
administrator-managed HTTPS destinations, strict destination allowlisting, signed requests,
secret storage outside the database and logs, rotation, and bounded timeouts/retries. Never put
secrets in GitHub workflow files, schedule definitions, notification payloads, or assessment
records.

## Required operational controls

- Keep scheduling disabled by default and provide an audited global pause/disable control.
- Require least-privilege roles, independent maker-checker approval, and explicit per-occurrence
  operator action; retain rejection and expiry as safe outcomes.
- Revalidate scope and authorization immediately before any separately approved run. A schedule is
  not authorization, and approval of a prior occurrence does not carry forward.
- Keep scheduler and notification components isolated from execution workers. No scheduled
  workflow may contain target URLs, credentials, or execution secrets.
- Retain attributable audit events for schedule edits, generated proposals, decisions, dispatch
  requests, cancellations, and notification delivery outcomes.
- Before implementing any target-interacting scheduled behavior, require a separately reviewed
  implementation plan and explicit approval. This design itself configures no schedules and
  performs no target execution.

## Current validation

The existing `.github/workflows/ci.yml` runs backend lint, migration checks, and backend tests, as
well as frontend typechecking, tests, and a production build on pushes and pull requests. Its
permissions are read-only. Keep this workflow test/build-only; any future deployment must use a
separate protected GitHub Environment with required human reviewers, and must not invoke
assessment execution.
