"""Milestone B2 queue infrastructure safety tests."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from app.core.config import Settings
from app.models.assessment_run import AssessmentRunStatus
from app.models.run_dispatch import (
    RunDispatchAttemptStatus,
    RunDispatchStatus,
)
from app.services.assessment_adapters import LOCAL_TASK_NAME
from app.services.run_dispatch_service import MAX_DISPATCH_ATTEMPTS, RunDispatchService
from app.services.synthetic_worker_profiles import (
    SYNTHETIC_PROFILE_ID,
    SYNTHETIC_PROFILE_VERSION,
    SYNTHETIC_RUN_TASK_NAME,
    synthetic_run_payload,
    validate_synthetic_run_payload,
)
from app.workers.authorized_config_tasks import authorized_config_run
from app.workers.celery_app import (
    ALLOWED_TASK_NAMES,
    HEALTH_TASK_NAME,
    OUTBOX_DISPATCH_TASK_NAME,
    create_celery_app,
    validate_task_name,
)
from app.workers.outbox_dispatcher import (
    OutboxDispatcher,
    health_payload,
    run_outbox_dispatch_once,
)
from app.workers.outbox_dispatcher import main as outbox_cli_main
from app.workers.tasks import worker_dispatch_outbox, worker_health
from tests.conftest import TEST_JWT_SECRET, make_test_settings


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="development",
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/recontact",
        REDIS_URL="redis://redis:6379/0",
    )


def test_celery_app_is_json_only_and_health_allowlisted() -> None:
    app = create_celery_app(_settings())

    assert app.conf.task_serializer == "json"
    assert app.conf.result_serializer == "json"
    assert app.conf.accept_content == ["json"]
    assert app.conf.task_default_queue == "recontact.queue"
    assert app.conf.task_routes[HEALTH_TASK_NAME]["queue"] == "recontact.queue"
    assert app.conf.task_routes[OUTBOX_DISPATCH_TASK_NAME]["queue"] == "recontact.queue"
    assert app.conf.task_routes[SYNTHETIC_RUN_TASK_NAME]["queue"] == "recontact.queue"
    assert app.conf.task_routes[LOCAL_TASK_NAME]["queue"] == "recontact.queue"
    assert app.conf.task_routes["authorized_config.run"]["queue"] == "recontact.queue"
    assert app.conf.task_routes["authorized_live.run"]["queue"] == "recontact.queue"
    assert app.conf.beat_schedule["dispatch-pending-outbox"]["task"] == OUTBOX_DISPATCH_TASK_NAME
    assert ALLOWED_TASK_NAMES == frozenset(
        {
            "worker.health",
            "worker.dispatch_outbox",
            "synthetic.run",
            "controlled_local.run",
            "authorized_config.run",
            "authorized_live.run",
        }
    )
    assert validate_task_name(HEALTH_TASK_NAME) == "worker.health"
    assert validate_task_name(OUTBOX_DISPATCH_TASK_NAME) == "worker.dispatch_outbox"
    assert validate_task_name(SYNTHETIC_RUN_TASK_NAME) == "synthetic.run"
    assert validate_task_name(LOCAL_TASK_NAME) == "controlled_local.run"
    assert authorized_config_run.name == "authorized_config.run"


def test_unknown_celery_task_is_rejected() -> None:
    try:
        validate_task_name("synthetic.shell")
    except ValueError:
        return
    raise AssertionError("An unknown task name was accepted.")


def test_health_task_is_bounded_and_performs_no_execution_payload() -> None:
    result = worker_health.run(
        correlation_id="queue-correlation-001",
        kind="queue_health",
        task_name="worker.health",
        queue_name="recontact.queue",
    )

    assert result["status"] == "ok"
    assert result["task"] == "worker.health"
    assert result["correlation_id"] == "queue-correlation-001"
    assert "timestamp" in result

    payload = health_payload("queue-correlation-001")
    assert set(payload) == {"kind", "correlation_id", "task_name", "queue_name"}
    assert "base_url" not in payload
    assert "run_id" not in payload
    assert "plan_hash" not in payload


def test_synthetic_profile_payload_is_exact_and_bounded() -> None:
    from uuid import UUID

    run_id = UUID("5d8a56a8-6fe5-4db4-b06c-4c0aa2414a08")
    payload = synthetic_run_payload(
        run_id=run_id,
        workspace_id=UUID("5d8a56a8-6fe5-4db4-b06c-4c0aa2414a09"),
        plan_hash="a" * 64,
        profile_id=SYNTHETIC_PROFILE_ID,
        profile_version=SYNTHETIC_PROFILE_VERSION,
        correlation_id="synthetic-run-001",
        attempt_number=1,
    )
    assert set(payload) == {
        "run_id",
        "workspace_id",
        "plan_hash",
        "profile_id",
        "profile_version",
        "correlation_id",
        "attempt_number",
    }
    assert validate_synthetic_run_payload(payload) == payload

    unsupported_profile = {**payload, "profile_id": "synthetic_api"}
    try:
        validate_synthetic_run_payload(unsupported_profile)
    except ValueError:
        pass
    else:
        raise AssertionError("A second synthetic task profile was accepted.")

    payload["base_url"] = "http://example.test"
    try:
        validate_synthetic_run_payload(payload)
    except ValueError:
        return
    raise AssertionError("An unbounded synthetic task field was accepted.")


class _FakeScalars:
    def __init__(self, rows: list) -> None:
        self._rows = rows

    def all(self) -> list:
        return list(self._rows)


class _FakeOutboxDB:
    def __init__(self, rows: list, runs: dict | None = None) -> None:
        self.rows = rows
        self.runs = runs or {}
        self.committed = 0
        self.rolled_back = 0
        self.closed = False

    def scalars(self, _stmt) -> _FakeScalars:
        pending = [row for row in self.rows if row.status == RunDispatchStatus.PENDING]
        return _FakeScalars(pending)

    def get(self, _model, key):
        return self.runs.get(key)

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        self.rolled_back += 1

    def close(self) -> None:
        self.closed = True


class _FakeCeleryPublisher:
    def __init__(self, *, fail_with: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self.fail_with = fail_with

    def send_task(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail_with is not None:
            raise self.fail_with
        return SimpleNamespace(id=kwargs["task_id"])


def test_outbox_dispatcher_processes_pending_rows_once_without_duplicates(monkeypatch) -> None:
    workspace_id = uuid4()
    run_id = uuid4()
    outbox_id = uuid4()
    row = SimpleNamespace(
        id=outbox_id,
        workspace_id=workspace_id,
        run_id=run_id,
        task_name=HEALTH_TASK_NAME,
        plan_hash="a" * 64,
        payload={},
        status=RunDispatchStatus.PENDING,
        attempt_count=1,
        available_at=datetime.now(UTC) - timedelta(seconds=1),
        correlation_id="queue-corr-001",
    )
    run = SimpleNamespace(id=run_id, workspace_id=workspace_id)
    db = _FakeOutboxDB(rows=[row], runs={run_id: run})
    publisher = _FakeCeleryPublisher()

    success_calls: list = []

    class _StubGovernance:
        def __init__(self, _db, workspace_id=None) -> None:
            self.workspace_id = workspace_id

        def record_delivery_success(self, target_outbox_id) -> None:
            success_calls.append(target_outbox_id)
            row.status = RunDispatchStatus.DELIVERED

    monkeypatch.setattr("app.workers.outbox_dispatcher.RunDispatchService", _StubGovernance)

    first = OutboxDispatcher(db, app=publisher).dispatch_pending()
    second = OutboxDispatcher(db, app=publisher).dispatch_pending()

    assert (first.dispatched, first.failed, first.retried) == (1, 0, 0)
    assert (second.dispatched, second.failed, second.retried) == (0, 0, 0)
    assert len(publisher.calls) == 1
    assert publisher.calls[0]["task_id"] == str(outbox_id)
    assert success_calls == [outbox_id]
    assert db.committed == 2


def test_outbox_dispatcher_respects_retryable_max_attempts_and_non_retryable_failures(
    monkeypatch,
) -> None:
    workspace_id = uuid4()
    run_id = uuid4()
    run = SimpleNamespace(
        id=run_id,
        workspace_id=workspace_id,
        status=AssessmentRunStatus.QUEUED,
        revision=1,
        updated_at=datetime.now(UTC),
    )

    def _build_service(outbox_row, attempt_row):
        dispatches = SimpleNamespace(
            get_outbox_by_id=lambda oid: outbox_row if oid == outbox_row.id else None,
            get_outbox_by_id_for_update=lambda oid: outbox_row if oid == outbox_row.id else None,
            get_latest_attempt=lambda oid, for_update=False: attempt_row,
            save_attempt=lambda _a: None,
            save_outbox=lambda _o: None,
            list_attempts=lambda _oid: [attempt_row],
        )
        svc = object.__new__(RunDispatchService)
        svc.workspace_id = workspace_id
        svc.dispatches = dispatches
        svc.runs = SimpleNamespace(save=lambda _r: None)
        svc._get_run_for_update = lambda _rid: run
        svc._record_run_event = lambda **_kwargs: None
        svc._audit = lambda **_kwargs: None
        return svc

    # 1. Retryable broker failure below MAX_DISPATCH_ATTEMPTS schedules retry_wait.
    retry_outbox = SimpleNamespace(
        id=uuid4(),
        workspace_id=workspace_id,
        run_id=run_id,
        task_name=HEALTH_TASK_NAME,
        plan_hash="b" * 64,
        payload={},
        status=RunDispatchStatus.PENDING,
        attempt_count=1,
        available_at=datetime.now(UTC),
        correlation_id="queue-corr-retry-1",
        request_correlation_id="req-corr-retry-1",
        requested_by=uuid4(),
        last_error_code=None,
        delivered_at=None,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    retry_attempt = SimpleNamespace(
        id=uuid4(),
        outbox_id=retry_outbox.id,
        attempt_number=1,
        request_type="initial",
        idempotency_key="idem-key-retry-1",
        status=RunDispatchAttemptStatus.PENDING,
        requested_by=retry_outbox.requested_by,
        correlation_id=retry_outbox.correlation_id,
        request_correlation_id=retry_outbox.request_correlation_id,
        failure_code=None,
        reason=None,
        retry_of_attempt_id=None,
        created_at=datetime.now(UTC),
        completed_at=None,
    )
    svc_retry = _build_service(retry_outbox, retry_attempt)
    monkeypatch.setattr(
        "app.workers.outbox_dispatcher.RunDispatchService",
        lambda _db, workspace_id=None: svc_retry,
    )
    db_retry = _FakeOutboxDB(rows=[retry_outbox], runs={run_id: run})
    res_retry = OutboxDispatcher(
        db_retry, app=_FakeCeleryPublisher(fail_with=RuntimeError("broker down"))
    ).dispatch_pending()
    assert (res_retry.dispatched, res_retry.failed, res_retry.retried) == (0, 0, 1)
    assert retry_outbox.status == RunDispatchStatus.RETRY_WAIT
    assert retry_attempt.status == RunDispatchAttemptStatus.RETRY_SCHEDULED

    # 2. Retryable broker failure at MAX_DISPATCH_ATTEMPTS transitions to terminal FAILED.
    exhausted_outbox = SimpleNamespace(
        **{
            **retry_outbox.__dict__,
            "id": uuid4(),
            "status": RunDispatchStatus.PENDING,
            "attempt_count": MAX_DISPATCH_ATTEMPTS,
        }
    )
    exhausted_attempt = SimpleNamespace(
        **{
            **retry_attempt.__dict__,
            "id": uuid4(),
            "outbox_id": exhausted_outbox.id,
            "attempt_number": MAX_DISPATCH_ATTEMPTS,
            "status": RunDispatchAttemptStatus.PENDING,
        }
    )
    svc_exhausted = _build_service(exhausted_outbox, exhausted_attempt)
    monkeypatch.setattr(
        "app.workers.outbox_dispatcher.RunDispatchService",
        lambda _db, workspace_id=None: svc_exhausted,
    )
    db_exhausted = _FakeOutboxDB(rows=[exhausted_outbox], runs={run_id: run})
    res_exhausted = OutboxDispatcher(
        db_exhausted, app=_FakeCeleryPublisher(fail_with=RuntimeError("broker down"))
    ).dispatch_pending()
    assert (res_exhausted.dispatched, res_exhausted.failed, res_exhausted.retried) == (0, 1, 0)
    assert exhausted_outbox.status == RunDispatchStatus.FAILED
    assert exhausted_attempt.status == RunDispatchAttemptStatus.FAILED

    # 3. Non-retryable failure (invalid payload) fails immediately even on attempt 1.
    bad_outbox = SimpleNamespace(
        **{
            **retry_outbox.__dict__,
            "id": uuid4(),
            "task_name": SYNTHETIC_RUN_TASK_NAME,
            "payload": {"invalid": True},
            "status": RunDispatchStatus.PENDING,
            "attempt_count": 1,
        }
    )
    bad_attempt = SimpleNamespace(
        **{
            **retry_attempt.__dict__,
            "id": uuid4(),
            "outbox_id": bad_outbox.id,
            "attempt_number": 1,
            "status": RunDispatchAttemptStatus.PENDING,
        }
    )
    svc_bad = _build_service(bad_outbox, bad_attempt)
    monkeypatch.setattr(
        "app.workers.outbox_dispatcher.RunDispatchService",
        lambda _db, workspace_id=None: svc_bad,
    )
    db_bad = _FakeOutboxDB(rows=[bad_outbox], runs={run_id: run})
    res_bad = OutboxDispatcher(db_bad, app=_FakeCeleryPublisher()).dispatch_pending()
    assert (res_bad.dispatched, res_bad.failed, res_bad.retried) == (0, 1, 0)
    assert bad_outbox.status == RunDispatchStatus.FAILED
    assert bad_attempt.status == RunDispatchAttemptStatus.FAILED


def test_outbox_task_and_runner_are_safe_when_worker_disabled_or_empty(monkeypatch) -> None:
    # 1. WORKER_ENABLED=False via Celery task (conftest sets WORKER_ENABLED=false)
    task_result = worker_dispatch_outbox.run()
    assert task_result == {
        "status": "skipped",
        "reason": "worker_disabled",
        "dispatched": 0,
        "failed": 0,
        "retried": 0,
    }

    # 2. WORKER_ENABLED=False via CLI entrypoint
    assert outbox_cli_main(["--limit", "10"]) == 0

    # 3. WORKER_ENABLED=True with empty outbox
    empty_db = _FakeOutboxDB(rows=[])
    monkeypatch.setattr(
        "app.workers.outbox_dispatcher.get_session_factory",
        lambda: lambda: empty_db,
    )
    runner_result = run_outbox_dispatch_once(
        settings_override=make_test_settings(WORKER_ENABLED=True),
        app=_FakeCeleryPublisher(),
    )
    assert runner_result == {
        "status": "ok",
        "dispatched": 0,
        "failed": 0,
        "retried": 0,
    }
    assert empty_db.committed == 1
    assert empty_db.closed is True
