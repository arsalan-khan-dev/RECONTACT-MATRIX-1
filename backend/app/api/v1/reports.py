"""Phase 5 snapshot-bound report lifecycle APIs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import Response as FastAPIResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_workspace_audit_service,
    require_workspace_roles,
)
from app.db.session import get_db
from app.models.audit_log import AuditOutcome
from app.models.reporting import ReportRecord
from app.models.user import User, UserRole
from app.schemas.phase5 import PaginatedReports, ReportCreate, ReportRead
from app.services.audit_service import AuditService
from app.services.phase5_report_service import ReportService
from app.services.report_storage import ReportArtifactStore

router = APIRouter(tags=["reports"])
_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> ReportService:
    return ReportService(
        db,
        audit_service,
        ReportArtifactStore(),
        workspace_id=workspace.workspace_id,
    )


@router.post("/assessments/{assessment_id}/reports", response_model=ReportRead, status_code=201)
def create_assessment_report(
    assessment_id: UUID,
    payload: ReportCreate,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[ReportService, Depends(_service)],
) -> ReportRead:
    row = service.create_report(
        assessment_id,
        payload.report_type,
        payload.format,
        payload.snapshot_id,
        actor,
    )
    return ReportRead.model_validate(row)


@router.get("/reports", response_model=PaginatedReports)
def list_reports(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedReports:
    filters = [ReportRecord.workspace_id == workspace.workspace_id]
    total = int(
        db.scalar(
            select(func.count()).select_from(ReportRecord).where(*filters)
        )
        or 0
    )
    rows = list(
        db.scalars(
            select(ReportRecord)
            .where(*filters)
            .order_by(ReportRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    response = PaginatedReports(
        items=[ReportRead.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
    audit_service.record_event(
        event_type="report.list.accessed",
        resource_type="report",
        action="list",
        outcome=AuditOutcome.SUCCESS,
        actor=_actor,
        metadata={"returned_count": len(rows)},
    )
    return response


@router.get("/reports/{report_id}", response_model=ReportRead)
def get_report(
    report_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[ReportService, Depends(_service)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
) -> ReportRead:
    row = ReportRead.model_validate(service.get_report(report_id))
    audit_service.record_event(
        event_type="report.detail.accessed",
        resource_type="report",
        resource_id=str(report_id),
        action="read",
        outcome=AuditOutcome.SUCCESS,
        actor=_actor,
        metadata={"assessment_id": str(row.assessment_id)},
    )
    return row


@router.get("/reports/{report_id}/content/{report_format}")
def download_report(
    report_id: UUID,
    report_format: str,
    actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[ReportService, Depends(_service)],
) -> FastAPIResponse:
    data, mime_type = service.load_artifact(report_id, report_format, actor)
    return FastAPIResponse(
        content=data,
        media_type=mime_type,
        headers={"Content-Disposition": f'attachment; filename="{report_id}.{report_format}"'},
    )


@router.delete("/reports/{report_id}", status_code=204)
def retire_report(
    report_id: UUID,
    actor: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[ReportService, Depends(_service)],
) -> Response:
    service.retire_report(report_id, actor)
    return Response(status_code=204)
