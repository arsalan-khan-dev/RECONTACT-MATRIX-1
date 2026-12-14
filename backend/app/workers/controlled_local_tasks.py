"""Celery task registration for controlled-local assessment runs only."""

from uuid import UUID

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.assessment_run import AssessmentRun
from app.services.assessment_adapters import (
    LOCAL_TASK_NAME,
    validate_controlled_local_run_payload,
)
from app.services.controlled_local_run_executor import execute_controlled_local_run
from app.workers.celery_app import celery_app, validate_task_name


@celery_app.task(
    name=LOCAL_TASK_NAME,
    bind=False,
    ignore_result=True,
    soft_time_limit=35,
    time_limit=40,
)
def controlled_local_run(
    run_id: str,
    workspace_id: str,
    plan_hash: str,
    fixture_id: str,
    correlation_id: str,
    attempt_number: int,
) -> dict[str, object]:
    """Run only the built-in local fixture through its fixed adapter."""
    if validate_task_name(LOCAL_TASK_NAME) != LOCAL_TASK_NAME:
        raise ValueError("Controlled-local task name is invalid.")
    payload = validate_controlled_local_run_payload(
        {
            "run_id": run_id,
            "workspace_id": workspace_id,
            "plan_hash": plan_hash,
            "fixture_id": fixture_id,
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
            raise ValueError("Controlled-local run workspace does not match the task.")
        return execute_controlled_local_run(db, payload)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
