"""Milestone B2 queue infrastructure safety tests."""

from app.core.config import Settings
from app.services.assessment_adapters import LOCAL_TASK_NAME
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
    create_celery_app,
    validate_task_name,
)
from app.workers.outbox_dispatcher import health_payload
from app.workers.tasks import worker_health
from tests.conftest import TEST_JWT_SECRET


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
    assert app.conf.task_routes[SYNTHETIC_RUN_TASK_NAME]["queue"] == "recontact.queue"
    assert app.conf.task_routes[LOCAL_TASK_NAME]["queue"] == "recontact.queue"
    assert app.conf.task_routes["authorized_config.run"]["queue"] == "recontact.queue"
    assert ALLOWED_TASK_NAMES == frozenset(
        {"worker.health", "synthetic.run", "controlled_local.run", "authorized_config.run"}
    )
    assert validate_task_name(HEALTH_TASK_NAME) == "worker.health"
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
