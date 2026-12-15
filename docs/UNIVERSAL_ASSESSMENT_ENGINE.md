# Universal Authorized Live HTTP/HTTPS Assessment Engine

## 1. Overview & Architecture

The Universal Assessment Engine provides a target-independent, bounded, read-only HTTP/HTTPS assessment pipeline for ReconTact Matrix. It is designed to evaluate any authorized public HTTPS target or explicitly allowlisted private lab HTTP/HTTPS target without hardcoded target assumptions.

### Core Components

| Component | Module | Responsibility |
| --- | --- | --- |
| `UniversalHttpEngine` & `HttpExecutionPolicy` | `backend/app/services/universal_http_engine.py` | Bounded, scope-enforced, rate-limited, non-redirecting HTTP/HTTPS client with DNS/IP validation and full request auditing. |
| `UNIVERSAL_MODULES` & `run_universal_modules` | `backend/app/services/universal_assessment_modules.py` | Eight selectable, safe-method assessment modules producing structured check summaries and provenance-tagged observations. |
| `AuthorizedLiveAdapter` (`authorized.live-http.v1`) | `backend/app/services/authorized_live_adapter.py` | Adapter facade implementing `AdapterManifest` (`execution_mode="authorized_live"`) and aggregating execution counters and provenance counts. |
| Outbox Contract | `backend/app/services/authorized_live_contract.py` | Strict payload builder/validator (`authorized_live.run`) binding `run_id`, `workspace_id`, `plan_hash`, canonical `hostname`, `correlation_id`, and `attempt_number`. |

### Execution Flow

1. `AuthorizedLiveAdapter.execute(...)` parses `target_url`, constructs an immutable `HttpExecutionPolicy`, and validates `selected_modules`.
2. `UniversalHttpEngine` initializes an `httpx.Client` with `follow_redirects=False`, `max_redirects=0`, and `trust_env=False`.
3. `run_universal_modules(...)` seeds initial responses from `entry_paths` using `GET` and executes each requested module within `max_requests` and `openapi_probe_budget`.
4. Every candidate request passes through pre-flight policy, scope, DNS/IP, and pacing gates before any network I/O occurs.
5. Results return exact request counters (`actual_requests_made`, `successful_requests`, `failed_requests`, `skipped_requests`), per-request audit records (`requests_executed`), module `checks`, and provenance-tagged `observations`.

---

## 2. HTTP Safety Controls

All live requests are governed by `HttpExecutionPolicy` and enforced by `UniversalHttpEngine.request()`:

- **Safe Methods Only**: `DEFAULT_ALLOWED_METHODS` restricts execution to `GET`, `HEAD`, and `OPTIONS`. State-changing methods (e.g., `POST`, `PUT`, `DELETE`, `PATCH`) are rejected with `method_not_allowed` (or `unsafe_http_method` in `safe_endpoint_discovery`).
- **No Redirect Following**: `follow_redirects=False` and `max_redirects=0` are enforced in `HttpExecutionPolicy.__post_init__`. Any `3xx` response is recorded as `outcome="skipped"`, `reason="redirect_rejected"`, and never followed.
- **Scheme & Destination Pinning**:
  - External targets require `https://`. Plaintext `http://` is rejected (`insecure_scheme_rejected`) unless `allow_private_lab_hosts=True` and `<hostname>:<port>` is explicitly listed in `allowed_lab_identifiers`.
  - Requests whose canonical scheme, hostname, or port differ from the policy are rejected with `destination_out_of_scope`.
- **DNS Resolution & SSRF / IP Validation**:
  - Hostnames are resolved via the configured `HostnameResolver` (up to `MAX_DNS_ADDRESSES = 16`).
  - Link-local/metadata (`169.254.0.0/16`, `fe80::/10`), multicast, and unspecified IP addresses are **always forbidden** (`destination_rejected`).
  - Standard targets require globally routable public IP addresses (`parsed.is_global`). Private/loopback IPs are only permitted when `is_approved_lab_target` is `True`.
- **Path Scope & Deny-Wins**:
  - Candidate paths must match `allowed_path_prefixes`.
  - `excluded_paths` always takes precedence (deny-wins), even if a path matches an allowed prefix.
  - Out-of-scope paths are recorded as `skipped` (`path_out_of_scope`) before any network call.
- **Scope Callback & Cancellation**:
  - `validate_scope(canonical_url, method)` is invoked prior to DNS resolution and transport execution.
  - `is_cancelled()` is checked before each request and during pacing loops, raising `AdapterCancelled` cooperatively.
- **Request Budget, Pacing & Size Caps**:
  - `max_requests` bounds total actual network requests (`budget_exhausted` once reached).
  - `max_requests_per_sec` enforces pacing via `min_request_interval_seconds = max(0.2, 1.0 / max_requests_per_sec)`.
  - `request_timeout_seconds` is capped at `MAX_REQUEST_TIMEOUT_SECONDS` (`5.0` seconds).
  - Streaming response reading aborts and records `response_too_large` if bytes exceed `max_response_bytes` (capped at `MAX_RESPONSE_BYTES_LIMIT = 65536` bytes).

---

## 3. Selectable Assessment Modules

Operators can run all modules (default `selected_modules=None`) or pass an explicit subset from `UNIVERSAL_MODULES`:

| Module ID | Category | Behavior |
| --- | --- | --- |
| `http_security_headers` | `security_configuration` | Inspects `Content-Security-Policy`, `Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Set-Cookie` attributes (`Secure`, `HttpOnly`, `SameSite`). |
| `tls_configuration` | `transport_security` | Reports TLS protocol/cipher/certificate metadata when available; marks HTTP targets `not_applicable` and HTTPS without socket metadata as `inferred`. |
| `cors_configuration` | `cors_configuration` | Evaluates `Access-Control-Allow-Origin` and `Access-Control-Allow-Credentials` across responses and optionally sends a single safe `OPTIONS` preflight within budget. |
| `openapi_discovery` | `api_inventory` | Inspects captured responses and probes `COMMON_OPENAPI_PATHS` (`/openapi.json`, `/swagger.json`, `/api/openapi.json`, `/v3/api-docs`, `/swagger/v1/swagger.json`) for OpenAPI 3.x / Swagger 2.0 specs; falls back to `openapi_fixture` (`fixture_only`) if provided. |
| `api_auth_metadata` | `authentication_metadata` | Evaluates declared OpenAPI `securitySchemes`, operation-level security requirements, and `WWW-Authenticate` headers without attempting credentialed attacks. |
| `api_response_configuration` | `response_configuration` | Checks `Content-Type` presence, technology-disclosing headers (`Server`, `X-Powered-By`, `X-Debug-Token`), and state-changing methods advertised in `Allow`. |
| `rate_limit_observation` | `rate_limiting` | Passively inspects `RateLimit-*`, `X-RateLimit-*`, `Retry-After` headers and `429` status codes without flooding. |
| `safe_endpoint_discovery` | `endpoint_discovery` | Probes discovered safe-method (`GET`/`HEAD`/`OPTIONS`) OpenAPI operations within `openapi_probe_budget`, skipping parameterized paths (`{...}`) and unsafe methods. |

---

## 4. Governance & Maker-Checker Workflow

Authorized live runs are gated by scope governance and strict outbox contracts:

- **Execution Mode & Adapter Identity**: Runs use `execution_mode = "authorized_live"` and `adapter_id = "authorized.live-http.v1"`.
- **Signed/Hashed Plan Binding**: `authorized_live_run_payload()` in `authorized_live_contract.py` enforces a 64-character lowercase hex SHA-256 `plan_hash`, canonical `hostname` (`normalize_exact_hostname`), `correlation_id` (8–64 chars), `run_id`, `workspace_id`, and `attempt_number` (1–5).
- **Runtime Scope Enforcement**: Every request in `UniversalHttpEngine` invokes the caller-supplied `validate_scope` callback so workspace scope policies remain enforced at execution time, not just at approval time.
- **No Unapproved Lab Access**: Private/loopback targets cannot be reached unless `allow_private_lab_hosts=True` and the exact `hostname:port` is present in `allowed_lab_identifiers`.

---

## 5. Accurate Reporting Guarantees

The engine and modules enforce strict evidence accounting so reports never overstate what was actually observed:

- **Three-Tier Evidence Provenance**:
  - `live_observed`: Directly observed in a live HTTP response from the target (`metadata_only=False`).
  - `inferred`: Derived from bounded passive observations or live spec metadata (`metadata_only=True`), such as `rate_limit_observation` noting absence of rate-limit headers or `api_auth_metadata` summarizing live OpenAPI schemes.
  - `fixture_only`: Derived solely from a supplied `openapi_fixture` when no live OpenAPI document was discovered (`metadata_only=True`).
- **Exact Request Accounting**:
  - `actual_requests_made` counts only requests that reached the transport layer (including redirects and timeouts, excluding pre-flight skips).
  - When all candidate URLs are out-of-scope or excluded, `actual_requests_made == 0`, `successful_requests == 0`, and modules report `not_observed`.
  - Every attempted, executed, or skipped request is appended to `requests_executed` with `method`, `url`, `status_code`, `outcome`, `reason`, `elapsed_ms`, and `bytes_read`.

---

## 6. Operator Usage Guide

### Invoking `AuthorizedLiveAdapter`

```python
from app.services.authorized_live_adapter import AuthorizedLiveAdapter

adapter = AuthorizedLiveAdapter()
result = adapter.execute(
    target_url="https://api.example.com",
    validate_scope=my_scope_validator,
    selected_modules=[
        "http_security_headers",
        "tls_configuration",
        "openapi_discovery",
        "safe_endpoint_discovery",
    ],
    allowed_path_prefixes=("/api/v1", "/openapi.json"),
    excluded_paths=("/api/v1/admin",),
    max_requests=15,
    max_requests_per_sec=2.0,
    entry_paths=("/api/v1/health",),
    openapi_probe_budget=5,
)
```

### Lab Target Opt-In Example

For an isolated Docker/lab HTTP service (e.g. `http://service.beta-lab.local:8081`):

```python
result = adapter.execute(
    target_url="http://service.beta-lab.local:8081",
    validate_scope=my_scope_validator,
    allow_private_lab_hosts=True,
    allowed_lab_identifiers=frozenset({"service.beta-lab.local:8081"}),
    entry_paths=("/v2/status",),
    max_requests=10,
)
```

### Verification Tests

Run the offline test suite (uses `httpx.MockTransport` and injectable `resolver`/`sleep` with zero external network calls):

```bash
ruff check tests/test_universal_live_engine.py
pytest tests/test_universal_live_engine.py -q
```
