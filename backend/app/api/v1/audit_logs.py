"""Read-only audit log retrieval API v1 route."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    require_workspace_roles,
)
from app.db.session import get_db
from app.models.audit_log import AuditOutcome
from app.models.user import User, UserRole
from app.repositories.audit_log_repository import AuditLogRepository
from app.schemas.audit_log import AuditLogRead, PaginatedAuditLogsResponse

router = APIRouter(prefix="/audit-logs", tags=["audit-logs"])


@router.get("", response_model=PaginatedAuditLogsResponse)
def list_audit_logs(
    _operator: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN, UserRole.ANALYST))],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    db: Annotated[Session, Depends(get_db)],
    event_type: Annotated[str | None, Query(max_length=80)] = None,
    resource_type: Annotated[str | None, Query(max_length=50)] = None,
    outcome: AuditOutcome | None = None,
    actor_id: UUID | None = None,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedAuditLogsResponse:
    """Retrieve sanitized, append-only audit events (admin and analyst only)."""
    items, total = AuditLogRepository(db).list_events(
        workspace_id=workspace.workspace_id,
        event_type=event_type,
        resource_type=resource_type,
        outcome=outcome,
        actor_id=actor_id,
        from_ts=from_ts,
        to_ts=to_ts,
        limit=limit,
        offset=offset,
    )
    return PaginatedAuditLogsResponse(
        items=[AuditLogRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )
