"""Milestone B1 assessment run lifecycle API routes."""

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from kombu.exceptions import OperationalError
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_workspace_audit_service,
    require_workspace_roles,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, ServiceUnavailableError
from app.db.session import get_db
from app.models.assessment_run import AssessmentRunStatus
from app.models.user import User, UserRole
from app.schemas.assessment_run import (
    AssessmentRunCancellationRequest,
    AssessmentRunPauseResumeRequest,
    AssessmentRunCreate,
    AssessmentRunDetailRead,
    AssessmentRunRead,
    AssessmentRunStaleRecoveryRequest,
    AssessmentRunSubmit,
    PaginatedAssessmentRunsResponse,
    PaginatedRunEventsResponse,
    RunApprovalRequest,
)
from app.schemas.run_dispatch import (
    RunDispatchRecoveryRequest,
    RunDispatchRequest,
    RunDispatchResponse,
)
from app.services.assessment_adapters import LOCAL_TASK_NAME
from app.services.assessment_run_service import AssessmentRunService
from app.services.audit_service import AuditService
from app.services.run_dispatch_service import RunDispatchService
from app.workers.celery_app import celery_app

router = APIRouter(tags=["assessment-runs"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _get_assessment_run_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> AssessmentRunService:
    return AssessmentRunService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


def _get_run_dispatch_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> RunDispatchService:
    return RunDispatchService(
        db=db,
        audit_service=audit_service,
        settings=settings,
        workspace_id=workspace.workspace_id,
    )


@router.post(
    "/assessments/{assessment_id}/runs",
    response_model=AssessmentRunRead,
    status_code=status.HTTP_201_CREATED,
)
def create_assessment_run(
    assessment_id: UUID,
    payload: AssessmentRunCreate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    run = service.create_draft(assessment_id, payload, actor=operator)
    return AssessmentRunRead.model_validate(service._read(run))


@router.get("/runs", response_model=PaginatedAssessmentRunsResponse)
def list_assessment_runs(
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
    status_filter: Annotated[AssessmentRunStatus | None, Query(alias="status")] = None,
    assessment_id: UUID | None = None,
    target_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedAssessmentRunsResponse:
    return service.list_runs(
        assessment_id=assessment_id,
        target_id=target_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/runs/{run_id}", response_model=AssessmentRunDetailRead)
def get_assessment_run(
    run_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunDetailRead:
    return service.get_run_detail(run_id)


@router.post("/runs/{run_id}/submit", response_model=AssessmentRunRead)
def submit_assessment_run(
    run_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
    payload: AssessmentRunSubmit | None = None,
) -> AssessmentRunRead:
    return AssessmentRunRead.model_validate(
        service._read(service.submit_run(run_id, payload or AssessmentRunSubmit(), actor=operator))
    )


@router.post("/runs/{run_id}/cancel", response_model=AssessmentRunRead)
def cancel_assessment_run(
    run_id: UUID,
    payload: AssessmentRunCancellationRequest,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    return AssessmentRunRead.model_validate(
        service._read(service.cancel_run(run_id, payload, actor=operator))
    )


def _ensure_run_worker_inactive(run_id: UUID) -> None:
    inspector = celery_app.control.inspect(timeout=2)
    try:
        snapshots = [
            inspector.active(),
            inspector.reserved(),
            inspector.scheduled(),
        ]
    except (OperationalError, TimeoutError) as exc:
        raise ServiceUnavailableError(
            "Unable to verify that the controlled-local worker is inactive."
        ) from exc

    if any(snapshot is None or not snapshot for snapshot in snapshots):
        raise ServiceUnavailableError(
            "Unable to verify that the controlled-local worker is inactive."
        )

    run_id_text = str(run_id)
    for snapshot in snapshots:
        for tasks in snapshot.values():
            for task in tasks:
                task_data = json.dumps(
                    {"args": task.get("args"), "kwargs": task.get("kwargs")},
                    default=str,
                )
                if task.get("name") == LOCAL_TASK_NAME and run_id_text in task_data:
                    raise ConflictError(
                        "The controlled-local task is still active or queued.",
                        code="run_worker_active",
                    )


@router.post("/runs/{run_id}/recover-stale", response_model=AssessmentRunRead)
def recover_stale_assessment_run(
    run_id: UUID,
    payload: AssessmentRunStaleRecoveryRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    _ensure_run_worker_inactive(run_id)
    run = service.recover_stale_run(
        run_id,
        payload,
        admin=admin,
        worker_inactive=True,
    )
    return AssessmentRunRead.model_validate(service._read(run))


@router.post("/runs/{run_id}/pause", response_model=AssessmentRunRead)
def pause_assessment_run(
    run_id: UUID,
    payload: AssessmentRunPauseResumeRequest,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    return AssessmentRunRead.model_validate(
        service._read(service.pause_run(run_id, payload=payload, actor=operator))
    )


@router.post("/runs/{run_id}/resume", response_model=AssessmentRunRead)
def resume_assessment_run(
    run_id: UUID,
    payload: AssessmentRunPauseResumeRequest,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    return AssessmentRunRead.model_validate(
        service._read(service.resume_run(run_id, payload=payload, actor=operator))
    )


@router.post("/runs/{run_id}/approval", response_model=AssessmentRunRead)
def review_assessment_run(
    run_id: UUID,
    payload: RunApprovalRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    run = service.review_run(run_id, payload, admin=admin)
    return AssessmentRunRead.model_validate(service._read(run))


@router.post("/runs/{run_id}/approve", response_model=AssessmentRunRead)
def approve_assessment_run(
    run_id: UUID,
    payload: RunApprovalRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    if payload.decision != "approve":
        raise ConflictError(
            "The approve route requires decision='approve'.",
            code="approval_decision_mismatch",
        )
    run = service.review_run(run_id, payload, admin=admin)
    return AssessmentRunRead.model_validate(service._read(run))


@router.post("/runs/{run_id}/reject", response_model=AssessmentRunRead)
def reject_assessment_run(
    run_id: UUID,
    payload: RunApprovalRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
) -> AssessmentRunRead:
    if payload.decision != "reject":
        raise ConflictError(
            "The reject route requires decision='reject'.",
            code="approval_decision_mismatch",
        )
    run = service.review_run(run_id, payload, admin=admin)
    return AssessmentRunRead.model_validate(service._read(run))


@router.get("/runs/{run_id}/events", response_model=PaginatedRunEventsResponse)
def list_assessment_run_events(
    run_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[AssessmentRunService, Depends(_get_assessment_run_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedRunEventsResponse:
    return service.list_events(run_id, limit=limit, offset=offset)


@router.post(
    "/runs/{run_id}/dispatch",
    response_model=RunDispatchResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def dispatch_approved_run(
    run_id: UUID,
    payload: RunDispatchRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[RunDispatchService, Depends(_get_run_dispatch_service)],
) -> RunDispatchResponse:
    return service.dispatch(run_id, payload, actor=admin)


@router.get("/runs/{run_id}/dispatch", response_model=RunDispatchResponse)
def get_run_dispatch_status(
    run_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[RunDispatchService, Depends(_get_run_dispatch_service)],
) -> RunDispatchResponse:
    return service.get_status(run_id)


@router.post(
    "/runs/{run_id}/dispatch/recover",
    response_model=RunDispatchResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def recover_run_dispatch(
    run_id: UUID,
    payload: RunDispatchRecoveryRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[RunDispatchService, Depends(_get_run_dispatch_service)],
) -> RunDispatchResponse:
    return service.recover(run_id, payload, actor=admin)
