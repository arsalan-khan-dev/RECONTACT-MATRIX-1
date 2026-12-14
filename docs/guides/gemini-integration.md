# Google Gemini integration

ReconTact Matrix uses the official Google `google-genai` SDK as its only external AI provider.
Gemini assistance is optional: assessment, finding, and local deterministic advisory workflows
remain available when no key is configured or Google is unavailable.

## Backend configuration

Configure keys only in the backend process environment or its protected secrets manager. Do not
put real keys in frontend `VITE_*` variables, browser storage, reports, source files, or logs.
The root `.env.example` contains placeholders only. Copy the template to the ignored `.env` for a
local deployment, or inject values through the runtime's secret mechanism:

```dotenv
GEMINI_API_KEY_1=
GEMINI_API_KEY_2=
GEMINI_API_KEY_3=
GEMINI_MODEL=gemini-2.5-flash
GEMINI_TIMEOUT_SECONDS=20
GEMINI_RETRY_ATTEMPTS=1
GEMINI_KEY_COOLDOWN_SECONDS=60
```

The backend discovers every non-empty `GEMINI_API_KEY_<number>` variable in numeric order. Add
`GEMINI_API_KEY_4`, `GEMINI_API_KEY_5`, and so on without changing application code. Keys must be
unique. Restart each backend process after changing environment or secret-manager values.
The development and production Compose files inject Gemini settings only into backend-side
services. The frontend receives only its API base URL; PostgreSQL receives only its database
credentials.

Gemini is configured on the backend only. It receives a minimized structured payload made from
the selected finding, its assessment metadata, and up to ten recorded evidence descriptions. The
assessment-summary action supplies the selected assessment and its stored findings. Neither
request can initiate a scan, execute a test, update scope, approve an assessment, or change records.
AI explanations are stored separately from source facts and are labeled as advisory.

Every source query is constrained to the active workspace. Provider payload assembly only permits
documented advisory fields and excludes credentials, authorization state, and unrelated records.
Gemini and deterministic fallback results never create approval or assessment-run state.

## Key rotation and quota handling

The key ring starts with the first configured key. A key-specific HTTP 429 or invalid-key response
places that key in cooldown, then the current request proceeds to the next eligible Gemini key.
Provider `Retry-After` timing is used when available; otherwise the configured key cooldown is
used. Keys become eligible again automatically after their cooldown. HTTP 500/503 and network
timeouts use bounded retries without burning through the key ring.

Gemini API keys are not guaranteed to have independent quota. Responses indicating project,
account, billing, or shared quota exhaustion activate a service-wide cooldown and do **not** retry
the same request with other keys. When every key is cooling down, the API returns a controlled
`503` with an estimated retry delay. Cooldowns are kept in process memory, so each backend process
maintains its own ring; use shared provider-side quota limits as the authoritative control in a
multi-process deployment.

## Errors and availability

Gemini endpoints return clear `503` errors for missing configuration, exhausted keys, shared
quota exhaustion, invalid keys, timeouts, and temporary provider failures. Invalid model output
is rejected with a controlled `502`. Provider response bodies, prompts, and API keys are not
returned to callers or written to application logs. Existing local advisory generation remains
available as a separate deterministic option.
Where the deterministic provider is enabled, Gemini endpoint failures may return a local
deterministic fallback result labeled with the local provider; no external or execution action is
performed as part of fallback.

## Tests and verification

Run backend tests from `backend`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests\test_gemini_service.py tests\test_config.py
```

`test_gemini_service.py` uses mocked SDK responses and verifies response validation, numbered-key
loading, rotation, cooldown recovery, exhausted/shared quota, invalid keys, timeout and temporary
provider behavior, missing configuration, and secret non-disclosure. These tests make no real
Gemini API requests and do not verify live credentials or connectivity.
