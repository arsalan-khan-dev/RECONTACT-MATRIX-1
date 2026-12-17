"""Bounded PostgreSQL outbox publisher for allowlisted worker tasks."""

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime

from celery import Celery
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.models.assessment_run import AssessmentRun, AssessmentRunStatus
from app.models.run_dispatch import RunDispatchOutbox, RunDispatchStatus
from app.services.assessment_adapters import (
    LOCAL_TASK_NAME,
    validate_controlled_local_run_payload,
)
from app.services.authorized_config_contract import (
    AUTHORIZED_CONFIG_TASK_NAME,
    validate_authorized_config_run_payload,
)
from app.services.authorized_live_contract import (
    AUTHORIZED_LIVE_ADAPTER_ID,
    AUTHORIZED_LIVE_MODE,
    AUTHORIZED_LIVE_TASK_NAME,
    validate_authorized_live_run_payload,
)
from app.services.run_dispatch_service import RunDispatchService
from app.services.synthetic_worker_profiles import validate_synthetic_run_payload
from app.workers.celery_app import (
    HEALTH_TASK_NAME,
    SYNTHETIC_RUN_TASK_NAME,
    celery_app,
    validate_task_name,
)

MAX_PAYLOAD_FIELDS = 8
MAX_PAYLOAD_BYTES = 4096
logger = get_logger(__name__)


@dataclass(frozen=True)
class DispatchResult:
    dispatched: int
    failed: int
    retried: int


def health_payload(correlation_id: str) -> dict[str, str]:
    """Build the only payload a B2 infrastructure task is allowed to receive."""
    payload = {
        "kind": "queue_health",
        "correlation_id": correlation_id,
        "task_name": HEALTH_TASK_NAME,
        "queue_name": "recontact.queue",
    }
    if len(payload) > MAX_PAYLOAD_FIELDS:
        raise ValueError("Outbox payload field count exceeds the bound.")
    if sum(len(str(key)) + len(str(value)) for key, value in payload.items()) > MAX_PAYLOAD_BYTES:
        raise ValueError("Outbox payload exceeds the byte bound.")
    return payload


class OutboxDispatcher:
    """Publish pending run dispatch rows without changing run execution state."""

    def __init__(
        self,
        db: Session,
        app: Celery | None = None,
        *,
        batch_size: int = 50,
    ) -> None:
        self.db = db
        self.app = app or celery_app
        self.batch_size = max(1, min(batch_size, 500))

    def dispatch_pending(self, limit: int | None = None) -> DispatchResult:
        now = datetime.now(UTC)
        batch_limit = min(limit or self.batch_size, self.batch_size)
        stmt = (
            select(RunDispatchOutbox)
            .where(
                RunDispatchOutbox.status.in_([RunDispatchStatus.PENDING]),
                RunDispatchOutbox.available_at <= now,
            )
            .order_by(RunDispatchOutbox.created_at.asc())
            .limit(batch_limit)
            .with_for_update(skip_locked=True)
        )
        rows = list(self.db.scalars(stmt).all())
        dispatched = 0
        failed = 0
        retried = 0
        for row in rows:
            run = self.db.get(AssessmentRun, row.run_id)
            if row.task_name != HEALTH_TASK_NAME and (
                run is None or run.status != AssessmentRunStatus.QUEUED
            ):
                row.status = RunDispatchStatus.BLOCKED
                row.last_error_code = "run_not_queued"
                row.updated_at = now
                failed += 1
                continue

            governance = RunDispatchService(
                self.db,
                workspace_id=row.workspace_id,
            )
            try:
                task_name = validate_task_name(row.task_name)
            except ValueError:
                governance.record_delivery_failure(
                    row.id,
                    failure_code="task_name_not_allowlisted",
                    retryable=False,
                )
                failed += 1
                continue

            try:
                if row.workspace_id is not None:
                    run = self.db.get(AssessmentRun, row.run_id)
                    if run is None or run.workspace_id != row.workspace_id:
                        raise ValueError("Dispatch outbox workspace does not match its run.")
                if task_name == HEALTH_TASK_NAME:
                    payload = health_payload(row.correlation_id)
                elif task_name == SYNTHETIC_RUN_TASK_NAME:
                    payload = validate_synthetic_run_payload(row.payload)
                    run = self.db.get(AssessmentRun, row.run_id)
                    if (
                        run is None
                        or payload["run_id"] != str(run.id)
                        or payload["plan_hash"] != row.plan_hash
                        or payload["plan_hash"] != run.plan_hash
                        or payload["profile_id"] != run.profile_id
                        or payload["profile_version"] != run.profile_version
                        or payload["correlation_id"] != row.correlation_id
                        or payload["correlation_id"] != run.correlation_id
                        or payload["attempt_number"] != row.attempt_count
                        or payload["workspace_id"] != str(run.workspace_id)
                    ):
                        raise ValueError("Synthetic dispatch payload does not match its run.")
                elif task_name == LOCAL_TASK_NAME:
                    payload = validate_controlled_local_run_payload(row.payload)
                    run = self.db.get(AssessmentRun, row.run_id)
                    if (
                        run is None
                        or run.execution_mode != "controlled_local"
                        or run.adapter_id != "controlled-local.metadata.v1"
                        or run.local_fixture_id != payload["fixture_id"]
                        or payload["run_id"] != str(run.id)
                        or payload["plan_hash"] != row.plan_hash
                        or payload["plan_hash"] != run.plan_hash
                        or payload["correlation_id"] != row.correlation_id
                        or payload["correlation_id"] != run.correlation_id
                        or payload["attempt_number"] != row.attempt_count
                        or payload["workspace_id"] != str(run.workspace_id)
                    ):
                        raise ValueError(
                            "Controlled-local dispatch payload does not match its run."
                        )
                elif task_name == AUTHORIZED_CONFIG_TASK_NAME:
                    payload = validate_authorized_config_run_payload(row.payload)
                    run = self.db.get(AssessmentRun, row.run_id)
                    if (
                        run is None
                        or run.execution_mode != "authorized_config"
                        or payload["run_id"] != str(run.id)
                        or payload["plan_hash"] != row.plan_hash
                        or payload["plan_hash"] != run.plan_hash
                        or payload["hostname"] != run.target_hostname
                        or payload["correlation_id"] != row.correlation_id
                        or payload["correlation_id"] != run.correlation_id
                        or payload["attempt_number"] != row.attempt_count
                        or payload["workspace_id"] != str(run.workspace_id)
                    ):
                        raise ValueError(
                            "Authorized configuration dispatch payload does not match its run."
                        )
                elif task_name == AUTHORIZED_LIVE_TASK_NAME:
                    payload = validate_authorized_live_run_payload(row.payload)
                    run = self.db.get(AssessmentRun, row.run_id)
                    if (
                        run is None
                        or run.execution_mode != AUTHORIZED_LIVE_MODE
                        or run.adapter_id != AUTHORIZED_LIVE_ADAPTER_ID
                        or payload["run_id"] != str(run.id)
                        or payload["plan_hash"] != row.plan_hash
                        or payload["plan_hash"] != run.plan_hash
                        or payload["hostname"] != run.target_hostname
                        or payload["correlation_id"] != row.correlation_id
                        or payload["correlation_id"] != run.correlation_id
                        or payload["attempt_number"] != row.attempt_count
                        or payload["workspace_id"] != str(run.workspace_id)
                    ):
                        raise ValueError(
                            "Authorized live dispatch payload does not match its run."
                        )
                else:
                    raise ValueError("Task name is not supported.")
            except (TypeError, ValueError):
                governance.record_delivery_failure(
                    row.id,
                    failure_code="invalid_dispatch_payload",
                    retryable=False,
                )
                failed += 1
                continue

            try:
                result = self.app.send_task(
                    name=task_name,
                    kwargs=payload,
                    queue="recontact.queue",
                    task_id=str(row.id),
                    serializer="json",
                    retry=True,
                )
                if not getattr(result, "id", None):
                    raise RuntimeError("Broker did not return a task identifier.")
                governance.record_delivery_success(row.id)
                dispatched += 1
            except Exception:
                code = "broker_publish_failed"
                status = governance.record_delivery_failure(
                    row.id,
                    failure_code=code,
                    retryable=True,
                )
                if status.status.value == "retry_wait":
                    retried += 1
                else:
                    failed += 1

        self.db.commit()
        logger.info(
            "outbox.dispatch.completed",
            dispatched=dispatched,
            failed=failed,
            retried=retried,
            batch_count=len(rows),
        )
        return DispatchResult(
            dispatched=dispatched,
            failed=failed,
            retried=retried,
        )

    def run_once(self, limit: int | None = None) -> DispatchResult:
        return self.dispatch_pending(limit)


def dispatch_pending_outbox(
    db: Session,
    *,
    app: Celery | None = None,
    limit: int | None = None,
) -> DispatchResult:
    return OutboxDispatcher(db=db, app=app).dispatch_pending(limit)


reconcile_pending_outbox = dispatch_pending_outbox


def run_outbox_dispatch_once(
    *,
    limit: int | None = None,
    settings_override: Settings | None = None,
    app: Celery | None = None,
) -> dict[str, int | str]:
    """Run one bounded outbox dispatch pass using a managed database session."""
    settings = settings_override or get_settings()
    if not settings.WORKER_ENABLED:
        logger.info(
            "outbox.dispatch.skipped",
            reason="worker_disabled",
            dispatched=0,
            failed=0,
            retried=0,
        )
        return {
            "status": "skipped",
            "reason": "worker_disabled",
            "dispatched": 0,
            "failed": 0,
            "retried": 0,
        }

    db = get_session_factory()()
    try:
        result = OutboxDispatcher(db=db, app=app or celery_app).dispatch_pending(limit)
        logger.info(
            "outbox.dispatch.runner_completed",
            dispatched=result.dispatched,
            failed=result.failed,
            retried=result.retried,
        )
        return {
            "status": "ok",
            "dispatched": result.dispatched,
            "failed": result.failed,
            "retried": result.retried,
        }
    except Exception:
        db.rollback()
        logger.exception("outbox.dispatch.runner_failed")
        raise
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for dispatching pending outbox rows."""
    parser = argparse.ArgumentParser(
        description="Dispatch pending run_dispatch_outbox rows to Celery."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of pending outbox rows to dispatch in this run.",
    )
    args = parser.parse_args(argv)
    run_outbox_dispatch_once(limit=args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
