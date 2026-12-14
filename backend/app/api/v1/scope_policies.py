"""Versioned ScopePolicy management API v1 routes."""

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
from app.models.user import User, UserRole
from app.schemas.scope_policy import (
    ScopePolicyCreate,
    ScopePolicyDisableRequest,
    ScopePolicyRead,
    ScopePolicyReviewRequest,
    ScopePolicyRevokeRequest,
    ScopePolicyUpdate,
)
from app.services.audit_service import AuditService
from app.services.scope_policy_service import ScopePolicyService

router = APIRouter(tags=["scope-policies"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _get_scope_policy_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> ScopePolicyService:
    return ScopePolicyService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


@router.get("/targets/{target_id}/scope-policies", response_model=list[ScopePolicyRead])
def list_target_scope_policies(
    target_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[ScopePolicyService, Depends(_get_scope_policy_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ScopePolicyRead]:
    """List scope policy versions for a registered target."""
    policies = service.list_policies_for_target(target_id, limit=limit, offset=offset)
    return [ScopePolicyRead.model_validate(item) for item in policies]


@router.post(
    "/targets/{target_id}/scope-policies",
    response_model=ScopePolicyRead,
    status_code=status.HTTP_201_CREATED,
)
def create_scope_policy_draft(
    target_id: UUID,
    payload: ScopePolicyCreate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[ScopePolicyService, Depends(_get_scope_policy_service)],
) -> ScopePolicyRead:
    """Create a new pending_review/draft scope policy version."""
    policy = service.create_draft(target_id, payload, actor=operator)
    return ScopePolicyRead.model_validate(policy)


@router.get("/scope-policies/{policy_id}", response_model=ScopePolicyRead)
def get_scope_policy(
    policy_id: UUID,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[ScopePolicyService, Depends(_get_scope_policy_service)],
) -> ScopePolicyRead:
    """Retrieve a specific scope policy version."""
    return ScopePolicyRead.model_validate(service.get_policy(policy_id))


@router.patch("/scope-policies/{policy_id}", response_model=ScopePolicyRead)
def update_scope_policy_draft(
    policy_id: UUID,
    payload: ScopePolicyUpdate,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[ScopePolicyService, Depends(_get_scope_policy_service)],
) -> ScopePolicyRead:
    """Update a draft scope policy while pending review."""
    policy = service.update_draft(policy_id, payload, actor=operator)
    return ScopePolicyRead.model_validate(policy)


@router.post("/scope-policies/{policy_id}/review", response_model=ScopePolicyRead)
def review_scope_policy(
    policy_id: UUID,
    payload: ScopePolicyReviewRequest,
    admin: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[ScopePolicyService, Depends(_get_scope_policy_service)],
) -> ScopePolicyRead:
    """Admin-only review to approve (and optionally activate) or reject a draft."""
    policy = service.review_policy(policy_id, payload, admin=admin)
    return ScopePolicyRead.model_validate(policy)


@router.post("/scope-policies/{policy_id}/revoke", response_model=ScopePolicyRead)
def revoke_scope_policy(
    policy_id: UUID,
    payload: ScopePolicyRevokeRequest,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[ScopePolicyService, Depends(_get_scope_policy_service)],
) -> ScopePolicyRead:
    """Immediately revoke authorization and disable the scope policy."""
    policy = service.revoke_policy(policy_id, reason=payload.reason, actor=operator)
    return ScopePolicyRead.model_validate(policy)


@router.post("/scope-policies/{policy_id}/disable", response_model=ScopePolicyRead)
def disable_scope_policy(
    policy_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[ScopePolicyService, Depends(_get_scope_policy_service)],
    payload: ScopePolicyDisableRequest | None = None,
) -> ScopePolicyRead:
    """Disable an active scope policy."""
    policy = service.disable_policy(
        policy_id, actor=operator, reason=payload.reason if payload else None
    )
    return ScopePolicyRead.model_validate(policy)
