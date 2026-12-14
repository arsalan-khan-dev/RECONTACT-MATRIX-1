"""Persistence helpers for transactional run dispatch outbox records."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.run_dispatch import (
    RunDispatchAttempt,
    RunDispatchAttemptStatus,
    RunDispatchOutbox,
    RunDispatchRequestType,
    RunDispatchStatus,
)


class RunDispatchRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_outbox_for_run(self, run_id: UUID) -> RunDispatchOutbox | None:
        stmt = select(RunDispatchOutbox).where(RunDispatchOutbox.run_id == run_id)
        return self.db.scalar(stmt)

    def get_outbox_for_run_for_update(self, run_id: UUID) -> RunDispatchOutbox | None:
        stmt = (
            select(RunDispatchOutbox)
            .where(RunDispatchOutbox.run_id == run_id)
            .with_for_update()
        )
        return self.db.scalar(stmt)

    def get_outbox_by_id(self, outbox_id: UUID) -> RunDispatchOutbox | None:
        return self.db.get(RunDispatchOutbox, outbox_id)

    def get_outbox_by_id_for_update(self, outbox_id: UUID) -> RunDispatchOutbox | None:
        stmt = (
            select(RunDispatchOutbox)
            .where(RunDispatchOutbox.id == outbox_id)
            .with_for_update()
        )
        return self.db.scalar(stmt)

    def get_attempt_by_idempotency_key(
        self,
        idempotency_key: str,
        workspace_id: UUID | None = None,
    ) -> RunDispatchAttempt | None:
        if workspace_id is None:
            return None
        stmt = select(RunDispatchAttempt).where(
            RunDispatchAttempt.idempotency_key == idempotency_key,
            RunDispatchAttempt.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_latest_attempt(
        self,
        outbox_id: UUID,
        *,
        for_update: bool = False,
    ) -> RunDispatchAttempt | None:
        stmt = (
            select(RunDispatchAttempt)
            .where(RunDispatchAttempt.outbox_id == outbox_id)
            .order_by(RunDispatchAttempt.attempt_number.desc())
            .limit(1)
        )
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def list_attempts(self, outbox_id: UUID) -> list[RunDispatchAttempt]:
        stmt = (
            select(RunDispatchAttempt)
            .where(RunDispatchAttempt.outbox_id == outbox_id)
            .order_by(RunDispatchAttempt.attempt_number.asc())
        )
        return list(self.db.scalars(stmt).all())

    def create_outbox(
        self,
        *,
        workspace_id: UUID | None = None,
        run_id: UUID,
        plan_hash: str,
        payload: dict,
        status: RunDispatchStatus,
        attempt_count: int,
        available_at: datetime,
        correlation_id: str,
        request_correlation_id: str,
        requested_by: UUID,
        task_name: str = "worker.health",
    ) -> RunDispatchOutbox:
        outbox = RunDispatchOutbox(
            workspace_id=workspace_id,
            run_id=run_id,
            task_name=task_name,
            plan_hash=plan_hash,
            payload=payload,
            status=status,
            attempt_count=attempt_count,
            available_at=available_at,
            correlation_id=correlation_id,
            request_correlation_id=request_correlation_id,
            requested_by=requested_by,
        )
        self.db.add(outbox)
        self.db.flush()
        return outbox

    def create_attempt(
        self,
        *,
        workspace_id: UUID | None = None,
        outbox_id: UUID,
        attempt_number: int,
        request_type: RunDispatchRequestType,
        idempotency_key: str,
        status: RunDispatchAttemptStatus,
        requested_by: UUID,
        correlation_id: str,
        request_correlation_id: str,
        reason: str | None = None,
        retry_of_attempt_id: UUID | None = None,
        created_at: datetime,
    ) -> RunDispatchAttempt:
        attempt = RunDispatchAttempt(
            workspace_id=workspace_id,
            outbox_id=outbox_id,
            attempt_number=attempt_number,
            request_type=request_type,
            idempotency_key=idempotency_key,
            status=status,
            requested_by=requested_by,
            correlation_id=correlation_id,
            request_correlation_id=request_correlation_id,
            reason=reason,
            retry_of_attempt_id=retry_of_attempt_id,
            created_at=created_at,
        )
        self.db.add(attempt)
        self.db.flush()
        return attempt

    def save_outbox(self, outbox: RunDispatchOutbox) -> RunDispatchOutbox:
        self.db.add(outbox)
        self.db.flush()
        return outbox

    def save_attempt(self, attempt: RunDispatchAttempt) -> RunDispatchAttempt:
        self.db.add(attempt)
        self.db.flush()
        return attempt
