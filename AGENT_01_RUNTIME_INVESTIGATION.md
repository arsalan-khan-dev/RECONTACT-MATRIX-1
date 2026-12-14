# Agent 1 - Project and Runtime Investigation

## Verified
- Acceptance API container: healthy.
- Acceptance frontend container: healthy.
- Acceptance worker, Redis and PostgreSQL containers: running.
- API host access: `127.0.0.1:18000`.
- Frontend host access: `127.0.0.1:5174`.
- API readiness: `ready`, database/Redis/report-storage checks `ok`.
- Migration head: `0014_workspace_isolation`.
- Existing workspace: `Khann` (`c3a682d8-9e59-45dc-a496-53b9ab673187`).
- Existing target: `mithooos` (`b655b6cf-722d-42b9-b07d-1f949f6248af`).
- Existing target status was changed to active through the UI.

## Users and memberships
- Initial Administrator: active Admin in workspace `Khann`.
- A separate Analyst account was registered and added to the workspace as Analyst.
- The browser was verified as displaying Analyst and later Administrator identities.

## Blockers
- Backend regression suite in the acceptance API container returned:
  - 141 passed
  - 21 failed
  - 58 skipped
- Failures were concentrated in configuration/Gemini, queue allowlisting, credential encryption configuration, and one workspace revocation test.
- Browser authenticated session later expired back to login.

No development database or Docker volume was reset.
