"""Target registry and simulated scope evaluation API v1 routes."""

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
from app.models.target import TargetStatus, TargetType
from app.models.user import User, UserRole
from app.schemas.scope_governance import ScopeDecisionRead, ScopeEvaluationRequest
from app.schemas.target import (
    PaginatedTargetsResponse,
    TargetCreate,
    TargetDetailRead,
    TargetLifecycleNote,
    TargetRead,
    TargetUpdate,
)
from app.services.audit_service import AuditService
from app.services.scope_governance_service import ScopeGovernanceService
from app.services.target_service import TargetService

router = APIRouter(prefix="/targets", tags=["targets"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _get_target_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> TargetService:
    return TargetService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


def _get_governance_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> ScopeGovernanceService:
    return ScopeGovernanceService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


@router.get("", response_model=PaginatedTargetsResponse)
def list_targets(
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[TargetService, Depends(_get_target_service)],
    status_filter: Annotated[TargetStatus | None, Query(alias="status")] = None,
    target_type: TargetType | None = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedTargetsResponse:
    """List registered isolated laboratory targets."""
    return service.list_targets(
        status=status_filter,
        target_type=target_type,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TargetRead, status_code=status.HTTP_201_CREATED)
def create_target(
    payload: TargetCreate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[TargetService, Depends(_get_target_service)],
) -> TargetRead:
    """Register a new draft isolated lab target (metadata only)."""
    target = service.create_target(payload, actor=operator)
    return TargetRead.model_validate(target)


@router.get("/{target_id}", response_model=TargetDetailRead)
def get_target_detail(
    target_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[TargetService, Depends(_get_target_service)],
) -> TargetDetailRead:
    """Retrieve target metadata and its active scope policy summary."""
    return service.get_target_detail(target_id)


@router.patch("/{target_id}", response_model=TargetRead)
def update_target(
    target_id: UUID,
    payload: TargetUpdate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[TargetService, Depends(_get_target_service)],
) -> TargetRead:
    """Update target metadata fields."""
    target = service.update_target(target_id, payload, actor=operator)
    return TargetRead.model_validate(target)


@router.post("/{target_id}/activate", response_model=TargetRead)
def activate_target(
    target_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[TargetService, Depends(_get_target_service)],
    body: TargetLifecycleNote | None = None,
) -> TargetRead:
    """Activate a target after verifying explicit authorization confirmation."""
    target = service.activate_target(target_id, actor=operator, note=body.note if body else None)
    return TargetRead.model_validate(target)


@router.post("/{target_id}/deactivate", response_model=TargetRead)
def deactivate_target(
    target_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[TargetService, Depends(_get_target_service)],
    body: TargetLifecycleNote | None = None,
) -> TargetRead:
    """Deactivate an active target."""
    target = service.deactivate_target(target_id, actor=operator, note=body.note if body else None)
    return TargetRead.model_validate(target)


@router.post("/{target_id}/archive", response_model=TargetRead)
def archive_target(
    target_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[TargetService, Depends(_get_target_service)],
    body: TargetLifecycleNote | None = None,
) -> TargetRead:
    """Archive a draft or inactive target."""
    target = service.archive_target(target_id, actor=operator, note=body.note if body else None)
    return TargetRead.model_validate(target)


@router.post("/{target_id}/scope-evaluate", response_model=ScopeDecisionRead)
def evaluate_simulated_scope(
    target_id: UUID,
    payload: ScopeEvaluationRequest,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    governance: Annotated[ScopeGovernanceService, Depends(_get_governance_service)],
) -> ScopeDecisionRead:
    """Simulate internal scope governance evaluation (zero network requests)."""
    return governance.evaluate_simulated(target_id, payload, actor=operator)
