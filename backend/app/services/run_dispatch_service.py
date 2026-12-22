"""Transactional approved-run outbox operations; no worker or target networking."""

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.correlation import get_correlation_id
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.core.sanitization import sanitize_mapping, sanitize_string
from app.db.session import check_redis_health
from app.models.assessment_run import (
    AssessmentRun,
    AssessmentRunStatus,
    RunApprovalDecision,
    RunEvent,
)
from app.models.audit_log import AuditOutcome
from app.models.run_dispatch import (
    RunDispatchAttemptStatus,
    RunDispatchOutbox,
    RunDispatchRequestType,
    RunDispatchStatus,
)
from app.models.user import User
from app.repositories.assessment_run_repository import AssessmentRunRepository
from app.repositories.run_dispatch_repository import RunDispatchRepository
from app.schemas.run_dispatch import (
    RunDispatchRecoveryRequest,
    RunDispatchRequest,
    RunDispatchResponse,
    RunDispatchStatusRead,
)
from app.services.assessment_adapters import (
    AUTHORIZED_ADAPTER_ID,
    LOCAL_ADAPTER_ID,
    LOCAL_FIXTURE_ID,
    LOCAL_TASK_NAME,
    controlled_local_run_payload,
)
from app.services.assessment_run_service import AssessmentRunService
from app.services.audit_service import AuditService
from app.services.authorized_config_contract import (
    AUTHORIZED_CONFIG_ADAPTER_ID,
    AUTHORIZED_CONFIG_TASK_NAME,
    authorized_config_run_payload,
)
from app.services.authorized_live_contract import (
    AUTHORIZED_LIVE_ADAPTER_ID,
    AUTHORIZED_LIVE_MODE,
    AUTHORIZED_LIVE_TASK_NAME,
    authorized_live_run_payload,
)
from app.services.synthetic_worker_profiles import (
    SYNTHETIC_RUN_TASK_NAME,
    resolve_synthetic_profile,
    synthetic_run_payload,
)

MAX_DISPATCH_ATTEMPTS = 5
DISPATCH_RETRY_BASE_SECONDS = 30
DISPATCH_RETRY_MAX_SECONDS = 900
_FAILURE_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


class RunDispatchService:
    """Create and recover durable queue records for explicitly allowlisted run plans."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        settings: Settings | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.audit = audit_service or AuditService(db)
        self.runs = AssessmentRunRepository(db)
        self.dispatches = RunDispatchRepository(db)
        self.governance = AssessmentRunService(
            db=db,
            audit_service=self.audit,
            workspace_id=workspace_id,
        )
        self.settings = settings or get_settings()

    def _check_dispatch_boundary(
        self,
        *,
        run: AssessmentRun,
        actor: User,
        request_correlation_id: str,
        action: str,
    ) -> None:
        if not self.settings.WORKER_ENABLED:
            reason = "Worker dispatch is disabled."
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason=reason,
                code="worker_disabled",
                action=action,
            )
            raise ServiceUnavailableError(reason)
        if self.settings.QUEUE_REQUIRE_REDIS and not check_redis_health(self.settings):
            reason = "Redis broker is unavailable."
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason=reason,
                code="redis_unavailable",
                action=action,
            )
            raise ServiceUnavailableError(reason)

    def _audit(
        self,
        *,
        event_type: str,
        outcome: AuditOutcome,
        action: str,
        run: AssessmentRun,
        request_correlation_id: str,
        actor: User | None = None,
        actor_email: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        details = {"request_correlation_id": request_correlation_id}
        if metadata:
            details.update(metadata)
        self.audit.record_event(
            event_type=event_type,
            resource_type="assessment_run",
            resource_id=str(run.id),
            action=action,
            outcome=outcome,
            actor=actor,
            actor_email=actor_email,
            correlation_id=run.correlation_id,
            metadata=details,
            strict=True,
        )

    def _denied(
        self,
        *,
        run: AssessmentRun,
        actor: User,
        request_correlation_id: str,
        reason: str,
        code: str,
        action: str,
    ) -> None:
        self._audit(
            event_type="run.dispatch.denied",
            outcome=AuditOutcome.DENIED,
            action=action,
            run=run,
            request_correlation_id=request_correlation_id,
            actor=actor,
            metadata={"reason": reason, "code": code},
        )

    def _get_run_for_update(self, run_id: UUID) -> AssessmentRun:
        run = self.runs.get_by_id_for_update(
            run_id,
            workspace_id=self.workspace_id,
        )
        if run is None:
            raise NotFoundError("Assessment run not found.")
        return run

    def _check_request_snapshot(
        self,
        *,
        run: AssessmentRun,
        expected_revision: int,
        plan_hash: str,
        actor: User,
        request_correlation_id: str,
        action: str,
    ) -> None:
        if expected_revision != run.revision:
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason="Assessment run changed since it was loaded.",
                code="stale_resource",
                action=action,
            )
            raise ConflictError(
                "Assessment run changed since it was loaded.",
                code="stale_resource",
            )
        if plan_hash != run.plan_hash:
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason="Submitted plan hash does not match the immutable run plan.",
                code="stale_resource",
                action=action,
            )
            raise ConflictError(
                "Submitted plan hash does not match the immutable run plan.",
                code="stale_resource",
            )

    def _validate_approval_and_scope(self, run: AssessmentRun) -> None:
        approval = self.runs.get_latest_approval(run.id)
        now = datetime.now(UTC)
        if run.workspace_id is None:
            raise ConflictError(
                "Run workspace ownership is required before dispatch.",
                code="workspace_ownership_missing",
            )
        if (
            run.status not in (AssessmentRunStatus.APPROVED, AssessmentRunStatus.QUEUED)
            or approval is None
            or approval.decision != RunApprovalDecision.APPROVED
            or approval.reviewer_id is None
            or approval.reviewer_id in (run.created_by, run.submitted_by)
            or approval.plan_hash != run.plan_hash
            or approval.scope_policy_id != run.scope_policy_id
            or approval.scope_policy_version != run.scope_policy_version
            or approval.authorization_id != run.authorization_id
            or approval.target_hostname != run.target_hostname
            or approval.execution_mode != run.execution_mode
            or approval.adapter_id != run.adapter_id
            or approval.profile_id != run.profile_id
            or approval.profile_version != run.profile_version
            or run.approved_by != approval.reviewer_id
            or approval.valid_until.astimezone(UTC) <= now
        ):
            raise ConflictError(
                "The run does not have a current independent approval for this exact plan.",
                code="scope_authorization_denied",
            )
        if run.execution_mode == "synthetic":
            try:
                resolve_synthetic_profile(run.profile_id, run.profile_version)
            except ValueError as exc:
                raise ConflictError(
                    "The run profile is not allowlisted for synthetic execution.",
                    code="invalid_run_profile",
                ) from exc
        elif run.execution_mode == "controlled_local":
            if run.adapter_id != LOCAL_ADAPTER_ID or run.local_fixture_id != LOCAL_FIXTURE_ID:
                raise ConflictError(
                    "The controlled-local adapter or fixture is not allowlisted.",
                    code="invalid_run_profile",
                )
        elif run.execution_mode == "authorized_architecture":
            if run.adapter_id != AUTHORIZED_ADAPTER_ID:
                raise ConflictError(
                    "The authorized architecture adapter is not recognized.",
                    code="invalid_run_profile",
                )
            raise ConflictError(
                "Authorized target execution is not enabled; this mode is governance-only.",
                code="adapter_unavailable",
            )
        elif run.execution_mode == "authorized_config":
            if run.adapter_id != AUTHORIZED_CONFIG_ADAPTER_ID or not run.target_hostname:
                raise ConflictError(
                    "Authorized configuration adapter or hostname is invalid.",
                    code="invalid_run_profile",
                )
        elif run.execution_mode == AUTHORIZED_LIVE_MODE:
            if run.adapter_id != AUTHORIZED_LIVE_ADAPTER_ID or not run.target_hostname:
                raise ConflictError(
                    "Authorized live adapter or hostname is invalid.",
                    code="invalid_run_profile",
                )
        else:
            raise ConflictError("Execution mode is not supported.", code="invalid_run_profile")
        self.governance.revalidate_run(run)

    def _block_outbox(
        self,
        *,
        run: AssessmentRun,
        outbox: RunDispatchOutbox,
        actor: User,
        request_correlation_id: str,
        error: ConflictError,
        action: str,
    ) -> None:
        now = datetime.now(UTC)
        outbox.status = RunDispatchStatus.BLOCKED
        outbox.last_error_code = error.code[:64]
        self.dispatches.save_outbox(outbox)
        latest = self.dispatches.get_latest_attempt(outbox.id, for_update=True)
        if latest and latest.status in (
            RunDispatchAttemptStatus.PENDING,
            RunDispatchAttemptStatus.RETRY_SCHEDULED,
        ):
            latest.status = RunDispatchAttemptStatus.BLOCKED
            latest.failure_code = error.code[:64]
            latest.completed_at = now
            self.dispatches.save_attempt(latest)
        previous = run.status
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        self._record_run_event(
            run=run,
            event_type="run.dispatch.blocked",
            previous_status=previous,
            actor=actor,
            request_correlation_id=request_correlation_id,
            payload={
                "outbox_id": str(outbox.id),
                "attempt_count": outbox.attempt_count,
                "failure_code": error.code,
            },
        )
        self._denied(
            run=run,
            actor=actor,
            request_correlation_id=request_correlation_id,
            reason=error.message,
            code=error.code,
            action=action,
        )

    def _validate_or_block(
        self,
        *,
        run: AssessmentRun,
        outbox: RunDispatchOutbox | None,
        actor: User,
        request_correlation_id: str,
        action: str,
    ) -> None:
        try:
            self._validate_approval_and_scope(run)
        except NotFoundError as exc:
            conflict = ConflictError(
                "The approved run scope is no longer available.",
                code="scope_authorization_denied",
            )
            if outbox is not None:
                self._block_outbox(
                    run=run,
                    outbox=outbox,
                    actor=actor,
                    request_correlation_id=request_correlation_id,
                    error=conflict,
                    action=action,
                )
            else:
                self._denied(
                    run=run,
                    actor=actor,
                    request_correlation_id=request_correlation_id,
                    reason=conflict.message,
                    code=conflict.code,
                    action=action,
                )
            raise conflict from exc
        except ConflictError as exc:
            if outbox is not None:
                self._block_outbox(
                    run=run,
                    outbox=outbox,
                    actor=actor,
                    request_correlation_id=request_correlation_id,
                    error=exc,
                    action=action,
                )
            else:
                self._denied(
                    run=run,
                    actor=actor,
                    request_correlation_id=request_correlation_id,
                    reason=exc.message,
                    code=exc.code,
                    action=action,
                )
            raise

    def _idempotent_result(
        self,
        *,
        run: AssessmentRun,
        idempotency_key: str,
        request_type: RunDispatchRequestType,
        plan_hash: str,
        actor: User,
        request_correlation_id: str,
        action: str,
    ) -> RunDispatchResponse | None:
        existing = self.dispatches.get_attempt_by_idempotency_key(
            idempotency_key, workspace_id=self.workspace_id
        )
        if existing is None:
            return None
        outbox = self.dispatches.get_outbox_by_id(existing.outbox_id)
        if (
            outbox is not None
            and outbox.run_id == run.id
            and outbox.plan_hash == plan_hash
            and existing.request_type == request_type
        ):
            return self._response(run, outbox)
        reason = "Idempotency key is already associated with a different dispatch request."
        self._denied(
            run=run,
            actor=actor,
            request_correlation_id=request_correlation_id,
            reason=reason,
            code="idempotency_key_conflict",
            action=action,
        )
        raise ConflictError(reason, code="idempotency_key_conflict")

    def _record_run_event(
        self,
        *,
        run: AssessmentRun,
        event_type: str,
        previous_status: AssessmentRunStatus,
        actor: User | None,
        request_correlation_id: str,
        payload: dict,
    ) -> None:
        event_count = int(
            self.db.scalar(
                select(func.count()).select_from(RunEvent).where(RunEvent.run_id == run.id)
            )
            or 0
        )
        details = dict(payload)
        details["request_correlation_id"] = request_correlation_id
        self.runs.add_event(
            run=run,
            sequence_no=event_count + 1,
            event_type=event_type,
            previous_status=previous_status,
            new_status=run.status,
            actor_id=actor.id if actor else None,
            correlation_id=run.correlation_id,
            payload=sanitize_mapping(details),
            created_at=datetime.now(UTC),
        )

    def _response(
        self,
        run: AssessmentRun,
        outbox: RunDispatchOutbox,
    ) -> RunDispatchResponse:
        return RunDispatchResponse(
            run_id=run.id,
            run_status=run.status,
            run_revision=run.revision,
            dispatch=RunDispatchStatusRead.model_validate(
                {
                    **{
                        field: getattr(outbox, field)
                        for field in (
                            "id",
                            "run_id",
                            "task_name",
                            "plan_hash",
                            "status",
                            "attempt_count",
                            "available_at",
                            "correlation_id",
                            "request_correlation_id",
                            "requested_by",
                            "last_error_code",
                            "delivered_at",
                            "created_at",
                            "updated_at",
                        )
                    },
                    "attempts": self.dispatches.list_attempts(outbox.id),
                }
            ),
        )

    def dispatch(
        self,
        run_id: UUID,
        payload: RunDispatchRequest,
        actor: User,
    ) -> RunDispatchResponse:
        request_correlation_id = get_correlation_id()
        run = self._get_run_for_update(run_id)
        self._check_dispatch_boundary(
            run=run,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="dispatch",
        )
        existing = self._idempotent_result(
            run=run,
            idempotency_key=payload.idempotency_key,
            request_type=RunDispatchRequestType.INITIAL,
            plan_hash=payload.plan_hash,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="dispatch",
        )
        if existing is not None:
            return existing
        self._check_request_snapshot(
            run=run,
            expected_revision=payload.expected_revision,
            plan_hash=payload.plan_hash,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="dispatch",
        )
        if run.status != AssessmentRunStatus.APPROVED:
            reason = "Only an approved run can be added to the dispatch outbox."
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason=reason,
                code="invalid_run_transition",
                action="dispatch",
            )
            raise ConflictError(reason, code="invalid_run_transition")
        if self.dispatches.get_outbox_for_run(run.id) is not None:
            reason = "This run already has a dispatch outbox record."
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason=reason,
                code="dispatch_already_requested",
                action="dispatch",
            )
            raise ConflictError(reason, code="dispatch_already_requested")
        self._validate_or_block(
            run=run,
            outbox=None,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="dispatch",
        )

        now = datetime.now(UTC)
        if run.execution_mode == "synthetic":
            task_name = SYNTHETIC_RUN_TASK_NAME
            payload_json = synthetic_run_payload(
                run_id=run.id,
                workspace_id=run.workspace_id,
                plan_hash=run.plan_hash,
                profile_id=run.profile_id,
                profile_version=run.profile_version,
                correlation_id=run.correlation_id,
                attempt_number=1,
            )
        elif run.execution_mode == "controlled_local":
            task_name = LOCAL_TASK_NAME
            payload_json = controlled_local_run_payload(
                run_id=run.id,
                workspace_id=run.workspace_id,
                plan_hash=run.plan_hash,
                fixture_id=run.local_fixture_id or "",
                correlation_id=run.correlation_id,
                attempt_number=1,
            )
        elif run.execution_mode == "authorized_config":
            task_name = AUTHORIZED_CONFIG_TASK_NAME
            payload_json = authorized_config_run_payload(
                run_id=run.id,
                workspace_id=run.workspace_id,
                plan_hash=run.plan_hash,
                hostname=run.target_hostname or "",
                correlation_id=run.correlation_id,
                attempt_number=1,
            )
        elif run.execution_mode == AUTHORIZED_LIVE_MODE:
            task_name = AUTHORIZED_LIVE_TASK_NAME
            payload_json = authorized_live_run_payload(
                run_id=run.id,
                workspace_id=run.workspace_id,
                plan_hash=run.plan_hash,
                hostname=run.target_hostname or "",
                correlation_id=run.correlation_id,
                attempt_number=1,
            )
        else:
            raise ConflictError(
                "The run execution mode cannot be dispatched.",
                code="adapter_unavailable",
            )
        outbox = self.dispatches.create_outbox(
            workspace_id=run.workspace_id,
            run_id=run.id,
            task_name=task_name,
            plan_hash=run.plan_hash,
            payload=payload_json,
            status=RunDispatchStatus.PENDING,
            attempt_count=1,
            available_at=now,
            correlation_id=run.correlation_id,
            request_correlation_id=request_correlation_id,
            requested_by=actor.id,
        )
        self.dispatches.create_attempt(
            workspace_id=run.workspace_id,
            outbox_id=outbox.id,
            attempt_number=1,
            request_type=RunDispatchRequestType.INITIAL,
            idempotency_key=payload.idempotency_key,
            status=RunDispatchAttemptStatus.PENDING,
            requested_by=actor.id,
            correlation_id=run.correlation_id,
            request_correlation_id=request_correlation_id,
            created_at=now,
        )
        previous = run.status
        run.status = AssessmentRunStatus.QUEUED
        run.queued_at = now
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        self._record_run_event(
            run=run,
            event_type="run.dispatch_queued",
            previous_status=previous,
            actor=actor,
            request_correlation_id=request_correlation_id,
            payload={
                "outbox_id": str(outbox.id),
                "attempt_number": 1,
                "plan_hash": run.plan_hash,
                "task_name": outbox.task_name,
            },
        )
        self._audit(
            event_type="run.dispatch.queued",
            outcome=AuditOutcome.SUCCESS,
            action="dispatch",
            run=run,
            request_correlation_id=request_correlation_id,
            actor=actor,
            metadata={
                "outbox_id": str(outbox.id),
                "attempt_number": 1,
                "plan_hash": run.plan_hash,
                "status": outbox.status.value,
            },
        )
        return self._response(run, outbox)

    def get_status(self, run_id: UUID) -> RunDispatchResponse:
        run = self.runs.get_by_id(run_id, workspace_id=self.workspace_id)
        if run is None:
            raise NotFoundError("Assessment run not found.")
        outbox = self.dispatches.get_outbox_for_run(run.id)
        if outbox is None:
            raise NotFoundError("No dispatch outbox record exists for this run.")
        return self._response(run, outbox)

    def recover(
        self,
        run_id: UUID,
        payload: RunDispatchRecoveryRequest,
        actor: User,
    ) -> RunDispatchResponse:
        request_correlation_id = get_correlation_id()
        run = self._get_run_for_update(run_id)
        self._check_dispatch_boundary(
            run=run,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="recover",
        )
        existing = self._idempotent_result(
            run=run,
            idempotency_key=payload.idempotency_key,
            request_type=RunDispatchRequestType.RETRY,
            plan_hash=payload.plan_hash,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="recover",
        )
        if existing is not None:
            return existing
        outbox = self.dispatches.get_outbox_for_run_for_update(run.id)
        if outbox is None:
            raise NotFoundError("No dispatch outbox record exists for this run.")
        self._check_request_snapshot(
            run=run,
            expected_revision=payload.expected_revision,
            plan_hash=payload.plan_hash,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="recover",
        )
        latest = self.dispatches.get_latest_attempt(outbox.id, for_update=True)
        if (
            run.status != AssessmentRunStatus.QUEUED
            or outbox.status not in (RunDispatchStatus.RETRY_WAIT, RunDispatchStatus.BLOCKED)
            or latest is None
            or latest.status
            not in (
                RunDispatchAttemptStatus.RETRY_SCHEDULED,
                RunDispatchAttemptStatus.BLOCKED,
            )
        ):
            reason = "Only a failed or blocked, non-terminal dispatch can be recovered."
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason=reason,
                code="invalid_dispatch_recovery",
                action="recover",
            )
            raise ConflictError(reason, code="invalid_dispatch_recovery")
        if outbox.attempt_count >= MAX_DISPATCH_ATTEMPTS:
            reason = "The maximum number of dispatch attempts has been reached."
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason=reason,
                code="dispatch_attempts_exhausted",
                action="recover",
            )
            raise ConflictError(reason, code="dispatch_attempts_exhausted")
        if outbox.status == RunDispatchStatus.RETRY_WAIT and outbox.available_at.astimezone(
            UTC
        ) > datetime.now(UTC):
            reason = "The dispatch retry backoff window has not elapsed."
            self._denied(
                run=run,
                actor=actor,
                request_correlation_id=request_correlation_id,
                reason=reason,
                code="dispatch_retry_not_due",
                action="recover",
            )
            raise ConflictError(reason, code="dispatch_retry_not_due")
        self._validate_or_block(
            run=run,
            outbox=outbox,
            actor=actor,
            request_correlation_id=request_correlation_id,
            action="recover",
        )

        now = datetime.now(UTC)
        next_attempt_number = outbox.attempt_count + 1
        attempt = self.dispatches.create_attempt(
            workspace_id=run.workspace_id,
            outbox_id=outbox.id,
            attempt_number=next_attempt_number,
            request_type=RunDispatchRequestType.RETRY,
            idempotency_key=payload.idempotency_key,
            status=RunDispatchAttemptStatus.PENDING,
            requested_by=actor.id,
            correlation_id=run.correlation_id,
            request_correlation_id=request_correlation_id,
            reason=payload.reason,
            retry_of_attempt_id=latest.id,
            created_at=now,
        )
        outbox.status = RunDispatchStatus.PENDING
        outbox.attempt_count = next_attempt_number
        outbox.available_at = now
        outbox.last_error_code = None
        outbox.delivered_at = None
        outbox.request_correlation_id = request_correlation_id
        self.dispatches.save_outbox(outbox)
        outbox.payload = {
            **outbox.payload,
            "attempt_number": next_attempt_number,
            "correlation_id": run.correlation_id,
        }
        self.dispatches.save_outbox(outbox)

        previous = run.status
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        self._record_run_event(
            run=run,
            event_type="run.dispatch_retry_queued",
            previous_status=previous,
            actor=actor,
            request_correlation_id=request_correlation_id,
            payload={
                "outbox_id": str(outbox.id),
                "attempt_id": str(attempt.id),
                "attempt_number": next_attempt_number,
                "plan_hash": run.plan_hash,
                "reason_length": len(payload.reason),
            },
        )
        self._audit(
            event_type="run.dispatch.retry_queued",
            outcome=AuditOutcome.SUCCESS,
            action="recover",
            run=run,
            request_correlation_id=request_correlation_id,
            actor=actor,
            metadata={
                "outbox_id": str(outbox.id),
                "attempt_number": next_attempt_number,
                "plan_hash": run.plan_hash,
                "reason_length": len(payload.reason),
            },
        )
        return self._response(run, outbox)

    def record_delivery_failure(
        self,
        outbox_id: UUID,
        *,
        failure_code: str,
        retryable: bool,
    ) -> RunDispatchStatusRead:
        """Record a transport failure for an internal future publisher; never executes a run."""
        code = sanitize_string(failure_code.strip().lower(), max_length=64)
        if not _FAILURE_CODE_PATTERN.fullmatch(code):
            raise ValueError("failure_code must be a lowercase machine-readable code.")
        outbox = self.dispatches.get_outbox_by_id(outbox_id)
        if outbox is None:
            raise NotFoundError("Dispatch outbox record not found.")
        run = self._get_run_for_update(outbox.run_id)
        outbox = self.dispatches.get_outbox_by_id_for_update(outbox_id)
        if outbox is None:
            raise NotFoundError("Dispatch outbox record not found.")
        latest = self.dispatches.get_latest_attempt(outbox.id, for_update=True)
        if (
            latest is not None
            and latest.failure_code == code
            and latest.status
            in (RunDispatchAttemptStatus.RETRY_SCHEDULED, RunDispatchAttemptStatus.FAILED)
        ):
            return RunDispatchStatusRead.model_validate(
                {
                    **{
                        field: getattr(outbox, field)
                        for field in (
                            "id",
                            "run_id",
                            "task_name",
                            "plan_hash",
                            "status",
                            "attempt_count",
                            "available_at",
                            "correlation_id",
                            "request_correlation_id",
                            "requested_by",
                            "last_error_code",
                            "delivered_at",
                            "created_at",
                            "updated_at",
                        )
                    },
                    "attempts": self.dispatches.list_attempts(outbox.id),
                }
            )
        if (
            outbox.status != RunDispatchStatus.PENDING
            or latest is None
            or latest.status != RunDispatchAttemptStatus.PENDING
        ):
            raise ConflictError(
                "Only a pending outbox attempt can be failed.",
                code="invalid_dispatch_transition",
            )
        now = datetime.now(UTC)
        may_retry = retryable and outbox.attempt_count < MAX_DISPATCH_ATTEMPTS
        retry_at = None
        if may_retry:
            delay = min(
                DISPATCH_RETRY_BASE_SECONDS * (2 ** (outbox.attempt_count - 1)),
                DISPATCH_RETRY_MAX_SECONDS,
            )
            retry_at = now + timedelta(seconds=delay)
            outbox.status = RunDispatchStatus.RETRY_WAIT
            outbox.available_at = retry_at
            latest.status = RunDispatchAttemptStatus.RETRY_SCHEDULED
        else:
            outbox.status = RunDispatchStatus.FAILED
            latest.status = RunDispatchAttemptStatus.FAILED
            latest.completed_at = now
        outbox.last_error_code = code
        latest.failure_code = code
        latest.completed_at = now
        self.dispatches.save_attempt(latest)
        self.dispatches.save_outbox(outbox)
        previous = run.status
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        request_correlation_id = get_correlation_id()
        event_type = "run.dispatch.retry_scheduled" if may_retry else "run.dispatch.failed"
        self._record_run_event(
            run=run,
            event_type=event_type,
            previous_status=previous,
            actor=None,
            request_correlation_id=request_correlation_id,
            payload={
                "outbox_id": str(outbox.id),
                "attempt_number": latest.attempt_number,
                "failure_code": code,
                "retry_at": retry_at.isoformat() if retry_at else None,
            },
        )
        self._audit(
            event_type=event_type,
            outcome=AuditOutcome.FAILURE,
            action="deliver",
            run=run,
            request_correlation_id=request_correlation_id,
            actor_email="dispatch-service",
            metadata={
                "outbox_id": str(outbox.id),
                "attempt_number": latest.attempt_number,
                "failure_code": code,
                "retry_at": retry_at.isoformat() if retry_at else None,
                "retryable": may_retry,
            },
        )
        return RunDispatchStatusRead.model_validate(
            {
                **{
                    field: getattr(outbox, field)
                    for field in (
                        "id",
                        "run_id",
                        "task_name",
                        "plan_hash",
                        "status",
                        "attempt_count",
                        "available_at",
                        "correlation_id",
                        "request_correlation_id",
                        "requested_by",
                        "last_error_code",
                        "delivered_at",
                        "created_at",
                        "updated_at",
                    )
                },
                "attempts": self.dispatches.list_attempts(outbox.id),
            }
        )

    def record_delivery_success(self, outbox_id: UUID) -> RunDispatchStatusRead:
        """Record transport acceptance only; the run remains queued and unexecuted."""
        outbox = self.dispatches.get_outbox_by_id(outbox_id)
        if outbox is None:
            raise NotFoundError("Dispatch outbox record not found.")
        run = self._get_run_for_update(outbox.run_id)
        outbox = self.dispatches.get_outbox_by_id_for_update(outbox_id)
        if outbox is None:
            raise NotFoundError("Dispatch outbox record not found.")
        latest = self.dispatches.get_latest_attempt(outbox.id, for_update=True)
        if (
            outbox.status == RunDispatchStatus.DELIVERED
            and latest is not None
            and latest.status == RunDispatchAttemptStatus.DELIVERED
        ):
            return self.get_status(run.id).dispatch
        if (
            outbox.status != RunDispatchStatus.PENDING
            or latest is None
            or latest.status != RunDispatchAttemptStatus.PENDING
        ):
            raise ConflictError(
                "Only a pending outbox attempt can be marked delivered.",
                code="invalid_dispatch_transition",
            )
        now = datetime.now(UTC)
        outbox.status = RunDispatchStatus.DELIVERED
        outbox.delivered_at = now
        latest.status = RunDispatchAttemptStatus.DELIVERED
        latest.completed_at = now
        self.dispatches.save_attempt(latest)
        self.dispatches.save_outbox(outbox)
        previous = run.status
        run.revision += 1
        run.updated_at = now
        self.runs.save(run)
        request_correlation_id = get_correlation_id()
        self._record_run_event(
            run=run,
            event_type="run.dispatch_delivered",
            previous_status=previous,
            actor=None,
            request_correlation_id=request_correlation_id,
            payload={
                "outbox_id": str(outbox.id),
                "attempt_number": latest.attempt_number,
                "transport_only": True,
            },
        )
        self._audit(
            event_type="run.dispatch.delivered",
            outcome=AuditOutcome.SUCCESS,
            action="deliver",
            run=run,
            request_correlation_id=request_correlation_id,
            actor_email="dispatch-service",
            metadata={
                "outbox_id": str(outbox.id),
                "attempt_number": latest.attempt_number,
                "transport_only": True,
            },
        )
        return self.get_status(run.id).dispatch
