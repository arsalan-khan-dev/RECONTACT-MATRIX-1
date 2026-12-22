"""Assessment record-management and lifecycle API v1 routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_workspace_audit_service,
    require_workspace_roles,
)
from app.db.session import get_db
from app.models.assessment import AssessmentStatus, AssessmentType
from app.models.user import User, UserRole
from app.schemas.assessment import (
    AssessmentCancelRequest,
    AssessmentCreate,
    AssessmentDetailRead,
    AssessmentRead,
    AssessmentReviewRequest,
    AssessmentSummaryRead,
    AssessmentUpdate,
    PaginatedAssessmentsResponse,
)
from app.services.assessment_service import AssessmentService
from app.services.audit_service import AuditService

router = APIRouter(prefix="/assessments", tags=["assessments"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _get_assessment_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> AssessmentService:
    return AssessmentService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


@router.get("", response_model=PaginatedAssessmentsResponse)
def list_assessments(
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
    target_id: UUID | None = None,
    status_filter: Annotated[AssessmentStatus | None, Query(alias="status")] = None,
    assessment_type: AssessmentType | None = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedAssessmentsResponse:
    """List assessment governance records with filters and pagination."""
    return service.list_assessments(
        target_id=target_id,
        status=status_filter,
        assessment_type=assessment_type,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=AssessmentRead, status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentRead:
    """Create a draft assessment pinned to an active target and scope policy."""
    assessment = service.create_draft(payload, actor=operator)
    return AssessmentRead.model_validate(assessment)


@router.get("/{assessment_id}", response_model=AssessmentDetailRead)
def get_assessment_detail(
    assessment_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentDetailRead:
    """Retrieve assessment detail with pinned scope policy summary."""
    return service.get_assessment_detail(assessment_id)


@router.patch("/{assessment_id}", response_model=AssessmentRead)
def update_assessment_draft(
    assessment_id: UUID,
    payload: AssessmentUpdate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentRead:
    """Update assessment metadata while in draft status."""
    assessment = service.update_draft(assessment_id, payload, actor=operator)
    return AssessmentRead.model_validate(assessment)


@router.post("/{assessment_id}/submit", response_model=AssessmentRead)
def submit_assessment(
    assessment_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentRead:
    """Submit a draft assessment for administrative approval."""
    assessment = service.submit_for_approval(assessment_id, actor=operator)
    return AssessmentRead.model_validate(assessment)


@router.post("/{assessment_id}/review", response_model=AssessmentRead)
def review_assessment(
    assessment_id: UUID,
    payload: AssessmentReviewRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentRead:
    """Admin-only review to approve or return a pending assessment to draft."""
    assessment = service.review_assessment(assessment_id, payload, admin=admin)
    return AssessmentRead.model_validate(assessment)


@router.post("/{assessment_id}/start", response_model=AssessmentRead)
def start_assessment(
    assessment_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentRead:
    """Transition approved -> in_progress (record-management state only)."""
    assessment = service.start_assessment(assessment_id, actor=operator)
    return AssessmentRead.model_validate(assessment)


@router.post("/{assessment_id}/complete", response_model=AssessmentRead)
def complete_assessment(
    assessment_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentRead:
    """Transition in_progress -> completed (terminal read-only record)."""
    assessment = service.complete_assessment(assessment_id, actor=operator)
    return AssessmentRead.model_validate(assessment)


@router.post("/{assessment_id}/cancel", response_model=AssessmentRead)
def cancel_assessment(
    assessment_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
    payload: AssessmentCancelRequest | None = None,
) -> AssessmentRead:
    """Cancel a non-terminal assessment."""
    assessment = service.cancel_assessment(
        assessment_id, actor=operator, reason=payload.reason if payload else None
    )
    return AssessmentRead.model_validate(assessment)


@router.get("/{assessment_id}/summary", response_model=AssessmentSummaryRead)
def get_assessment_summary(
    assessment_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[AssessmentService, Depends(_get_assessment_service)],
) -> AssessmentSummaryRead:
    """Return aggregated synthetic finding and evidence counts for an assessment."""
    return service.get_summary(assessment_id)
