"""Celery task registration for fixed authorized HTTPS configuration runs."""

from uuid import UUID

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.assessment_run import AssessmentRun
from app.services.authorized_config_contract import (
    AUTHORIZED_CONFIG_TASK_NAME,
    validate_authorized_config_run_payload,
)
from app.services.authorized_config_run_executor import execute_authorized_config_run
from app.workers.celery_app import celery_app, validate_task_name


@celery_app.task(
    name=AUTHORIZED_CONFIG_TASK_NAME,
    bind=False,
    ignore_result=True,
    soft_time_limit=10,
    time_limit=15,
)
def authorized_config_run(
    run_id: str,
    workspace_id: str,
    plan_hash: str,
    hostname: str,
    correlation_id: str,
    attempt_number: int,
) -> dict[str, object]:
    """Inspect only the pinned hostname's HTTPS homepage after run revalidation."""
    if validate_task_name(AUTHORIZED_CONFIG_TASK_NAME) != AUTHORIZED_CONFIG_TASK_NAME:
        raise ValueError("Authorized configuration task name is invalid.")
    payload = validate_authorized_config_run_payload(
        {
            "run_id": run_id,
            "workspace_id": workspace_id,
            "plan_hash": plan_hash,
            "hostname": hostname,
            "correlation_id": correlation_id,
            "attempt_number": attempt_number,
        }
    )
    db = get_session_factory()()
    try:
        run = db.scalar(
            select(AssessmentRun).where(AssessmentRun.id == UUID(payload["run_id"]))
        )
        if run is None or str(run.workspace_id) != payload["workspace_id"]:
            raise ValueError("Authorized-config run workspace does not match the task.")
        return execute_authorized_config_run(db, payload)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
