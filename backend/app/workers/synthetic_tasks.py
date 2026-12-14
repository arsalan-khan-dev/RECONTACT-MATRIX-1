"""Bounded synthetic assessment execution; this module has no target-interaction APIs."""

import time
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.session import get_session_factory
from app.models.assessment_run import (
    AssessmentRun,
    AssessmentRunStatus,
    RunApprovalDecision,
    RunEvent,
)
from app.repositories.assessment_run_repository import AssessmentRunRepository
from app.services.assessment_run_service import AssessmentRunService
from app.services.synthetic_worker_profiles import (
    SYNTHETIC_RUN_TASK_NAME,
    resolve_synthetic_profile,
    validate_synthetic_run_payload,
)
from app.workers.celery_app import celery_app, validate_task_name


def _append_event(
    db: Session,
    *,
    run: AssessmentRun,
    event_type: str,
    previous_status: AssessmentRunStatus,
    payload: dict,
    created_at: datetime,
) -> None:
    sequence = int(
        db.scalar(
            select(func.coalesce(func.max(RunEvent.sequence_no), 0)).where(
                RunEvent.run_id == run.id
            )
        )
        or 0
    ) + 1
    db.add(
        RunEvent(
            workspace_id=run.workspace_id,
            run_id=run.id,
            sequence_no=sequence,
            event_type=event_type,
            previous_status=previous_status,
            new_status=run.status,
            actor_id=None,
            correlation_id=run.correlation_id,
            payload=payload,
            created_at=created_at,
        )
    )
    db.flush()


def _result_summary(*, profile_id: str, profile_version: str, completed_at: datetime) -> dict:
    return {
        "status": "completed",
        "profile_id": profile_id,
        "profile_version": profile_version,
        "checks_completed": 3,
        "checks_passed": 3,
        "findings_created": 0,
        "target_interaction": False,
        "completed_at": completed_at.isoformat(),
    }


def _approval_is_current(run: AssessmentRun, db: Session, now: datetime) -> bool:
    approval = AssessmentRunRepository(db).get_latest_approval(run.id)
    return bool(
        approval is not None
        and approval.decision == RunApprovalDecision.APPROVED
        and approval.reviewer_id is not None
        and approval.reviewer_id not in (run.created_by, run.submitted_by)
        and approval.plan_hash == run.plan_hash
        and approval.scope_policy_id == run.scope_policy_id
        and approval.scope_policy_version == run.scope_policy_version
        and approval.authorization_id == run.authorization_id
        and approval.execution_mode == run.execution_mode
        and approval.adapter_id == run.adapter_id
        and approval.profile_id == run.profile_id
        and approval.profile_version == run.profile_version
        and run.approved_by == approval.reviewer_id
        and approval.valid_until.astimezone(UTC) > now
    )


def _fail_run(
    db: Session,
    *,
    run: AssessmentRun,
    failure_code: str,
    now: datetime,
    attempt_number: int,
) -> dict:
    previous = run.status
    run.status = AssessmentRunStatus.FAILED
    run.failure_code = failure_code[:64]
    run.completed_at = now
    run.current_attempt = attempt_number
    run.result_summary = {
        "status": "failed",
        "profile_id": run.profile_id,
        "profile_version": run.profile_version,
        "failure_code": run.failure_code,
        "target_interaction": False,
        "completed_at": now.isoformat(),
    }
    run.revision += 1
    run.updated_at = now
    _append_event(
        db,
        run=run,
        event_type="run.failed",
        previous_status=previous,
        payload={
            "attempt_number": attempt_number,
            "failure_code": run.failure_code,
            "result_summary": run.result_summary,
        },
        created_at=now,
    )
    db.flush()
    return run.result_summary


@celery_app.task(
    name=SYNTHETIC_RUN_TASK_NAME,
    bind=False,
    ignore_result=True,
    soft_time_limit=10,
    time_limit=15,
)
def synthetic_run(
    run_id: str,
    workspace_id: str,
    plan_hash: str,
    profile_id: str,
    profile_version: str,
    correlation_id: str,
    attempt_number: int,
) -> dict:
    """Execute only the local synthetic fixture contract and persist its result."""
    task_name = validate_task_name(SYNTHETIC_RUN_TASK_NAME)
    if task_name != SYNTHETIC_RUN_TASK_NAME:
        raise ValueError("Synthetic task name is invalid.")
    payload = validate_synthetic_run_payload(
        {
            "run_id": run_id,
            "workspace_id": workspace_id,
            "plan_hash": plan_hash,
            "profile_id": profile_id,
            "profile_version": profile_version,
            "correlation_id": correlation_id,
            "attempt_number": attempt_number,
        }
    )
    resolve_synthetic_profile(profile_id, profile_version)

    db = get_session_factory()()
    try:
        run = db.scalar(
            select(AssessmentRun)
            .where(AssessmentRun.id == UUID(payload["run_id"]))
        )
        if run is None:
            raise ValueError("Synthetic run was not found.")
        if str(run.workspace_id) != workspace_id:
            raise ValueError("Synthetic run workspace does not match the task.")
        if (
            run.plan_hash != payload["plan_hash"]
            or run.profile_id != profile_id
            or run.profile_version != profile_version
            or run.correlation_id != correlation_id
        ):
            raise ValueError("Synthetic run payload does not match the stored plan.")

        if run.status in (
            AssessmentRunStatus.COMPLETED,
            AssessmentRunStatus.FAILED,
            AssessmentRunStatus.CANCELLED,
        ):
            if run.result_summary is None:
                raise ValueError("Terminal synthetic run has no persisted result summary.")
            return run.result_summary
        if run.status not in (
            AssessmentRunStatus.QUEUED,
            AssessmentRunStatus.PAUSED,
            AssessmentRunStatus.RUNNING,
            AssessmentRunStatus.CANCELLING,
            AssessmentRunStatus.CANCELLED,
        ):
            raise ValueError("Synthetic run is not queued.")

        if run.status in (
            AssessmentRunStatus.CANCELLING,
            AssessmentRunStatus.CANCELLED,
        ):
            now = datetime.now(UTC)
            previous = run.status
            run.status = AssessmentRunStatus.CANCELLED
            run.cancelled_at = now
            run.completed_at = now
            run.result_summary = {
                "status": "cancelled",
                "profile_id": profile_id,
                "profile_version": profile_version,
                "target_interaction": False,
                "completed_at": now.isoformat(),
            }
            run.revision += 1
            run.updated_at = now
            _append_event(
                db,
                run=run,
                event_type="run.cancelled",
                previous_status=previous,
                payload={"execution_mode": "synthetic"},
                created_at=now,
            )
            db.commit()
            return run.result_summary

        deadline = datetime.now(UTC).timestamp() + 10
        while run.status == AssessmentRunStatus.PAUSED:
            db.commit()
            if datetime.now(UTC).timestamp() >= deadline:
                now = datetime.now(UTC)
                previous = run.status
                run.status = AssessmentRunStatus.FAILED
                run.failure_code = "pause_timeout"
                run.completed_at = now
                run.result_summary = {
                    "status": "failed",
                    "profile_id": profile_id,
                    "profile_version": profile_version,
                    "failure_code": "pause_timeout",
                    "target_interaction": False,
                    "completed_at": now.isoformat(),
                }
                run.revision += 1
                run.updated_at = now
                _append_event(
                    db,
                    run=run,
                    event_type="run.failed",
                    previous_status=previous,
                    payload={"failure_code": "pause_timeout"},
                    created_at=now,
                )
                db.commit()
                return run.result_summary
            time.sleep(0.1)
            db.expire_all()
            run = db.scalar(
                select(AssessmentRun)
                .where(AssessmentRun.id == UUID(payload["run_id"]))
            )
            if run is None:
                raise ValueError("Synthetic run disappeared while paused.")
        if run.status in (
            AssessmentRunStatus.CANCELLING,
            AssessmentRunStatus.CANCELLED,
        ):
            now = datetime.now(UTC)
            previous = run.status
            run.status = AssessmentRunStatus.CANCELLED
            run.cancelled_at = now
            run.completed_at = now
            run.result_summary = {
                "status": "cancelled",
                "profile_id": profile_id,
                "profile_version": profile_version,
                "target_interaction": False,
                "completed_at": now.isoformat(),
            }
            run.revision += 1
            run.updated_at = now
            _append_event(
                db,
                run=run,
                event_type="run.cancelled",
                previous_status=previous,
                payload={"execution_mode": "synthetic"},
                created_at=now,
            )
            db.commit()
            return run.result_summary

        now = datetime.now(UTC)
        if not _approval_is_current(run, db, now):
            summary = _fail_run(
                db,
                run=run,
                failure_code="scope_authorization_denied",
                now=now,
                attempt_number=attempt_number,
            )
            db.commit()
            return summary
        try:
            AssessmentRunService(db, workspace_id=run.workspace_id).revalidate_run(run)
        except AppError as exc:
            summary = _fail_run(
                db,
                run=run,
                failure_code=exc.code,
                now=now,
                attempt_number=attempt_number,
            )
            db.commit()
            return summary

        previous = run.status
        locked_run = db.scalar(
            select(AssessmentRun)
            .where(AssessmentRun.id == run.id)
            .with_for_update()
        )
        if locked_run is None:
            raise ValueError("Synthetic run disappeared before execution.")
        if locked_run.status in (
            AssessmentRunStatus.CANCELLING,
            AssessmentRunStatus.CANCELLED,
        ):
            now = datetime.now(UTC)
            cancel_previous = locked_run.status
            locked_run.status = AssessmentRunStatus.CANCELLED
            locked_run.cancelled_at = now
            locked_run.completed_at = now
            locked_run.result_summary = {
                "status": "cancelled",
                "profile_id": profile_id,
                "profile_version": profile_version,
                "target_interaction": False,
                "completed_at": now.isoformat(),
            }
            locked_run.revision += 1
            locked_run.updated_at = now
            _append_event(
                db,
                run=locked_run,
                event_type="run.cancelled",
                previous_status=cancel_previous,
                payload={"execution_mode": "synthetic"},
                created_at=now,
            )
            db.commit()
            return locked_run.result_summary
        run = locked_run
        previous = run.status
        run.status = AssessmentRunStatus.RUNNING
        run.started_at = run.started_at or now
        run.current_attempt = attempt_number
        _append_event(
            db,
            run=run,
            event_type="run.started",
            previous_status=previous,
            payload={
                "attempt_number": attempt_number,
                "profile_id": profile_id,
                "profile_version": profile_version,
            },
            created_at=now,
        )
        _append_event(
            db,
            run=run,
            event_type="run.progress",
            previous_status=AssessmentRunStatus.RUNNING,
            payload={
                "stage": "synthetic_validation",
                "completed_steps": 1,
                "total_steps": 1,
            },
            created_at=now,
        )

        completed_at = datetime.now(UTC)
        summary = _result_summary(
            profile_id=profile_id,
            profile_version=profile_version,
            completed_at=completed_at,
        )
        previous = run.status
        locked_run = db.scalar(
            select(AssessmentRun)
            .where(AssessmentRun.id == run.id)
            .with_for_update()
        )
        if locked_run is None:
            raise ValueError("Synthetic run disappeared before completion.")
        if locked_run.status in (
            AssessmentRunStatus.PAUSE_REQUESTED,
            AssessmentRunStatus.PAUSED,
            AssessmentRunStatus.CANCELLING,
            AssessmentRunStatus.CANCELLED,
        ):
            if locked_run.status in (
                AssessmentRunStatus.CANCELLING,
                AssessmentRunStatus.CANCELLED,
            ):
                now = datetime.now(UTC)
                cancel_previous = locked_run.status
                locked_run.status = AssessmentRunStatus.CANCELLED
                locked_run.cancelled_at = now
                locked_run.completed_at = now
                locked_run.result_summary = {
                    "status": "cancelled",
                    "profile_id": profile_id,
                    "profile_version": profile_version,
                    "target_interaction": False,
                    "completed_at": now.isoformat(),
                }
                locked_run.revision += 1
                locked_run.updated_at = now
                _append_event(
                    db,
                    run=locked_run,
                    event_type="run.cancelled",
                    previous_status=cancel_previous,
                    payload={"execution_mode": "synthetic"},
                    created_at=now,
                )
                db.commit()
                return locked_run.result_summary
            db.rollback()
            return {
                "status": "paused",
                "profile_id": profile_id,
                "profile_version": profile_version,
                "target_interaction": False,
                "completed_at": datetime.now(UTC).isoformat(),
            }
        run = locked_run
        previous = run.status
        run.status = AssessmentRunStatus.COMPLETED
        run.completed_at = completed_at
        run.failure_code = None
        run.result_summary = summary
        run.revision += 1
        run.updated_at = completed_at
        _append_event(
            db,
            run=run,
            event_type="run.completed",
            previous_status=previous,
            payload={
                "attempt_number": attempt_number,
                "result_summary": summary,
            },
            created_at=completed_at,
        )
        db.commit()
        return summary
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
