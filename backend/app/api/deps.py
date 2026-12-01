"""FastAPI dependency injection helpers for auth, RBAC, DB, audit, and settings."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.db.session import get_db
from app.models.audit_log import AuditOutcome
from app.models.user import User, UserRole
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
            )
            raise AuthorizationError("You do not have permission to perform this action.")
        return current_user

    return _role_guard
