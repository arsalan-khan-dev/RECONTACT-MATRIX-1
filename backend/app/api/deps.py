"""FastAPI dependency injection helpers for auth, RBAC, DB, audit, and settings."""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.db.session import get_db
from app.models.audit_log import AuditOutcome
from app.models.user import User, UserRole
from app.models.workspace import Workspace, WorkspaceStatus
from app.repositories.workspace_repository import WorkspaceRepository
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_audit_service(db: Annotated[Session, Depends(get_db)]) -> AuditService:
    """Construct an AuditService bound to the current request DB session."""
    return AuditService(db=db)


def get_auth_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    audit_service: Annotated[AuditService, Depends(get_audit_service)],
) -> AuthService:
    """Construct an AuthService bound to the current request DB session."""
    return AuthService(db=db, settings=settings, audit_service=audit_service)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    """Resolve and return the currently authenticated active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Bearer authentication token is required.")
    return auth_service.resolve_user_from_token(credentials.credentials)


class ActiveWorkspaceContext:
    def __init__(self, workspace: Workspace, membership_role: UserRole) -> None:
        self.workspace = workspace
        self.workspace_id = workspace.id
        self.membership_role = membership_role


def get_active_workspace(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    x_workspace_id: Annotated[str | None, Header(alias="X-Workspace-ID")] = None,
) -> ActiveWorkspaceContext:
    """Resolve and authorize the active workspace independently for every request."""
    if not x_workspace_id:
        raise AuthorizationError("X-Workspace-ID is required.")
    try:
        workspace_id = UUID(x_workspace_id)
    except ValueError as exc:
        raise AuthorizationError("Invalid workspace identifier.") from exc

    workspace = db.get(Workspace, workspace_id)
    if workspace is None or workspace.status != WorkspaceStatus.ACTIVE:
        raise AuthorizationError("Workspace is unavailable.")

    membership = WorkspaceRepository(db).get_membership(
        workspace_id=workspace_id,
        user_id=current_user.id,
    )
    if membership is None:
        raise AuthorizationError("You are not an active member of this workspace.")
    return ActiveWorkspaceContext(workspace=workspace, membership_role=membership.role)


def get_workspace_audit_service(
    db: Annotated[Session, Depends(get_db)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> AuditService:
    """Construct an audit service whose records belong to the authorized workspace."""
    return AuditService(db=db, workspace_id=workspace.workspace_id)


def require_workspace_roles(
    *allowed_roles: UserRole,
) -> Callable[[Request, User, ActiveWorkspaceContext, AuditService], User]:
    """Require a workspace membership role; platform role alone is insufficient."""

    def _guard(
        request: Request,
        current_user: Annotated[User, Depends(get_current_user)],
        workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
        audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    ) -> User:
        if workspace.membership_role not in allowed_roles:
            audit_service.record_event(
                event_type="auth.workspace_access_denied",
                resource_type="workspace",
                resource_id=str(workspace.workspace_id),
                action=request.method,
                outcome=AuditOutcome.DENIED,
                actor=current_user,
                workspace_id=workspace.workspace_id,
                metadata={
                    "workspace_id": str(workspace.workspace_id),
                    "required_roles": [role.value for role in allowed_roles],
                    "actual_role": workspace.membership_role.value,
                },
                strict=True,
            )
            raise AuthorizationError("You do not have permission in this workspace.")
        return current_user

    return _guard


def require_roles(*allowed_roles: UserRole) -> Callable[[Request, User, AuditService], User]:
    """Dependency factory enforcing role-based authorization with denial auditing."""

    def _role_guard(
        request: Request,
        current_user: Annotated[User, Depends(get_current_user)],
        audit_service: Annotated[AuditService, Depends(get_audit_service)],
    ) -> User:
        if current_user.role not in allowed_roles:
            audit_service.record_event(
                event_type="auth.access_denied",
                resource_type="route",
                resource_id=request.url.path[:64],
                action=request.method,
                outcome=AuditOutcome.DENIED,
                actor=current_user,
                metadata={
                    "path": request.url.path,
                    "required_roles": [role.value for role in allowed_roles],
                    "actual_role": current_user.role.value,
                },
                strict=True,
            )
            raise AuthorizationError("You do not have permission to perform this action.")
        return current_user

    return _role_guard
