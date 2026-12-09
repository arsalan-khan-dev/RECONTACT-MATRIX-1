# ReconTact Matrix - Milestone B Assessment Run & Worker Architecture

**Status: Architecture and implementation-ready design only.**

This document defines Milestone B after Phase 1-6 implementation/Milestone A hardening. It
does not implement workers, queue dispatch, target interaction, reconnaissance, scanners,
exploitation, credentials, or active assessment execution.

The initial worker implementation must be synthetic-only: local/mock task handlers, lifecycle
management, queue reliability tests, approval records, audit/correlation data, progress metadata,
and record-only results. Real-environment execution requires a separate approved security review
and scope-enforcement implementation.

## 1. Existing Architecture Assessment

### 1.1 Implemented control plane

- FastAPI/Pydantic API modular monolith.
- PostgreSQL/Alembic data store and UUID models.
- JWT authentication and `admin`/`analyst`/`viewer` RBAC.
- Target and scope-policy governance records.
- Assessment lifecycle as a record-management state machine:
  `draft -> pending_approval -> approved -> in_progress -> completed/cancelled`.
- Finding/evidence, CVSS/confidence, synthetic/authorized imports, and report workflows.
- Strict-style audit service and correlation middleware.
- Phase 5 immutable assessment snapshots and comparisons.
- Redis container and Redis health checks.
- React/TypeScript/Tailwind/React Query frontend.

Relevant evidence:

- `backend/app/models/assessment.py`
- `backend/app/services/assessment_service.py`
- `backend/app/models/scope_policy.py`
- `backend/app/services/scope_governance_service.py`
- `backend/app/models/audit_log.py`
- `backend/app/services/audit_service.py`
- `backend/app/models/assessment_history.py`
- `backend/app/models/security_intelligence.py`
- `backend/app/models/reporting.py`
- `deploy/docker-compose.yml`
- `deploy/docker-compose.prod.yml`

### 1.2 Explicitly absent execution components

- No Celery dependency or worker process.
- No Celery task module or result backend.
- No job outbox or dispatch attempt table.
- No Redis broker subscription or consumer.
- No run state model separate from assessment status.
- No worker leases, heartbeats, retries, backoff, or cancellation flags.
- No actual target HTTP, browser, ZAP, Nuclei, DNS, or scanner integration.
- No credential vault or test-account replay.
- No real `pause/stop/resume` execution mechanism.

Current `AssessmentStatus.IN_PROGRESS` means record-management activity only. Starting an
assessment must not be treated as queueing or executing work.

## 2. Proposed Milestone B Architecture

### 2.1 Current architecture

```mermaid
flowchart LR
    UI[React Frontend] --> API[FastAPI API]
    API --> PG[(PostgreSQL)]
    API --> RBAC[JWT and RBAC]
    API --> AUDIT[Strict AuditService]
    API --> REDIS[Redis Health Only]
    UI --> REPORTS[Snapshot and Report APIs]
    REPORTS --> STORE[Local Report Storage]
```

### 2.2 Proposed Milestone B architecture

```mermaid
flowchart LR
    UI[React Run UI] --> API[FastAPI Run API]
    API --> AUTH[RBAC and Maker-Checker]
    API --> PG[(PostgreSQL Runs and Outbox)]
    API --> AUDIT[Append-only Audit]
    PG --> DISPATCH[Transactional Dispatcher]
    DISPATCH --> BROKER[(Redis Broker)]
    BROKER --> WORKER[Synthetic Celery Worker]
    WORKER --> PG
    WORKER --> RESULTS[Run Events and Summaries]
    UI --> PG
```

Redis is a broker and operational signal store, not the source of truth. PostgreSQL owns run,
approval, event, lease, attempt, result, and audit state.

No synthetic worker may call an HTTP, DNS, subprocess, scanner, browser, or credential API.

### 2.3 Component responsibilities

| Component | Responsibility |
|---|---|
| FastAPI | Validate run requests, enforce RBAC, create/approve/queue/cancel/ resume runs, and expose run state |
| PostgreSQL | Run state, events, approvals, attempts, result summaries, idempotency, and audit transactions |
| Outbox/dispatcher | Publish approved tasks reliably without two-phase transaction ambiguity |
| Redis | Broker delivery, short-lived lease/control hints, and optional result metadata |
| Synthetic Celery worker | Execute allowlisted local/mock task handlers and persist bounded progress/results |
| Frontend | Display server-authoritative run state, events, approvals, and controls |

## 3. State Machine

Use separate run states; do not overload `AssessmentStatus`.

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> PENDING_APPROVAL: submit
    DRAFT --> REJECTED: reject_before_queue
    PENDING_APPROVAL --> APPROVED: independent admin approval
    PENDING_APPROVAL --> REJECTED: independent rejection
    PENDING_APPROVAL --> EXPIRED: approval or scope expiry
    APPROVED --> QUEUED: approved queue operation
    APPROVED --> CANCELLED: authorized cancellation
    APPROVED --> EXPIRED: approval expires
    QUEUED --> DISPATCHING: dispatcher claims run
    DISPATCHING --> RUNNING: worker acknowledges
    DISPATCHING --> QUEUED: claim timeout
    DISPATCHING --> FAILED: dispatch attempt exhausted
    RUNNING --> PAUSE_REQUESTED: authorized pause
    PAUSE_REQUESTED --> PAUSED: worker checkpoint
    PAUSED --> RESUME_REQUESTED: authorized resume
    RESUME_REQUESTED --> RUNNING: worker reclaims
    RUNNING --> CANCELLING: authorized cancellation
    PAUSED --> CANCELLING: authorized cancellation
    PAUSE_REQUESTED --> CANCELLING: authorized cancellation
    CANCELLING --> CANCELLED: worker/controller finalizes
    RUNNING --> COMPLETED: terminal success
    RUNNING --> FAILED: terminal task failure
    QUEUED --> CANCELLED: authorized cancellation
    DISPATCHING --> CANCELLED: authorized cancellation
    FAILED --> [*]
    COMPLETED --> [*]
    CANCELLED --> [*]
    REJECTED --> [*]
    EXPIRED --> [*]
```

Recommended final state set:

- `DRAFT`
- `PENDING_APPROVAL`
- `APPROVED`
- `QUEUED`
- `DISPATCHING`
- `RUNNING`
- `PAUSE_REQUESTED`
- `PAUSED`
- `RESUME_REQUESTED`
- `CANCELLING`
- `CANCELLED`
- `COMPLETED`
- `FAILED`
- `EXPIRED`
- `REJECTED`

### 3.1 Transition rules

| Transition | Allowed actor | Conditions |
|---|---|---|
| DRAFT -> PENDING_APPROVAL | Analyst or admin submitter | Run scope/profile/snapshot valid |
| PENDING_APPROVAL -> APPROVED | Independent admin | Maker/checker separation, bounded rationale, valid scope |
| PENDING_APPROVAL -> REJECTED | Independent admin | Rationale required |
| APPROVED -> QUEUED | Admin or authorized scheduler | Live approval, scope, and synthetic profile valid |
| QUEUED/DISPATCHING -> CANCELLED | Admin or submitter with cancellation permission | Cancellation state/version lock |
| RUNNING -> PAUSE_REQUESTED | Admin or submitter with run permission | Worker-safe checkpoint supported |
| PAUSE_REQUESTED -> PAUSED | System or worker | Worker persists checkpoint |
| PAUSED -> RESUME_REQUESTED | Admin or authorized operator | Scope/approval revalidation |
| RESUME_REQUESTED -> RUNNING | System/worker | New lease and immutable plan hash |
| Running/paused -> CANCELLING | Admin or submitter | Cancellation requested atomically |
| Any active state -> EXPIRED | System | Approval or authorization validity expires |

Terminal states reject normal state-changing requests. Stale state/revision requests return
`409 stale_resource`; unauthorized transitions return `403`; invalid transitions return
`409 invalid_run_transition`.

Concurrency protection uses PostgreSQL row locks and optimistic `updated_at`/revision checks.
The worker must not claim a run whose approval, scope, or cancellation state is stale.

### 3.2 Three approval concepts

1. **Assessment-record approval:** Existing assessment lifecycle approval; it approves governance
   metadata and scope pinning. It does not permit execution.
2. **Scope/authorization approval:** Existing scope and authorization records establish a target,
   scope policy, purpose, and validity window. They do not independently prove legal permission.
3. **Run-execution approval:** A separate `RunApproval` binds an exact run plan/profile/scope
   snapshot and approver. Queue admission and each worker checkpoint require a valid run approval.

No finding review, risk acceptance, or assessment approval should be interpreted as run approval.

## 4. AssessmentRun Lifecycle Sequence

```mermaid
sequenceDiagram
    actor Analyst
    participant API
    participant PG as PostgreSQL
    actor Admin
    participant Broker as Redis Broker
    participant Worker as Synthetic Worker

    Analyst->>API: Create draft synthetic run
    API->>PG: Lock assessment/scope, create Run and DRAFT
    Analyst->>API: Submit run for approval
    API->>PG: PENDING_APPROVAL + audit event
    Admin->>API: Approve exact run plan
    API->>PG: APPROVED, immutable plan hash, RunApproval
    Admin->>API: Queue approved run
    API->>PG: QUEUED + outbox event
    API->>Broker: Publish task reference
    Worker->>Broker: Claim task
    Worker->>PG: Validate approval/scope/lease
    PG-->>Worker: RUNNING lease
    Worker->>PG: Synthetic progress/events
    Worker->>PG: COMPLETED + result summary
    PG-->>API: Authoritative run state
```

## 5. Failure and Retry Sequence

```mermaid
sequenceDiagram
    participant API
    participant PG as PostgreSQL
    participant Broker as Redis
    participant Worker

    API->>PG: QUEUED and outbox event
    API->>Broker: Publish run task
    Broker-->>Worker: At-least-once delivery
    Worker->>PG: Claim or reject idempotency key
    alt Worker crash
        Worker-->>Broker: no acknowledgement
        Broker-->>Worker: redelivery
        Worker->>PG: stale attempt recovery
    else Transient task failure
        Worker->>PG: FAILED_ATTEMPT with retry metadata
        API->>PG: schedule bounded retry
        API->>Broker: retry with backoff
    else Retry exhausted
        Worker->>PG: terminal FAILED
    else Cancellation race
        API->>PG: CANCELLING
        Worker->>PG: cancellation check
        PG-->>Worker: do not continue
    end
```

Retry rules:

- No retry for invalid synthetic input or policy/authorization failure.
- Retry only stable infrastructure errors.
- Maximum attempt count and maximum elapsed time are persisted.
- Exponential backoff with jitter.
- Duplicate deliveries use a task UUID and idempotency key.
- Worker writes are fenced by run revision/lease.
- Stale worker results are rejected.
- Broker loss does not lose PostgreSQL state; a reconciler/dispatcher retries pending outbox rows.

## 6. Database Schema Proposal

### Essential entities

#### `assessment_runs`

```text
id UUID PK
assessment_id UUID FK assessments.id RESTRICT
run_number int positive
status enum
submitted_by UUID FK users.id RESTRICT
approved_by UUID FK users.id SET NULL
approved_at TIMESTAMPTZ
scope_policy_id UUID FK scope_policies.id RESTRICT
scope_policy_version int
authorization_id UUID FK assessment_authorizations.id RESTRICT/SET NULL
profile_id varchar
profile_version varchar
plan_hash varchar(64)
correlation_id varchar(64)
idempotency_key varchar(128)
current_attempt int
requested_at TIMESTAMPTZ
queued_at TIMESTAMPTZ
started_at TIMESTAMPTZ
paused_at TIMESTAMPTZ
cancelling_at TIMESTAMPTZ
cancelled_at TIMESTAMPTZ
completed_at TIMESTAMPTZ
deadline_at TIMESTAMPTZ
cancel_reason text
failure_code varchar
created_at/updated_at
UNIQUE(assessment_id, run_number)
UNIQUE(idempotency_key)
INDEX(assessment_id,status,created_at)
```

#### `run_events`

```text
id UUID PK
run_id UUID FK assessment_runs.id CASCADE/RESTRICT
sequence_no int
event_type varchar
previous_status enum
new_status enum
actor_id UUID FK users.id SET NULL
correlation_id varchar
payload_json jsonb bounded/sanitized
created_at TIMESTAMPTZ
UNIQUE(run_id,sequence_no)
INDEX(run_id,created_at)
```

#### `run_approvals`

```text
id UUID PK
run_id UUID FK assessment_runs.id RESTRICT
decision enum(pending,approved,rejected,revoked)
submitted_by UUID FK users.id RESTRICT
reviewer_id UUID FK users.id RESTRICT/SET NULL
rationale text
plan_hash varchar
scope_policy_id/version
authorization_id
profile_id/version
valid_until TIMESTAMPTZ
created_at/reviewed_at
UNIQUE(run_id) for the active final decision or append-only decision history
```

Decision history may use one row per decision with `decision_number` and a unique `(run_id,
decision_number)` constraint.

#### `worker_task_metadata`

```text
id UUID PK
run_id UUID FK assessment_runs.id RESTRICT
task_uuid varchar(64) UNIQUE
attempt_no int
state enum(pending,dispatched,claimed,running,succeeded,failed,stale)
celery_task_name varchar allowlisted
queue_name varchar
broker_message_id varchar
lease_owner varchar
lease_expires_at TIMESTAMPTZ
dispatched_at/claimed_at/heartbeat_at/completed_at
retry_count int
failure_code varchar
payload_hash varchar
```

#### `run_result_summaries`

```text
id UUID PK
run_id UUID FK assessment_runs.id RESTRICT UNIQUE
schema_version varchar
outcome enum
stage_counts jsonb
duration_ms int
summary_json jsonb bounded/sanitized
content_hash varchar
created_at/updated_at
```

Do not store credentials, raw requests/responses, command lines, URLs, binary evidence, or
arbitrary worker payloads.

### Optional later entities

- Run snapshot/effective scope record.
- Worker heartbeat/registration.
- Outbox table.
- Stage result summary per stage.
- Synthetic fixture manifest.
- Retry schedule table.
- Queue/capacity metrics.

For the first implementation, a small outbox table should be considered essential because Redis
delivery can be lost or duplicated.

### 6. API Contract Proposal

All routes use `/api/v1`, JWT auth, Pydantic, role dependencies, correlation IDs, and strict audit
events.

| Method | Route | Roles | Request | Response | Errors |
|---|---|---|---|---|---|
| POST | `/assessments/{assessment_id}/runs` | admin, analyst | profile ID/version, synthetic fixture ID, idempotency key, expected assessment revision | Run read with DRAFT state | 409 stale/conflict, 422 invalid profile |
| GET | `/runs` | all authenticated | status, assessment/target, limit, offset | paginated runs | 403, 422 |
| GET | `/runs/{run_id}` | all authenticated | none | run detail | 404, 403 |
| POST | `/runs/{run_id}/submit` | admin, analyst | run revision, rationale | PENDING_APPROVAL | 409, 403 |
| POST | `/runs/{run_id}/approval` | admin only | approve/reject, rationale, plan hash/revision | APPROVED or REJECTED | 403, 409 stale, 422 |
| POST | `/runs/{run_id}/queue` | admin, analyst if delegated | expected approval/version | QUEUED | 409, 403 |
| POST | `/runs/{run_id}/cancel` | admin or authorized submitter | expected status/revision, rationale | CANCELLING/CANCELLED | 409, 403 |
| POST | `/runs/{run_id}/pause` | admin or authorized submitter | expected status/revision, reason | PAUSE_REQUESTED/PAUSED | 409, 403 |
| POST | `/runs/{run_id}/resume` | admin or authorized operator | expected status/revision, reason | RESUME_REQUESTED/RUNNING | 409, 403 |
| GET | `/runs/{run_id}/events` | all authenticated | limit/offset | ordered run events | 404,403 |
| GET | `/runs/{run_id}/results` | all authenticated | none | bounded result summary | 404,409 if no terminal result |

Audit events:

- `run.created`
- `run.submit_denied/success`
- `run.approved/rejected`
- `run.queue_denied/success`
- `run.dispatch_claimed`
- `run.running/completed/failed`
- `run.pause_requested/paused/resume_requested`
- `run.cancellation_requested/cancelled`
- `run.expired`

Audit metadata is sanitized: IDs, state, revision, plan hash, attempt, queue name, failure code,
correlation ID, actor, and rationale length—not secrets or raw payloads.

## 7. Queue and Worker Design

### 7.1 Submission

- API atomically creates `AssessmentRun`, initial `RunEvent`, and outbox record.
- Run is idempotent on `idempotency_key`.
- API never sends arbitrary worker commands or target URLs.
- Queue dispatch is a separate transaction/outbox dispatcher.

### 7.2 Worker tasks

Allowlist exact names:

- `synthetic.run`
- `synthetic.lifecycle_probe`
- `synthetic.result_fixture`

The task body receives:

- run ID
- immutable plan hash
- synthetic profile ID
- correlation ID
- attempt number

No network, credential, DNS, subprocess, browser, ZAP, Nuclei, Playwright, or scanner capability
is imported in the synthetic worker image.

### 7.3 Acknowledgement and retry

- Ack only after terminal state or a persisted attempt result.
- Reject task at claims when an unknown task name or stale plan hash is supplied.
- Retry infrastructure failure with backoff and maximum attempts.
- Retry failures after process crash by redelivery and stale lease checks.
- Terminal runs ignore duplicate deliveries.

### 7.4 Redis responsibilities

Redis should transport Celery messages and bounded temporary controls. PostgreSQL remains
authoritative for state and history.

Production Redis should use protected internal networking, authentication/TLS when available,
bounded memory, eviction policy appropriate to broker reliability, and persistence for broker
durability if operationally required.

## 8. Frontend Workflow

### P1 run UI

- `/runs`
- `/runs/:runId`

- Read-only, paginated run history with assessment filtering and status badges.
- Run detail with server-authoritative lifecycle fields, latest approval metadata, and ordered events.
- Show the existing dispatch outbox status and attempts; delivery is transport state, not evidence
  that assessment work executed.
- Loading, empty, retryable error, and 403 states for list, detail, events, and dispatch status.
- Do not expose run creation, approval, dispatch/retry mutations, or worker execution controls in
  this P1 surface.

Do not infer progress by UI timers or fabricate completed state.

Future execution controls and result summaries require separate, approved contracts and are out of
scope for this read-only UI.

## 9. Testing Strategy

### Unit tests

- State transition table.
- Maker/checker enforcement.
- Plan hash and scope snapshot.
- Idempotency key collision.
- Retry/backoff policy.
- Deadline and stale lease rules.

### PostgreSQL integration tests

- Row lock and stale/repeated review.
- Atomic run/event/audit transaction.
- Queue outbox insert and dispatch lease.
- Terminal state immutability.
- Scope/authorization expiry before queue and worker claim.
- Concurrent cancellation/running transitions.
- Duplicate worker claims.
- Worker crash recovery.
- Attempt/lease uniqueness.
- Migration upgrade/downgrade/re-upgrade.

### Worker tests

- Mocked synthetic handlers.
- Duplicate delivery.
- Crash between claim and completion.
- Retry exhaustion.
- Pause/cancel checkpoints.
- Unknown task rejection.
- No network/subprocess capability.

### Frontend tests

- Run list/detail loading/empty/error/403.
- Queue/approve/cancel/pause/resume controls.
- Rationale/expected revision.
- Terminal state immutable UI.
- Audit event display.

## 10. Implementation Roadmap

### B1 - Run data model and lifecycle

- Scope: one migration and run domain models/service.
- Dependencies: existing assessment, scope, authorization, audit, and maker-checker data.
- Likely files:
  - `backend/alembic/versions/..._0007_assessment_runs.py`
  - `backend/app/models/assessment_run.py`
  - `backend/app/repositories/assessment_run_repository.py`
  - `backend/app/services/assessment_run_service.py`
  - `backend/app/schemas/assessment_run.py`
  - `backend/app/api/v1/assessment_runs.py`
- Tests: lifecycle, locking, stale state, approval, audit.
- Rollback: migration downgrade if no run rows exist or via backup when data exists.

### B2 - Queue foundation

- Scope: Celery/Redis and transactional outbox.
- Dependencies: B1 run states and task registry.
- Likely files:
  - `backend/pyproject.toml`
  - `backend/app/workers/celery_app.py`
  - `backend/app/workers/outbox_dispatcher.py`
  - `backend/app/workers/tasks.py`
  - Compose worker service.
- Tests: queue submission, ack, retry, duplicate, crash/recovery.
- Rollback: disable worker service and replay/retain PostgreSQL outbox state.

### B3 - Synthetic worker execution

- Scope: local/mock handlers only. The P1 implementation supports only the
  `synthetic_only@1` profile through `synthetic.run`; it records ordered run events and a bounded
  result summary without interacting with a target.
- Dependencies: B2.
- Likely files:
  - `backend/app/workers/synthetic_tasks.py`
  - `backend/app/services/synthetic_worker_profiles.py`
- Tests: progress, terminal success/failure, no-network boundary.
- Rollback: disable synthetic profile and task registration.

### B4 - Approval, pause and cancellation

- Scope: run approval and controls.
- Dependencies: B1-B3.
- Likely files:
  - Run approval schema/model/service/API.
  - Worker checkpoint contract.
- Tests: maker/checker, expiry, scope revalidation, cancellation/pause races.
- Rollback: deny queue/worker operations through feature and state guards.

### B5 - Run frontend

- Scope: run history/detail/listeners.
- Dependencies: B1-B4 API contracts.
- Likely files:
  - `frontend/src/features/runs/`
  - `frontend/src/types/runs.ts`
  - App/navigation/API client updates.
- Tests: UI state, controls, 403/empty/error/loading.

### B6 - Reliability and security verification

- Scope: full integration and failure testing.
- Dependencies: all stages.
- Deliverables:
  - Migration tests.
  - Worker integration tests.
  - Security review.
  - Redis/queue health and recovery procedures.
- Acceptance: no unapproved queueing, no duplicate terminal writes, no stale or expired dispatch.

## 11. Risks and Open Decisions

| Risk/decision | Recommendation |
|---|---|
| Celery versus a lighter in-process queue | Celery matches proposal and separates worker processes; use only after B1 |
| Redis durability | PostgreSQL is authoritative; enable broker persistence only if restart semantics justify the operational cost |
| Exactly-once expectations | Reject as unrealistic; implement at-least-once plus idempotent tasks |
| Assessment status vs run status | Keep separate and never let run status overwrite assessment lifecycle semantics |
| Active testing | Not in B1-B6 synthetic phase; separate future review |
| Scope/authorization trust | Run approval must bind exact scope snapshot and validity; queue and worker revalidate |
| Self-approval | Run maker/checker is mandatory even if assessment approval used a separate approver |
| Target credentials | Never add credential storage or test-account replay until a separately approved security design |
| Audit volume | Use bounded event payloads and correlation indexes; define retention externally |
| Tenant isolation | Required before multi-tenant deployment, but out of B1 |

## 12. Proposed B1 Scope

B1 should implement only:

- `AssessmentRun`
- `RunEvent`
- `RunApproval`
- State transitions and database locks
- Idempotency key
- Correlation ID
- Scope-policy snapshot fields
- Audit events
- Run API create/list/detail/submit/approve/reject
- No queue, Celery dependency, pause/resume/cancellation execution, or frontend run UI

This sequence makes state and audit semantics stable before queue infrastructure is introduced.

## 13. Repository Status

- Git branch: `main`
- Migration head: `0006_milestone_a_hardening`
- No staging, commit, push, reset, discard, migration, dependency, configuration, or application
  source change was made for this design.
- Only this architecture report should be created.
- Disposable infrastructure was not started and no worker or network task was executed.
