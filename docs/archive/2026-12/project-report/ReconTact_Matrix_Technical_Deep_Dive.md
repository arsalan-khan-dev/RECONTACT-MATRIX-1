# ReconTact Matrix - Complete Technical Deep-Dive

## 1. Project Introduction

ReconTact Matrix is an implemented, local-first, governance-oriented web and REST API security assessment platform.

The repository implements the safely implementable parts of the original proposal:

- Target and scope management.
- Authorization records.
- Asset and API inventory fixtures.
- Synthetic and controlled-local assessments.
- OpenAPI parsing.
- Playwright fixture crawling.
- Finding normalization and evidence.
- CVSS 3.1 calculations.
- Independent approval and run dispatch.
- Pause, resume and cancellation.
- Assessment history and snapshots.
- PDF, HTML, JSON and Markdown reports.
- Append-only audit logging.

It does not implement unrestricted penetration testing. The project’s central design rule is that no assessment action can run without a valid target, scope policy, authorization context and pinned execution plan.

### Problems addressed

Traditional web and API assessments involve several disconnected tools:

- Reconnaissance tools produce inventories.
- Scanners produce scanner-specific results.
- Testers manually normalize findings.
- Evidence is stored separately.
- Scope rules are difficult to enforce consistently.
- Approvals and audit events are not centrally linked to execution.
- Reports are assembled manually.

ReconTact Matrix reduces these problems by placing target metadata, scope rules, run plans, findings, evidence and reports in one PostgreSQL-backed workflow.

### Intended users

| Role | Implemented capabilities |
|---|---|
| `admin` | User-administration functions, target management, policy review, independent run approval, dispatch, risk acceptance and severity oversight |
| `analyst` | Target and assessment creation, run submission, authorization records, fixture imports and finding management |
| `viewer` | Read-oriented access to permitted pages and records |

The role is stored in `backend/app/models/user.py` as `UserRole.ADMIN`, `UserRole.ANALYST` or `UserRole.VIEWER`.

### Proposal authorship

The project proposal identifies:

- Student: Aleena Malik
- Registration number: BsCys25F-0201
- Department: Cyber Security
- Institution: Shifa Tameer e Millat University
- Project category: Information Security

The proposal is explicitly a planned project, whereas the implementation report and source code are the authority for completed functionality.

## 2. Complete Technology Stack

### Frontend

| Technology | Use in ReconTact Matrix |
|---|---|
| React 18 | Route-level application pages and interactive UI |
| TypeScript 5 | Typed API payloads, UI state and domain models |
| React Router 7 | Protected application routes |
| React Query 5 | API loading, caching, mutations and cache invalidation |
| React Hook Form | Form state support |
| Zod | Frontend schema validation support |
| Tailwind CSS 3 | Responsive application styling |
| Recharts | Dashboard distributions and trends |
| Lucide React | UI icons |
| Vite 6 | Development server and production build |

The frontend is an administrative security console, not the scanner itself.

### Backend

| Technology | Use in ReconTact Matrix |
|---|---|
| Python 3.12 | Main application language |
| FastAPI | REST API, routing and OpenAPI documentation |
| Pydantic 2 | Request validation and response schemas |
| Uvicorn | ASGI HTTP server |
| SQLAlchemy 2 | ORM, relationships and database transactions |
| psycopg | PostgreSQL database driver |
| Alembic | Database migrations |
| PyJWT | Signed access-token processing |
| Argon2-cffi | Password hashing |
| cryptography | AES-256-GCM credential-vault encryption |
| Celery | Background task execution |
| Redis | Celery broker and readiness checks |
| Playwright | Controlled local browser crawling |
| httpx | Bounded HTTP assessment requests |
| ReportLab | PDF report rendering |
| Jinja2 | HTML report rendering |
| structlog | Structured application logging |
| pytest | Backend test suite |
| Ruff | Backend linting |

Dependencies are declared in `backend/pyproject.toml`.

### Database and migration system

PostgreSQL 16 is the authoritative persistent store.

SQLAlchemy models are in `backend/app/models/`. They map Python classes to tables and relationships.

Alembic revisions are in `backend/alembic/versions/`. The migration head is:

```text
0013_merge_heads
```

It merges:

```text
0012_api_schema
0012_target_vault
0012_protocol_inventory
```

### Deployment

Docker Compose provides:

- PostgreSQL.
- Redis.
- Backend API.
- Celery worker.
- Controlled fixture.
- Frontend.
- Optional ZAP/Nuclei local scanner containers.

The primary development Compose file is `deploy/docker-compose.yml`.

The backend is exposed on localhost port `8000`. The frontend development server uses port `5173`.

PostgreSQL and Redis are not published outside the Compose network.

## 3. Complete System Architecture

```text
Operator Browser
      |
      | HTTP / JSON
      v
React + TypeScript Frontend
      |
      | GET / POST / PATCH / DELETE
      | Authorization: Bearer <JWT>
      v
FastAPI API v1
      |
      +--> Pydantic validation
      +--> JWT authentication
      +--> Role-based dependencies
      +--> Audit service
      +--> Business services
      |
      +----------------------+
      |                      |
      v                      v
PostgreSQL              Redis
SQLAlchemy              Celery broker
  |                        |
  |                        v
  |                  Celery Worker
  |                        |
  |             +----------+----------+
  |             |                     |
  |             v                     v
  |       Synthetic Tasks      Controlled Local Tasks
  |             |                     |
  |             |                     v
  |             |              Fixed Internal Fixture
  |             |              Playwright + HTTPX
  |             |
  +------ Persistent findings, evidence, run events,
         reports, snapshots and audit records
```

### Frontend responsibility

The frontend:

- Loads `/auth/config`.
- Logs in through `/auth/login`.
- Stores the bearer token in `sessionStorage`.
- Reloads the current user through `/auth/me`.
- Uses React Query to retrieve and mutate server state.
- Sends JSON requests through a centralized API client.
- Presents role-based controls and permission-denied states.

### API responsibility

`backend/app/main.py` creates the FastAPI application.

It configures:

- CORS.
- Correlation middleware.
- Security response headers.
- Central exception handlers.
- API v1 router registration.

A genuine application entry-point excerpt is:

```python
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.APP_ENV != "production" else None,
    redoc_url="/redoc" if settings.APP_ENV != "production" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
)
app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
```

The application entry point in `backend/app/main.py` also adds:

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`

### Data and processing responsibility

The backend separates:

- API routes.
- Pydantic schemas.
- Repositories.
- Business services.
- SQLAlchemy models.
- Celery workers.
- Assessment adapters.
- Report renderers.

A typical action follows:

```text
React component
  -> apiClient request
  -> FastAPI route
  -> role dependency
  -> Pydantic validation
  -> service
  -> repository or ORM
  -> PostgreSQL
  -> audit record
  -> response model
  -> React Query cache
  -> UI update
```

## 4. Module 1 - Target Management and Scope Configuration

### Module purpose

Module 1 establishes what can be assessed and under which authorization.

The main entities are:

- Target.
- Target credential.
- Scope policy.
- Authorization record.
- Audit event.

### Problem it solves

It prevents assessments from starting against an unregistered target, an inactive target or a target for which scope, authorization or expiry are missing or invalid.

### Main functionalities

- Create and edit target metadata.
- Set target type and base URL.
- Store lab and authorization references.
- Confirm authorization.
- Activate, deactivate or archive targets.
- Create and review scope policies.
- Set allowed hosts and paths.
- Set excluded paths.
- Set expiry and intensity.
- Evaluate a URL/path against scope without network I/O.
- Log lifecycle and authorization decisions.

### Frontend implementation

`frontend/src/features/targets/TargetsPage.tsx` provides:

- Target search.
- Status filtering.
- Type filtering.
- Pagination.
- Target creation and editing.
- Activate, deactivate and archive actions.
- Authorization status display.
- Navigation to target detail.

`frontend/src/features/targets/TargetDetailPage.tsx` contains target-detail operations.

`frontend/src/features/targets/ScopePolicySection.tsx` exposes scope-policy review and lifecycle operations.

### Backend API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/targets` | List targets |
| `POST` | `/api/v1/targets` | Create target |
| `GET` | `/api/v1/targets/{target_id}` | Target detail |
| `PATCH` | `/api/v1/targets/{target_id}` | Update metadata |
| `POST` | `/api/v1/targets/{target_id}/activate` | Activate target |
| `POST` | `/api/v1/targets/{target_id}/deactivate` | Deactivate target |
| `POST` | `/api/v1/targets/{target_id}/archive` | Archive target |
| `POST` | `/api/v1/targets/{target_id}/scope-evaluate` | Pure scope simulation |
| `GET` | `/api/v1/targets/{target_id}/scope-policies` | List policies |
| `POST` | `/api/v1/targets/{target_id}/scope-policies` | Create policy |
| `POST` | `/api/v1/scope-policies/{policy_id}/review` | Review policy |
| `POST` | `/api/v1/scope-policies/{policy_id}/revoke` | Revoke policy |

Target credentials are available through:

```text
GET    /api/v1/targets/{target_id}/credentials
PUT    /api/v1/targets/{target_id}/credentials
DELETE /api/v1/targets/{target_id}/credentials
```

### Genuine route example

The scope-evaluation route is in `backend/app/api/v1/targets.py`:

```python
@router.post("/{target_id}/scope-evaluate", response_model=ScopeDecisionRead)
def evaluate_simulated_scope(
    target_id: UUID,
    payload: ScopeEvaluationRequest,
    operator: Annotated[User, Depends(require_roles(*_WRITE_ROLES))],
    governance: Annotated[ScopeGovernanceService, Depends(_get_governance_service)],
) -> ScopeDecisionRead:
    """Simulate internal scope governance evaluation (zero network requests)."""
    return governance.evaluate_simulated(target_id, payload, actor=operator)
```

`_WRITE_ROLES` contains `ADMIN` and `ANALYST`.

The evaluator performs no DNS resolution and no HTTP request.

### Scope validation

`backend/app/services/scope_governance_service.py` canonicalizes URLs and checks:

- Valid HTTP/HTTPS syntax.
- Protected infrastructure hosts.
- Loopback, link-local and reserved addresses.
- Target existence.
- Active target state.
- Authorization confirmation.
- Active scope policy.
- Approved authorization status.
- Active policy status.
- Policy expiry.
- Allowed host and lab identifiers.
- Allowed path prefixes.
- Excluded paths.
- Scan intensity.

A genuine denylist excerpt is:

```python
_INFRASTRUCTURE_DENYLIST_HOSTS = frozenset(
    {
        "localhost",
        "postgres",
        "redis",
        "backend",
        "frontend",
        "zap",
        "127.0.0.1",
        "0.0.0.0",
        "::1",
        "169.254.169.254",
    }
)
```

### Database model

`backend/app/models/target.py` defines `targets`.

Important fields:

- `name`
- `description`
- `target_type`
- `base_url`
- `lab_reference`
- `authorization_reference`
- `authorization_confirmed`
- `status`
- `created_by`
- `updated_by`

A genuine class excerpt is:

```python
class Target(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "targets"

    name = mapped_column(String(120), nullable=False)
    base_url = mapped_column(String(512), nullable=False)
    authorization_confirmed = mapped_column(Boolean, nullable=False, default=False)
    status = mapped_column(
        Enum(TargetStatus, name="target_status", values_callable=_enum_values),
        nullable=False,
        default=TargetStatus.DRAFT,
    )
```

`ScopePolicy` is in `backend/app/models/scope_policy.py`.

### Result after an action

Creating or editing a target writes:

- Target record.
- Creator or updater foreign key.
- Audit event.
- Optional lifecycle or authorization metadata.

Activating a target requires authorization confirmation and creates an activation audit event.

Revoking a scope policy invalidates later execution because run revalidation rechecks policy status and expiry.

### Current status and limits

- Implemented: target CRUD, lifecycle, scope policies, simulated scope decisions and audit.
- Simulation: scope evaluation performs no network I/O.
- Not implemented: automatic DNS or ownership discovery.

## 5. Module 2 - Reconnaissance and Attack-Surface Discovery

### Module purpose

Module 2 produces a bounded attack-surface inventory.

The repository supports:

1. Synthetic asset/OpenAPI fixtures imported by a user.
2. A real Playwright-based crawl of the fixed controlled fixture.

The source does not perform general internet reconnaissance.

### User interaction

The Reconnaissance and Assets pages allow:

- Selecting a target.
- Entering a source label.
- Importing a local JSON asset fixture.
- Viewing discovered assets.
- Importing OpenAPI JSON.
- Viewing API operations.
- Importing GraphQL SDL and WebSocket fixture metadata.

### Frontend implementation

The pages are in `frontend/src/features/surface/SurfacePages.tsx`.

The UI explicitly labels operations as synthetic or fixture-only.

### Backend implementation

The backend has:

- Asset import batches.
- Discovered assets.
- OpenAPI import batches.
- API operations.
- Protocol inventory imports.

The models are in:

- `backend/app/models/synthetic_inventory.py`
- `backend/app/models/protocol_inventory.py`

OpenAPI parsing is in `backend/app/services/inventory_parsers.py`.

### Relevant API endpoints

- `POST /api/v1/synthetic-inventory/...` asset fixture imports.
- `POST /api/v1/synthetic-inventory/.../openapi` OpenAPI fixture imports.
- `GET /api/v1/synthetic-inventory/.../assets` asset retrieval.
- `GET /api/v1/synthetic-inventory/.../operations` operation retrieval.
- Protocol inventory endpoints in `backend/app/api/v1/protocol_inventory.py`.

### Synthetic parsing

OpenAPI parser limits include:

- 500 paths.
- 2,000 operations.
- 100 parameters.
- Supported HTTP methods.
- Local references only.
- Bounded parameter locations and types.

### Playwright implementation

The real controlled crawler is `backend/app/services/controlled_browser_crawler.py`.

Genuine constants:

```python
FIXTURE_BASE_URL = "http://controlled-fixture:8081"
FIXTURE_HOST = "controlled-fixture"
FIXTURE_PORT = 8081
FIXTURE_PATHS = frozenset({"/web/config", "/api/openapi.json"})
MAX_CRAWL_PAGES = 2
MAX_CRAWL_REQUESTS = 2
MAX_PAGE_BYTES = 64 * 1024
MAX_CRAWL_SECONDS = 8.0
PAGE_TIMEOUT_MS = 2_000
```

The browser context disables JavaScript and service workers:

```python
context = browser.new_context(
    java_script_enabled=False,
    service_workers="block",
    accept_downloads=False,
    ignore_https_errors=False,
)
```

Chromium launch arguments disable proxies, extensions, sync, downloads, component updates and background networking.

### Scope enforcement in the crawler

Before navigation, the crawler:

- Resolves `controlled-fixture`.
- Requires private IP addresses.
- Rejects global, link-local, multicast, unspecified or reserved addresses.
- Restricts requests to the fixed port and allowed paths.
- Rejects query strings and fragments.
- Rejects redirects.
- Aborts non-document requests.
- Aborts external links.

### Observations and evidence

Observations become `FindingImportRecord` inputs. They are stored as findings and evidence through `backend/app/services/controlled_local_run_executor.py`.

Evidence can contain:

- Evidence reference.
- Evidence type.
- Description.
- Provenance.
- Origin.
- Execution mode.
- Integrity hash.

### Database tables

- `asset_import_batches`
- `discovered_assets`
- `openapi_import_batches`
- `api_operations`
- `protocol_inventory_imports`

### Live and fixture status

The previously verified controlled crawl collected:

- 2 pages.
- 2 observations.
- 0 redirects.
- 0 external links.

This is fixture verification, not proof of arbitrary live reconnaissance.

## 6. Module 3 - Web Application Security Testing

### Module purpose

Module 3 provides bounded web configuration checks.

The implemented Web Assessment page shows synthetic profiles compatible with web or hybrid assessments. It does not start active web exploits.

### Problem it solves

It provides a repeatable demonstration of missing headers, weak cookie settings and response metadata that can be normalized into findings.

### Main functionalities

- Select web-compatible synthetic profiles.
- Inspect fixed response headers.
- Inspect cookie attributes.
- Check HTTP Allow metadata.
- Import fixed OpenAPI metadata.
- Normalize observations into findings.
- Preserve evidence and provenance.

### Frontend implementation

`frontend/src/features/surface/SurfacePages.tsx` defines `WebAssessmentPage`.

It loads synthetic profiles and links users to `/assessments`.

It does not directly launch ZAP or Nuclei.

### Implemented checks

The controlled-local adapter in `backend/app/services/assessment_adapters.py` checks:

- CSP presence.
- X-Content-Type-Options presence.
- Referrer-Policy presence.
- Permissions-Policy presence.
- Cookie `Secure`, `HttpOnly` and `SameSite` attributes.
- HTTP Allow-method metadata.
- Fixed OpenAPI metadata.

Missing headers are stored as observations:

```python
for header_name, present in security_headers.items():
    if not present:
        observations.append(
            self._observation(
                source_record_id=f"missing-{header_name}",
                title=f"Missing {header_name} in controlled local fixture",
                component="/web/config",
                evidence=f"The fixed fixture response did not include {header_name}.",
            )
        )
```

### Assessment configuration

Assessment records contain:

- Name.
- Description.
- Assessment type.
- Target.
- Scope policy.
- Status.
- Submitter.
- Reviewer.
- Start/completion timestamps.
- Cancellation details.

The assessment model is `backend/app/models/assessment.py`.

### Findings and evidence

Each missing-header or cookie observation becomes a finding candidate.

Evidence describes fixture response metadata. Findings are marked by execution mode and source provenance.

These observations are metadata findings, not proof of exploitability.

### Deferred capabilities

Not implemented as live execution:

- SQL injection payload replay.
- Cross-site scripting validation.
- SSRF validation.
- Live ZAP execution.
- Live Nuclei execution.
- Arbitrary public-target scanning.
- Destructive testing.

ZAP and Nuclei exist as explicitly disabled Docker/scaffold components.

## 7. Module 4 - Custom REST API Security Engine

### Module purpose

Module 4 inventories and reviews REST API structures without performing credential replay or protected-operation testing.

### Main functionalities

- Import OpenAPI JSON fixtures.
- Parse paths and HTTP methods.
- Extract operation metadata.
- Extract parameters and schema types.
- Inventory API operations.
- Inspect declared authentication schemes.
- Inspect operation-level authentication metadata.
- Inspect access-control response metadata.
- Parse GraphQL SDL fixtures.
- Parse WebSocket fixture metadata.

### Frontend implementation

The API Assessment page accepts:

- Target selection.
- Synthetic asset selection.
- OpenAPI JSON.
- GraphQL SDL fixture data.
- WebSocket endpoint fixture metadata.

The UI displays:

- Imported operations.
- HTTP methods.
- Path templates.
- Parameters.
- API security metadata.
- Protocol inventory.

### OpenAPI parser

The parser is `backend/app/services/inventory_parsers.py`.

It extracts:

- Path.
- HTTP method.
- Operation identifier.
- Summary.
- Parameter location.
- Parameter name.
- Parameter type.
- Required status.
- Response metadata.

Genuine parser limits:

```python
MAX_OPENAPI_PATHS = 500
MAX_OPENAPI_OPERATIONS = 2_000
MAX_OPENAPI_PARAMETERS = 100
_SUPPORTED_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
```

The parser rejects:

- External `$ref` references.
- File-valued input parameters.
- Credential-bearing document fields.
- Non-local route templates.
- Unsupported parameter locations.

### API findings

The controlled adapter checks:

- Whether an OpenAPI security scheme is declared.
- Whether security is applied to operations.
- Whether authorization-denial responses are documented.

It explicitly does not:

- Replay credentials.
- Request protected operations.
- Verify BOLA/BFLA behavior.
- Attempt mass assignment.
- Test response overexposure.

A genuine finding generation section is:

```python
if auth_metadata["status"] == "not_declared":
    observations.append(
        self._observation(
            source_record_id="api-auth-metadata",
            title="Authentication scheme metadata not declared in local API fixture",
            component="/api/openapi.json",
            evidence="The local OpenAPI metadata contains no security scheme declaration.",
        )
    )
```

### Database tables

API inventory records are stored in:

- `asset_import_batches`
- `discovered_assets`
- `openapi_import_batches`
- `api_operations`
- `protocol_inventory_imports`

### Status

- Implemented: OpenAPI ingestion, endpoint/operation inventory and metadata review.
- Implemented locally: GraphQL SDL and WebSocket fixture parsing.
- Deferred: live GraphQL testing, live WebSocket testing and API credential replay.

## 8. Module 5 - AI-Assisted Security Intelligence

### Module purpose

The module normalizes findings and provides local deterministic advisory information.

### Actual implementation

ReconTact Matrix uses a deterministic local advisory provider.

The provider is in `backend/app/services/security_intelligence_service.py`:

```python
class LocalAdvisoryProvider:
    name = "local-rule-based-advisory-v1"

    def analyze(
        self,
        *,
        category: str,
        severity: str,
        remediation: str,
    ) -> dict[str, object]:
        return {
            "is_advisory": True,
            "summary": (
                f"Review the {severity} {category} finding "
                "and verify the supplied evidence."
            ),
            "remediation_guidance": remediation,
            "limitations": (
                "Deterministic local analysis; "
                "not an LLM or independent verification."
            ),
        }
```

The provider receives category, severity and remediation text. It has no network handle and cannot mutate application records.

### Finding normalization

The service imports structured finding records, fingerprints duplicates and creates source provenance.

Duplicate identity is based on:

- Normalized category.
- Normalized title.
- Normalized affected component.

A genuine fingerprint implementation is:

```python
identity = {
    "category": _normalize_identity(record.category),
    "title": _normalize_identity(record.title),
    "affected_component": _normalize_identity(record.affected_component),
}
```

### CVSS 3.1

`backend/app/services/cvss31.py` implements CVSS metric parsing and base-score calculation.

Finding records can store:

- CVSS vector.
- CVSS version.
- CVSS score.
- CVSS severity.
- Assessment rationale.

### Authorization intelligence records

The security-intelligence system also stores:

- Assessment authorizations.
- Finding import batches.
- Finding sources.
- Finding score assessments.
- Intelligence runs.
- Review items.

Authorization records include:

- Authorization reference.
- Evidence reference.
- Authorized hostnames.
- Authorized party.
- Purpose.
- Validity period.
- Ownership verification status.
- Admin review state.

### External AI status

There is no Gemini or OpenAI SDK integration.

The project does not:

- Send findings to an external model.
- Store an external model key.
- Automatically generate validation tests.
- Expose a live AI test recommendation.

The implemented local output is advisory and must be verified by a human.

## 9. Module 6 - Human Approval and Controlled Testing

### Module purpose

Module 6 provides the server-authoritative approval lifecycle.

### Problems it solves

It prevents execution when:

- The user lacks a role.
- The run has stale data.
- A target is not active.
- Authorization is unconfirmed.
- Scope policy is revoked or expired.
- The approval is from the creator or submitter.
- The plan hash changed.
- The adapter or fixture is not allowlisted.
- Redis or the worker boundary is unavailable.

### Run lifecycle

The statuses in `backend/app/models/assessment_run.py` are:

```text
draft
pending_approval
approved
queued
dispatching
running
pause_requested
paused
resume_requested
cancelling
cancelled
completed
failed
expired
rejected
```

### Maker-checker

The review route requires `ADMIN`.

A genuine check is:

```python
if run.created_by == admin.id or run.submitted_by == admin.id:
    raise AuthorizationError(
        "Run creators and submitters cannot approve or reject it."
    )
```

This check is in `backend/app/services/assessment_run_service.py`.

The submitted plan hash must match the immutable stored plan.

### Pinned plan hash

The run hash is SHA-256 over:

- Assessment ID.
- Target ID.
- Scope policy ID and version.
- Authorization ID.
- Target hostname.
- Execution mode.
- Adapter ID.
- Fixture ID.
- Profile ID and version.
- Synthetic fixture ID.

The hash protects the approval decision from drifting away from the plan that was reviewed.

### Worker dispatch

`backend/app/services/run_dispatch_service.py`:

- Checks `WORKER_ENABLED`.
- Checks Redis if required.
- Revalidates run scope.
- Creates a dispatch outbox row.
- Creates an initial dispatch attempt.
- Changes the run to `queued`.
- Uses an allowlisted task name.

Supported task names:

```text
synthetic.run
controlled_local.run
authorized_config.run
```

The allowlist is in `backend/app/workers/celery_app.py`.

### Worker implementation

A genuine Celery task is in `backend/app/workers/controlled_local_tasks.py`:

```python
@celery_app.task(
    name=LOCAL_TASK_NAME,
    bind=False,
    ignore_result=True,
    soft_time_limit=10,
    time_limit=15,
)
def controlled_local_run(
    run_id: str,
    plan_hash: str,
    fixture_id: str,
    correlation_id: str,
    attempt_number: int,
):
    payload = validate_controlled_local_run_payload({...})
    db = get_session_factory()()
    try:
        return execute_controlled_local_run(db, payload)
    finally:
        db.close()
```

### Pause, resume and cancellation

The API exposes:

- `POST /api/v1/runs/{run_id}/pause`
- `POST /api/v1/runs/{run_id}/resume`
- `POST /api/v1/runs/{run_id}/cancel`

Pause and resume update state and record run events.

Cancellation behavior:

- Cancellable states become `cancelling` or `cancelled`.
- Running execution observes cancellation checks.
- Adapter cancellation is recorded.
- Run status and result summary are persisted.

The implementation uses state transitions and bounded executor checks rather than OS process termination.

### Race handling

Approval and execution are revalidated in the database:

- The run is loaded with a row lock.
- Approval must remain current.
- Scope and target state are rechecked.
- The stored plan hash must match.
- The worker payload must match the run.

## 10. Module 7 - Vulnerability Management and Reporting

### Finding lifecycle

`backend/app/models/finding.py` defines:

- Assessment.
- Target.
- Title.
- Category.
- Severity.
- Status.
- Risk priority.
- Risk score.
- Origin.
- Execution mode.
- Source profile or fixture provenance.
- Affected component.
- Description.
- Remediation guidance.

Severity values include:

```text
info
low
medium
high
critical
```

Status transitions are in `backend/app/services/finding_service.py`:

```python
_ALLOWED_STATUS_TRANSITIONS = {
    FindingStatus.OPEN: {FindingStatus.TRIAGED},
    FindingStatus.TRIAGED: {
        FindingStatus.REMEDIATED,
        FindingStatus.FALSE_POSITIVE,
        FindingStatus.ACCEPTED_RISK,
    },
    FindingStatus.REMEDIATED: {FindingStatus.OPEN},
    FindingStatus.FALSE_POSITIVE: {FindingStatus.OPEN},
    FindingStatus.ACCEPTED_RISK: set(),
}
```

Risk acceptance is Admin-only. The finding creator cannot accept their own risk.

Severity override is also restricted:

- Only an Admin can change severity.
- The creator cannot approve their own severity change.

### Evidence

`backend/app/models/finding_evidence.py` stores:

- Finding ID.
- Evidence type.
- Evidence reference.
- Description.
- Provenance.
- Origin.
- Execution mode.
- Sanitized payload.
- Canonical integrity hash.

Evidence creation routes are in `backend/app/api/v1/findings.py`.

### Report workflow

Reports require:

- An existing assessment.
- Completed assessment status.
- A completed assessment snapshot.

Report types:

```text
technical
executive
remediation
full
```

Report formats:

```text
pdf
html
json
markdown
```

The report service is `backend/app/services/phase5_report_service.py`.

It creates a report document from:

- Assessment snapshot.
- Snapshot finding rows.
- Execution modes.
- Execution runs.
- Assessment metadata.
- Target and scope metadata.
- Evidence aggregates.
- Provenance.
- Timeline.
- Limitations.

### Genuine report renderer

`backend/app/services/report_renderers.py` contains:

```python
class JsonReportRenderer:
    format = "json"

    def render(self, document: ReportDocument) -> bytes:
        safe = sanitize_mapping(document)
        return (
            json.dumps(safe, sort_keys=True, ensure_ascii=False, indent=2)
            + "\n"
        ).encode("utf-8")
```

HTML uses Jinja2 with HTML autoescaping. PDF uses ReportLab.

### Report storage

`backend/app/services/report_storage.py`:

- Stores reports beneath `REPORT_STORAGE_DIR`.
- Uses report-ID-based storage keys.
- Replaces files atomically.
- Enforces a 100 MiB artifact limit.
- Rejects path escape.
- Computes SHA-256 artifact digests.

Report storage and report metadata are protected by report routes.

## 11. Authentication and Authorization Implementation

### Authentication

Login is in `backend/app/services/auth_service.py`.

A login:

1. Looks up email.
2. Verifies Argon2 password hash.
3. Checks active status.
4. Updates `last_login_at`.
5. Creates a signed JWT.
6. Writes a successful login audit event.

### Password hashing

`backend/app/core/security.py` uses Argon2:

```python
_password_hasher = PasswordHasher()

def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return _password_hasher.verify(
            plain_password,
            hashed_password,
        )
    except (VerifyMismatchError, InvalidHashError):
        return False
```

Argon2 is used rather than reversible password storage.

### JWT structure

The access token payload contains:

```text
sub
role
type = access
iat
exp
```

JWT validation requires `sub`, `exp`, `iat` and `type`. An expired or invalid token is rejected.

### RBAC dependency

`backend/app/api/deps.py` provides `require_roles()`.

A genuine excerpt:

```python
if current_user.role not in allowed_roles:
    audit_service.record_event(
        event_type="auth.access_denied",
        resource_type="route",
        resource_id=request.url.path[:64],
        action=request.method,
        outcome=AuditOutcome.DENIED,
        actor=current_user,
    )
    raise AuthorizationError(
        "You do not have permission to perform this action."
    )
```

This means authorization is enforced server-side, not only hidden in React.

### Initial Admin bootstrap

The system can bootstrap the first administrator through the CLI.

`bootstrap_initial_admin()`:

- Locks `bootstrap_state`.
- Creates one bootstrap state row.
- Prevents repeated bootstrap.
- Rejects bootstrap if an active Admin exists.
- Assigns the initial user the `admin` role.
- Records a strict audit event.

Development self-registration:

- Must not run in production.
- Requires `ALLOW_DEV_REGISTRATION=true`.
- Assigns new users the `analyst` role.

## 12. Complete Database Explanation

### Core identity tables

#### `users`

Stores:

- UUID primary key.
- Email.
- Full name.
- Argon2 hash.
- Role.
- Active state.
- Last-login timestamp.
- Creation/update timestamps.

Email is unique.

#### `bootstrap_state`

A singleton row with ID `1`.

Stores:

- Initial Admin ID.
- Bootstrap timestamp.

### Governance tables

#### `targets`

Stores target metadata and authorization confirmation.

Important foreign keys:

- `created_by -> users.id`
- `updated_by -> users.id`

#### `target_credentials`

Stores:

- Target ID.
- Credential name.
- Encrypted ciphertext.
- Nonce.
- Key identifier.
- Metadata.
- Active state.
- Created/updated actors.

Credential values are write-only.

#### `scope_policies`

Stores:

- Target ID.
- Version.
- Allowed hosts/lab identifiers.
- Allowed paths.
- Excluded paths.
- Maximum request count.
- Scan intensity.
- Authorization status.
- Policy status.
- Expiry.
- Creator/reviewer/revoker IDs.

#### `audit_logs`

Stores append-only audit events:

- Event type.
- Resource type.
- Resource ID.
- Action.
- Outcome.
- Actor.
- Actor email.
- Correlation ID.
- Metadata.
- Timestamp.

### Assessment tables

#### `assessments`

Stores:

- Target ID.
- Scope policy ID.
- Name.
- Description.
- Assessment type.
- Status.
- Notes.
- Submission/review/approval IDs and timestamps.
- Completion/cancellation state.
- Creator/updater IDs.

#### `assessment_runs`

Stores the exact pinned run plan:

- Assessment ID.
- Run number.
- Status.
- Revision.
- Submitted/approved IDs.
- Scope policy ID and version.
- Authorization ID.
- Target hostname.
- Execution mode.
- Adapter ID.
- Local fixture ID.
- Profile and profile version.
- Synthetic fixture ID.
- 64-character plan hash.
- Correlation ID.
- Idempotency key.
- Attempt count.
- Deadlines.
- Result summary.
- Failure code.

#### `run_approvals`

Stores immutable review decisions.

#### `run_events`

Stores ordered run events with:

- Sequence number.
- Event type.
- Previous status.
- New status.
- Actor.
- Correlation ID.
- Payload.

#### `run_dispatch_outbox`

Stores durable dispatch requests and state.

#### `run_dispatch_attempts`

Stores ordered retry attempts, result codes and timestamps.

### Finding tables

#### `findings`

Stores finding records and remediation metadata.

#### `finding_evidence`

Stores evidence records and canonical integrity hashes.

#### `assessment_authorizations`

Stores authorization grants and ownership verification.

#### `finding_import_batches`

Stores import batch provenance.

#### `finding_sources`

Links imported source records to normalized findings.

#### `finding_score_assessments`

Stores CVSS and human score assessments.

#### `finding_intelligence_runs`

Stores advisory/normalization run records.

#### `finding_review_items`

Stores record-only review recommendations.

### Inventory tables

- `asset_import_batches`
- `discovered_assets`
- `openapi_import_batches`
- `api_operations`
- `protocol_inventory_imports`

These persist local/imported inventory rather than live third-party discovery.

### History and reporting tables

- `assessment_snapshots`
- `assessment_finding_snapshots`
- `assessment_comparisons`
- `report_records`
- `report_artifacts`

### Simplified ER diagram

```text
users
  |
  +-- creates --> targets
  |                 |
  |                 +-- has --> scope_policies
  |                 |
  |                 +-- used by --> assessments
  |                                      |
  |                                      +-- has --> findings
  |                                      |             |
  |                                      |             +-- evidence
  |                                      |
  |                                      +-- has --> assessment_runs
  |                                                    |
  |                                                    +-- run_approvals
  |                                                    +-- run_events
  |                                                    +-- run_dispatch_outbox
  |                                                    |       |
  |                                                    |       +-- attempts
  |                                                    |
  |                                                    +-- findings
  |
  +-- creates --> assessment_authorizations
  +-- reviews --> run approvals / scope policies
  +-- creates --> audit_log events
```

### Migration approach

Alembic migrations use revision IDs and `down_revision`.

The merge migration in `backend/alembic/versions/20261210_0013_merge_20261210_heads.py` contains no schema operations because the three branches already contain the schema changes.

The Docker entrypoint applies:

```text
alembic upgrade head
```

before starting Uvicorn.

The entrypoint can also verify an acceptance-test database identity so test runs do not accidentally modify the authoritative database.

## 13. Complete End-to-End Workflow

```text
Application startup
  -> Docker services start
  -> Alembic upgrades database
  -> FastAPI starts
  -> Worker starts
  -> Frontend loads

Login
  -> POST /auth/login
  -> Verify Argon2
  -> Create JWT
  -> Frontend stores token
  -> GET /auth/me
  -> Protected routes render

Dashboard
  -> Read health
  -> Read summary
  -> Read trends
  -> Read recent assessments/findings
  -> React Query renders cards and charts

Target
  -> Create target
  -> Confirm authorization metadata
  -> Create scope policy
  -> Review/activate policy
  -> Activate target
  -> Audit events recorded

Assessment
  -> Select active target and policy
  -> Create assessment
  -> Attach authorization record
  -> Create assessment run
  -> Generate pinned plan hash

Submission
  -> Analyst submits run
  -> Status changes pending_approval
  -> Independent Admin reviews

Approval
  -> Revalidate target
  -> Revalidate scope
  -> Revalidate authorization
  -> Record approval
  -> Status approved
  -> Dispatch only by Admin

Worker
  -> Redis broker receives task
  -> Celery worker loads task
  -> Stored run reloaded with row lock
  -> Approval rechecked
  -> Run status running
  -> Controlled adapter executes
  -> Observations normalized
  -> Findings/evidence persisted
  -> Run status completed

Review
  -> Findings listed
  -> Evidence inspected
  -> Finding status updated
  -> Remediation tracked
  -> Risk acceptance if Admin-approved

Report
  -> Complete assessment snapshot
  -> Assemble sanitized document
  -> Render PDF/HTML/JSON/Markdown
  -> Store artifact
  -> Return download route
  -> Audit report access
```

### Step detail

#### Application startup

The backend container applies migrations before Uvicorn starts.

PostgreSQL and Redis must be healthy. The worker profile starts separately.

#### Login

`frontend/src/features/auth/AuthContext.tsx` stores the JWT in `sessionStorage`.

On reload:

- The token is read.
- `/auth/me` validates it.
- If validation fails, the token is removed.

#### Dashboard

`frontend/src/features/dashboard/DashboardPage.tsx` calls:

- `/health`
- `/dashboard/summary`
- `/dashboard/trends`
- `/dashboard/recent-assessments`
- `/dashboard/recent-findings`

It is backed by stored PostgreSQL records, not live scanner output.

#### Target creation

Admin or Analyst uses `POST /targets`.

The backend:

- Validates the payload.
- Creates target metadata.
- Records creator.
- Writes an audit event.

#### Scope policy

A policy is created for the target and must be reviewed and activated before execution.

The policy controls:

- Scope status.
- Authorization status.
- Allowed identifiers.
- Paths.
- Exclusions.
- Expiry.
- Intensity.

#### Assessment and run

The assessment is pinned to the target and policy.

A run separately pins:

- Execution mode.
- Adapter.
- Profile.
- Authorization.
- Plan hash.

#### Worker execution

The worker:

- Revalidates governance state.
- Uses an allowlisted task name.
- Validates the payload.
- Opens a database transaction.
- Executes a fixture or approved configuration adapter.
- Persists findings and evidence.

#### Report generation

The report is snapshot-bound.

This prevents report output from changing silently if later findings are edited.

## 14. Frontend Routes and Pages

### Dashboard

Data source:

- Health endpoint.
- Dashboard summary.
- Dashboard trends.
- Recent assessments.
- Recent findings.

It displays stored counts and distributions.

### Targets and Scope

Functions:

- Search and filter targets.
- Create/edit targets.
- Activate/deactivate/archive.
- Configure scope policies.
- Simulate scope decisions.
- Store authorization metadata.

### Assessments

Functions:

- Create assessments.
- Attach target and scope.
- Submit/review/cancel/complete assessment records.
- Add authorization records.
- Select synthetic profiles.

### Assessment Runs

Functions:

- View run status.
- Submit runs.
- Admin approve/reject.
- Dispatch.
- Pause/resume/cancel.
- View event history.
- View dispatch status.

### Reconnaissance

The current page imports synthetic assets. It does not initiate live Playwright crawling from the UI.

### Assets and Endpoints

Displays and imports:

- Synthetic hosts.
- Applications.
- Services.
- REST endpoint metadata.

### Web Assessment

Displays synthetic web profiles. It does not directly launch a live ZAP or Nuclei assessment.

### API Assessment

Displays:

- OpenAPI import controls.
- Operation inventory.
- Parameter metadata.
- GraphQL SDL fixtures.
- WebSocket fixture inventory.

### Findings

Supports:

- Listing findings.
- Filtering.
- Evidence viewing.
- Finding updates.
- Status transitions.
- Risk summary.

### Security Intelligence

Supports:

- Creating authorization records.
- Importing structured findings.
- CVSS assessments.
- Finding source review.
- Local advisory records.

### Finding Review Queue

Displays record-only review items and decisions.

It does not execute external validation tests.

### Reports

Supports:

- Report creation.
- Report format selection.
- Report type selection.
- Download.
- Retirement.

### Assessment History

Displays:

- Assessment snapshots.
- Cross-run finding changes.
- New/Persisting/Resolved classification.

### Assessment Comparison

Compares snapshot finding data.

### Audit Logs

Displays append-only event records.

The frontend route is:

```text
/audit-logs
```

### Settings

Displays operator session and runtime execution boundary status.

It is not a credentials or external integration configuration page.

## 15. Security Architecture

### Authentication

Implemented:

- Argon2 password verification.
- JWT access token.
- Token expiry.
- Active-user lookup.
- Account disablement.
- Development registration restrictions.
- Initial-admin bootstrap.

### Password and secret handling

Implemented:

- Argon2 password hashes.
- JWT secret configuration.
- Redis password protection.
- AES-256-GCM target credentials.
- Separate encryption key setting.
- Write-only credential fields.
- Environment secret placeholders rejected.

### Role authorization

Implemented:

- Route-level role dependencies.
- Admin/Analyst/Viewer role enum.
- Denied access audit events.
- Admin-only run review.
- Admin-only risk acceptance.
- Analyst-only authorization record creation.
- Severity-change restrictions.

### Scope enforcement

Implemented:

- Active target validation.
- Authorization confirmation.
- Active scope policy.
- Approved authorization.
- Policy expiry.
- Protected-host denylist.
- Host/path validation.
- Fixed fixture scope.
- Fixed HTTPS homepage scope.

### Maker-checker control

Implemented:

- Independent review.
- Creator/submitter rejection.
- Stale revision rejection.
- Plan hash matching.
- Approval expiry.
- Scope revalidation before dispatch and execution.

### Audit logging

The system records authentication and many administrative actions.

Audit writes can be strict, meaning required audit persistence failures block or invalidate the action depending on the service behavior.

### Input validation

Pydantic validates:

- Request bodies.
- Response schemas.
- UUID values.
- Enum values.
- String bounds.
- Numeric bounds.
- File formats.

Additional sanitization limits:

- String length.
- Collection size.
- Metadata depth.
- Metadata size.
- Secret-like key names.
- JWT and bearer credentials.

### Database protection

Implemented:

- SQLAlchemy parameterized ORM operations.
- Foreign key relationships.
- Constraints.
- Unique indexes.
- Risk-score range checks.
- Execution-mode checks.
- Run revision and plan hash constraints.
- Transactional mutations.

### Worker protection

Implemented:

- Explicit task-name allowlist.
- JSON-only task configuration.
- Limited task queue.
- Ack-late settings.
- Worker prefetch limits.
- Fixed task payload validation.
- Fixed fixture and HTTPS configuration boundaries.

ZAP and Nuclei containers are opt-in profiles and are not connected to normal run dispatch.

## 16. Testing and Current Status

### Frontend

The frontend suite was rechecked:

- 16 test files passed.
- 54 tests passed.

Coverage includes:

- Login and authentication state.
- Navigation.
- Dashboard.
- Targets and scope.
- Assessments.
- Runs.
- Findings.
- Audit logs.
- Security intelligence.
- OpenAPI/protocol inventory.
- History/comparison/report pages.
- API client behavior.
- Permission and error states.

### Backend

The latest repository evidence reports:

- 186 backend tests passed.
- 12 warnings.

Backend test categories include:

- Health and authentication.
- Target scope and governance.
- Assessment creation and runs.
- Dispatcher and outbox behavior.
- Finding/evidence behavior.
- CVSS.
- Security intelligence.
- Audit infrastructure.
- Synthetic profiles.
- Controlled browser crawling.
- OpenAPI/protocol inventory.
- Authorized configuration.
- Database identity.
- Queue infrastructure.
- Report renderers.

### Lint and build

Previously reported:

- Backend Ruff passed.
- Frontend TypeScript/lint passed.
- Frontend production build passed.

No application source changes were made during this inspection.

### Docker and readiness

Previously verified:

- PostgreSQL healthy.
- Redis healthy.
- Backend healthy.
- Worker profile healthy.
- Frontend healthy.
- Controlled fixture healthy.
- Report storage healthy.
- Migration head applied.

### What tests do not prove

The suite does not prove:

- Arbitrary internet scanning.
- Public production readiness.
- Live ZAP/Nuclei target execution.
- Credential replay.
- External AI correctness.
- Multi-user distributed authorization testing.
- Real penetration-test coverage.

## 17. Limitations and Future Scope

### External AI

Status: deferred.

No Gemini/OpenAI integration exists. The local rule-based advisory provider is the only AI-like component.

### ZAP/Nuclei

Status: scaffolded and disabled.

Docker files and manifest contracts exist, but normal run dispatch cannot execute caller-specified live targets.

### Credential replay

Status: deferred.

Credentials can be encrypted and stored, but replay for BOLA/BFLA testing is not implemented.

### Arbitrary scanning

Status: not implemented.

The crawler only accesses:

```text
controlled-fixture:8081
/web/config
/api/openapi.json
```

### Public deployment

Status: not verified.

The system is designed for a local or isolated environment.

A future production deployment would require:

- Production ingress and TLS.
- External worker-network authorization.
- Reviewed secret storage.
- Scanner licenses.
- Separate runner infrastructure.
- Target allowlists.
- Egress isolation.
- Independent security testing.
- Operational monitoring.

### GraphQL and WebSocket

Status: fixture inventory only.

The repository parses:

- GraphQL SDL.
- WebSocket endpoints.

It does not establish live GraphQL or WebSocket network sessions.

### Authorized HTTPS configuration

Status: implemented as one bounded configuration request.

The adapter:

- Requires an exact HTTPS homepage.
- Rejects redirects.
- Performs one fixed request.
- Inspects certificate/TLS metadata and headers.
- Does not crawl or submit credentials.

## 18. Practical Conclusion

ReconTact Matrix currently achieves:

- Governed target and scope management.
- Human-controlled assessment lifecycle.
- Independent approval.
- Fixed safe assessment execution.
- Synthetic and fixture inventory.
- Finding and evidence normalization.
- CVSS and local intelligence records.
- Snapshot-bound reporting.
- Audit logging.
- Local Docker deployment.

It does not currently claim full automated penetration testing or external AI-assisted live analysis.
