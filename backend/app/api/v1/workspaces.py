"""Workspace and membership APIs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.db.session import get_db
from app.models.audit_log import AuditOutcome
from app.models.user import User, UserRole
from app.models.workspace import Workspace, WorkspaceMembership
from app.repositories.workspace_repository import WorkspaceRepository
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceMembershipRead,
    WorkspaceMembershipWrite,
    WorkspaceRead,
)
from app.services.audit_service import AuditService

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceRead])
def list_workspaces(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[WorkspaceRead]:
    repo = WorkspaceRepository(db)
    result: list[WorkspaceRead] = []
    for workspace in repo.list_for_user(current_user.id):
        membership = repo.get_membership(
            workspace_id=workspace.id,
            user_id=current_user.id,
        )
        payload = WorkspaceRead.model_validate(workspace).model_dump()
        payload["membership_role"] = membership.role if membership is not None else None
        result.append(WorkspaceRead.model_validate(payload))
    return result


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    current_user: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> WorkspaceRead:
    repo = WorkspaceRepository(db)
    existing = db.execute(
        select(Workspace).where(Workspace.slug == payload.slug)
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("A workspace with this slug already exists.")
    workspace = repo.create_workspace(
        name=payload.name,
        slug=payload.slug,
        created_by=current_user.id,
    )
    AuditService(db, workspace_id=workspace.id).record_event(
        event_type="workspace.created",
        resource_type="workspace",
        resource_id=str(workspace.id),
        action="create",
        outcome=AuditOutcome.SUCCESS,
        actor=current_user,
        metadata={"slug": workspace.slug},
        strict=True,
    )
    db.commit()
    db.refresh(workspace)
    return WorkspaceRead.model_validate(workspace)


@router.get("/{workspace_id}/memberships", response_model=list[WorkspaceMembershipRead])
def list_memberships(
    workspace_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[WorkspaceMembershipRead]:
    repo = WorkspaceRepository(db)
    membership = repo.get_membership(workspace_id=workspace_id, user_id=current_user.id)
    if membership is None or membership.role not in (UserRole.ADMIN,):
        raise AuthorizationError("Workspace membership management requires workspace admin role.")
    rows = db.execute(
        select(WorkspaceMembership).where(
            WorkspaceMembership.workspace_id == workspace_id
        )
    ).scalars().all()
    return [WorkspaceMembershipRead.model_validate(row) for row in rows]


@router.put("/{workspace_id}/memberships", response_model=WorkspaceMembershipRead)
def set_membership(
    workspace_id: UUID,
    payload: WorkspaceMembershipWrite,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> WorkspaceMembershipRead:
    repo = WorkspaceRepository(db)
    membership = repo.get_membership(workspace_id=workspace_id, user_id=current_user.id)
    if membership is None or membership.role != UserRole.ADMIN:
        raise AuthorizationError("Workspace membership management requires workspace admin role.")
    if repo.get_by_id(workspace_id) is None:
        raise NotFoundError("Workspace not found.")
    row = repo.set_membership(
        workspace_id=workspace_id,
        user_id=payload.user_id,
        role=payload.role,
    )
    AuditService(db, workspace_id=workspace_id).record_event(
        event_type="workspace.membership.set",
        resource_type="workspace_membership",
        resource_id=str(row.id),
        action="set",
        outcome=AuditOutcome.SUCCESS,
        actor=current_user,
        metadata={"user_id": str(row.user_id), "role": row.role.value},
        strict=True,
    )
    db.commit()
    db.refresh(row)
    return WorkspaceMembershipRead.model_validate(row)


@router.delete("/{workspace_id}/memberships/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_membership(
    workspace_id: UUID,
    user_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    repo = WorkspaceRepository(db)
    membership = repo.get_membership(workspace_id=workspace_id, user_id=current_user.id)
    if membership is None or membership.role != UserRole.ADMIN:
        raise AuthorizationError("Workspace membership management requires workspace admin role.")
    target = repo.get_membership(workspace_id=workspace_id, user_id=user_id)
    if target is None:
        raise NotFoundError("Workspace membership not found.")
    repo.remove_membership(membership=target, removed_by=current_user.id)
    AuditService(db, workspace_id=workspace_id).record_event(
        event_type="workspace.membership.removed",
        resource_type="workspace_membership",
        resource_id=str(target.id),
        action="remove",
        outcome=AuditOutcome.SUCCESS,
        actor=current_user,
        metadata={"user_id": str(target.user_id)},
        strict=True,
    )
    db.commit()
