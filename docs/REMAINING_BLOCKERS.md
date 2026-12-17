# ReconTact Matrix - Remaining Blockers

**Date:** 2026-12-17

## External and Target-Specific Blockers

### Linzido scope hostname mismatch

**Status:** BLOCKED

The Linzido target and `LINZIDO-AUTH-001` use `www.linzidosolutions.com`, while the active scope allowlist currently uses `linzidosolutions.com`.

Required resolution:

1. Create scope-policy version 2 from the existing approved version 1.
2. Change only `allowed_hostnames` to `www.linzidosolutions.com`.
3. Preserve path prefixes, excluded paths, rate limit, scan intensity and expiry.
4. Require a different Admin to approve and activate the draft.
5. Re-pin or recreate Linzo12 with scope version 2.

No scope or authorization mutation was performed during this pipeline closure.

### Linzido assessment/run state

**Status:** BLOCKED pending operator workflow

Linzo12 is approved but no corresponding run exists. Authorized-live run creation requires exact scope/authorization/target alignment and separate run approval.

No Linzido run was created or dispatched.

### Live public execution

**Status:** NOT VERIFIED

The authorized-live engine and 8 safe modules are implemented, but no live external execution was performed.

Missing verification evidence:

- Live DNS/public-IP validation against an approved target
- Live HTTPS and TLS observation
- Live redirect handling
- Live response-size and timeout behavior
- Live module findings
- Worker publication and worker execution logs

### Worker and external egress

**Status:** BLOCKED

`WORKER_ENABLED=false`; no worker container is running. External egress and worker configuration require separate reviewed deployment authorization.

No worker was enabled and no external request was sent.

## Internal Pipeline Items

### Pause/resume UI acknowledgement

**Status:** IMPLEMENTED BUT NOT VERIFIED

Backend pause/resume transitions exist. The frontend currently does not render dedicated pause/resume controls in the run action section.

Recommended completion:

- Decide whether pause/resume are operator-request states or direct transitions.
- Render controls only for backend-authorized statuses.
- Add stale-revision handling to pause/resume mutations.
- Add worker acknowledgement tests before advertising a complete pause/resume lifecycle.

### Full live PostgreSQL suite

**Status:** VERIFIED for earlier full run; no repeat needed

The repository has prior 263-test scratch-database evidence. This task reran only relevant assessment/run/controlled-local suites because no broader defect required the full suite.

### Live finding report content

**Status:** NOT IMPLEMENTED for live targets

Report rendering works for stored records, but live Linzido report content is unavailable until an authorized live or controlled execution produces stored snapshots/findings.

## Not in Scope

- ZAP/Nuclei live execution
- Credential replay or exploitation
- Brute force or destructive testing
- Database reset or restore
- Linzido network requests
- Worker activation
- External egress activation
- Commit or push

## Overall Pipeline Readiness

Conservative reusable pipeline completion: **92.3%**.

The remaining 7.7% is primarily target-specific authorized-live readiness plus dedicated pause/resume worker verification, not a missing internal engine per target.
