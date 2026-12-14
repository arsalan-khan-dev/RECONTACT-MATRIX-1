"""Synthetic Findings, Evidence Metadata, and Risk Summary API v1 routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_workspace_audit_service,
    require_workspace_roles,
)
from app.db.session import get_db
from app.models.finding import FindingSeverity, FindingStatus
from app.models.user import User, UserRole
from app.schemas.evidence import EvidenceCreate, EvidenceRead, EvidenceUpdate
from app.schemas.finding import (
    FindingCreate,
    FindingDetailRead,
    FindingRead,
    FindingStatusUpdate,
    FindingUpdate,
    PaginatedFindingsResponse,
    RiskSummaryRead,
)
from app.services.audit_service import AuditService
from app.services.evidence_service import EvidenceService
from app.services.finding_service import FindingService

router = APIRouter(tags=["findings-and-risk"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _get_finding_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> FindingService:
    return FindingService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


def _get_evidence_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> EvidenceService:
    return EvidenceService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


@router.get("/findings", response_model=PaginatedFindingsResponse)
def list_findings(
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[FindingService, Depends(_get_finding_service)],
    assessment_id: UUID | None = None,
    target_id: UUID | None = None,
    severity: FindingSeverity | None = None,
    status_filter: Annotated[FindingStatus | None, Query(alias="status")] = None,
    category: Annotated[str | None, Query(max_length=100)] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedFindingsResponse:
    """List synthetic findings with filtering and pagination."""
    return service.list_findings(
        assessment_id=assessment_id,
        target_id=target_id,
        severity=severity,
        status=status_filter,
        category=category,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/assessments/{assessment_id}/findings",
    response_model=FindingRead,
    status_code=status.HTTP_201_CREATED,
)
def create_finding(
    assessment_id: UUID,
    payload: FindingCreate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[FindingService, Depends(_get_finding_service)],
) -> FindingRead:
    """Create a synthetic finding on an eligible (non-terminal) assessment."""
    finding = service.create_finding(assessment_id, payload, actor=operator)
    return FindingRead.model_validate(finding)


@router.get("/findings/{finding_id}", response_model=FindingDetailRead)
def get_finding_detail(
    finding_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[FindingService, Depends(_get_finding_service)],
) -> FindingDetailRead:
    """Retrieve synthetic finding detail including evidence metadata."""
    return service.get_finding_detail(finding_id)


@router.get("/evidence/{evidence_id}", response_model=EvidenceRead)
def get_finding_evidence(
    evidence_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[EvidenceService, Depends(_get_evidence_service)],
) -> EvidenceRead:
    """Retrieve sanitized synthetic evidence metadata."""
    return EvidenceRead.model_validate(service.get_evidence(evidence_id))


@router.patch("/findings/{finding_id}", response_model=FindingRead)
def update_finding(
    finding_id: UUID,
    payload: FindingUpdate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[FindingService, Depends(_get_finding_service)],
) -> FindingRead:
    """Update synthetic finding metadata (severity overrides require admin)."""
    finding = service.update_finding(finding_id, payload, actor=operator)
    return FindingRead.model_validate(finding)


@router.post("/findings/{finding_id}/status", response_model=FindingRead)
def transition_finding_status(
    finding_id: UUID,
    payload: FindingStatusUpdate,
    operator: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[FindingService, Depends(_get_finding_service)],
) -> FindingRead:
    """Transition finding status (accepted_risk requires admin and rationale)."""
    finding = service.update_status(finding_id, payload, actor=operator)
    return FindingRead.model_validate(finding)


@router.post(
    "/findings/{finding_id}/evidence",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
)
def create_finding_evidence(
    finding_id: UUID,
    payload: EvidenceCreate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[EvidenceService, Depends(_get_evidence_service)],
) -> EvidenceRead:
    """Attach sanitized synthetic evidence metadata to a finding."""
    item = service.create_evidence(finding_id, payload, actor=operator)
    return EvidenceRead.model_validate(item)


@router.patch("/evidence/{evidence_id}", response_model=EvidenceRead)
def update_finding_evidence(
    evidence_id: UUID,
    payload: EvidenceUpdate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[EvidenceService, Depends(_get_evidence_service)],
) -> EvidenceRead:
    """Update synthetic evidence metadata."""
    item = service.update_evidence(evidence_id, payload, actor=operator)
    return EvidenceRead.model_validate(item)


@router.delete("/evidence/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_finding_evidence(
    evidence_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[EvidenceService, Depends(_get_evidence_service)],
) -> Response:
    """Delete a synthetic evidence metadata record."""
    service.delete_evidence(evidence_id, actor=operator)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/risk-summary", response_model=RiskSummaryRead)
def get_risk_summary(
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[FindingService, Depends(_get_finding_service)],
    target_id: UUID | None = None,
    assessment_id: UUID | None = None,
) -> RiskSummaryRead:
    """Return aggregated synthetic risk metrics across assessments or targets."""
    return service.get_risk_summary(target_id=target_id, assessment_id=assessment_id)
