"""Repository for assessment run persistence, locking, and ordered history."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.assessment import Assessment
from app.models.assessment_run import (
    AssessmentRun,
    AssessmentRunStatus,
    RunApproval,
    RunEvent,
)


class AssessmentRunRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(
        self,
        run_id: UUID,
        workspace_id: UUID | None = None,
    ) -> AssessmentRun | None:
        if workspace_id is None:
            return None
        stmt = select(AssessmentRun).where(
            AssessmentRun.id == run_id,
            AssessmentRun.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_by_id_for_update(
        self,
        run_id: UUID,
        workspace_id: UUID | None = None,
    ) -> AssessmentRun | None:
        if workspace_id is None:
            return None
        filters = [
            AssessmentRun.id == run_id,
            AssessmentRun.workspace_id == workspace_id,
        ]
        stmt = select(AssessmentRun).where(*filters).with_for_update()
        return self.db.scalar(stmt)

    def get_by_idempotency_key(
        self, idempotency_key: str, workspace_id: UUID | None = None
    ) -> AssessmentRun | None:
        if workspace_id is None:
            return None
        stmt = select(AssessmentRun).where(
            AssessmentRun.idempotency_key == idempotency_key,
            AssessmentRun.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_max_run_number(
        self, assessment_id: UUID, workspace_id: UUID | None = None
    ) -> int:
        if workspace_id is None:
            return 0
        stmt = select(func.coalesce(func.max(AssessmentRun.run_number), 0)).where(
            AssessmentRun.assessment_id == assessment_id,
            AssessmentRun.workspace_id == workspace_id,
        )
        return int(self.db.scalar(stmt) or 0)

    def list_runs(
        self,
        *,
        assessment_id: UUID | None = None,
        target_id: UUID | None = None,
        status: AssessmentRunStatus | None = None,
        workspace_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AssessmentRun], int]:
        if workspace_id is None:
            return [], 0
        filters = []
        filters.append(AssessmentRun.workspace_id == workspace_id)
        if assessment_id is not None:
            filters.append(AssessmentRun.assessment_id == assessment_id)
        if status is not None:
            filters.append(AssessmentRun.status == status)
        if target_id is not None:
            filters.append(Assessment.target_id == target_id)

        base = select(AssessmentRun).join(
            Assessment, AssessmentRun.assessment_id == Assessment.id
        )
        for criterion in filters:
            base = base.where(criterion)

        total_stmt = select(func.count()).select_from(AssessmentRun).join(
            Assessment, AssessmentRun.assessment_id == Assessment.id
        )
        for criterion in filters:
            total_stmt = total_stmt.where(criterion)
        total = int(self.db.scalar(total_stmt) or 0)

        stmt = (
            base.order_by(AssessmentRun.requested_at.desc(), AssessmentRun.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), total

    def create(
        self,
        *,
        workspace_id: UUID,
        assessment_id: UUID,
        run_number: int,
        created_by: UUID,
        submitted_by: UUID,
        scope_policy_id: UUID,
        scope_policy_version: int,
        authorization_id: UUID | None,
        target_hostname: str | None,
        execution_mode: str,
        adapter_id: str,
        local_fixture_id: str | None,
        selected_modules: list[str] | None = None,
        profile_id: str,
        profile_version: str,
        synthetic_fixture_id: str,
        plan_hash: str,
        correlation_id: str,
        idempotency_key: str,
        requested_at,
    ) -> AssessmentRun:
        run = AssessmentRun(
            workspace_id=workspace_id,
            assessment_id=assessment_id,
            run_number=run_number,
            status=AssessmentRunStatus.DRAFT,
            revision=1,
            created_by=created_by,
            submitted_by=submitted_by,
            scope_policy_id=scope_policy_id,
            scope_policy_version=scope_policy_version,
            authorization_id=authorization_id,
            target_hostname=target_hostname,
            execution_mode=execution_mode,
            adapter_id=adapter_id,
            local_fixture_id=local_fixture_id,
            selected_modules=selected_modules,
            profile_id=profile_id,
            profile_version=profile_version,
            synthetic_fixture_id=synthetic_fixture_id,
            plan_hash=plan_hash,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
            current_attempt=0,
            requested_at=requested_at,
        )
        self.db.add(run)
        self.db.flush()
        return run

    def save(self, run: AssessmentRun) -> AssessmentRun:
        self.db.add(run)
        self.db.flush()
        return run

    def add_event(
        self,
        *,
        run: AssessmentRun,
        sequence_no: int,
        event_type: str,
        previous_status: AssessmentRunStatus | None,
        new_status: AssessmentRunStatus,
        actor_id: UUID | None,
        correlation_id: str,
        payload: dict,
        created_at,
    ) -> RunEvent:
        event = RunEvent(
            workspace_id=run.workspace_id,
            run_id=run.id,
            sequence_no=sequence_no,
            event_type=event_type,
            previous_status=previous_status,
            new_status=new_status,
            actor_id=actor_id,
            correlation_id=correlation_id,
            payload=payload,
            created_at=created_at,
        )
        self.db.add(event)
        self.db.flush()
        return event

    def list_events(
        self, run_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> tuple[list[RunEvent], int]:
        total = int(
            self.db.scalar(
                select(func.count()).select_from(RunEvent).where(RunEvent.run_id == run_id)
            )
            or 0
        )
        stmt = (
            select(RunEvent)
            .where(RunEvent.run_id == run_id)
            .order_by(RunEvent.sequence_no.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), total

    def get_latest_approval(self, run_id: UUID) -> RunApproval | None:
        stmt = (
            select(RunApproval)
            .where(RunApproval.run_id == run_id)
            .order_by(RunApproval.decision_number.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def list_approvals(self, run_id: UUID) -> list[RunApproval]:
        stmt = (
            select(RunApproval)
            .where(RunApproval.run_id == run_id)
            .order_by(RunApproval.decision_number.asc())
        )
        return list(self.db.scalars(stmt).all())

    def add_approval(
        self,
        *,
        run: AssessmentRun,
        decision,
        submitted_by: UUID,
        reviewer_id: UUID,
        rationale: str,
        valid_until,
        created_at,
        reviewed_at,
        decision_number: int = 1,
    ) -> RunApproval:
        approval = RunApproval(
            workspace_id=run.workspace_id,
            run_id=run.id,
            decision_number=decision_number,
            decision=decision,
            submitted_by=submitted_by,
            reviewer_id=reviewer_id,
            rationale=rationale,
            plan_hash=run.plan_hash,
            scope_policy_id=run.scope_policy_id,
            scope_policy_version=run.scope_policy_version,
            authorization_id=run.authorization_id,
            target_hostname=run.target_hostname,
            execution_mode=run.execution_mode,
            adapter_id=run.adapter_id,
            profile_id=run.profile_id,
            profile_version=run.profile_version,
            valid_until=valid_until,
            created_at=created_at,
            reviewed_at=reviewed_at,
        )
        self.db.add(approval)
        self.db.flush()
        return approval


