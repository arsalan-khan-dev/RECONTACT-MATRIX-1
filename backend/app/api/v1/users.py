"""Admin-only user listing endpoint for verifying RBAC and admin audit trails."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_audit_service, require_roles
from app.db.session import get_db
from app.models.audit_log import AuditOutcome
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserRead
from app.services.audit_service import AuditService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead])
def list_users(
    admin: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_audit_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[UserRead]:
    """List platform users (restricted to admin role)."""
    users = UserRepository(db).list_users(limit=limit, offset=offset)
    audit_service.record_event(
        event_type="admin.users_listed",
        resource_type="user",
        action="list",
        outcome=AuditOutcome.SUCCESS,
        actor=admin,
        metadata={"limit": limit, "offset": offset, "returned_count": len(users)},
    )
    return [UserRead.model_validate(user) for user in users]
