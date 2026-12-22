"""Local-fixture GraphQL and WebSocket inventory endpoints."""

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
from app.schemas.protocol_inventory import (
    PaginatedProtocolInventoryResponse,
    ProtocolFixtureImport,
    ProtocolInventoryImportRead,
)
from app.services.audit_service import AuditService
from app.services.protocol_inventory_service import ProtocolInventoryService

router = APIRouter(tags=["protocol-inventory"])
_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> ProtocolInventoryService:
    return ProtocolInventoryService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


@router.post(
    "/assets/{asset_id}/protocol-fixture-imports",
    response_model=ProtocolInventoryImportRead,
    status_code=status.HTTP_201_CREATED,
)
def import_protocol_fixture(
    asset_id: UUID,
    payload: ProtocolFixtureImport,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[ProtocolInventoryService, Depends(_service)],
) -> ProtocolInventoryImportRead:
    return ProtocolInventoryImportRead.model_validate(
        service.import_fixture(asset_id, payload, actor)
    )


@router.get(
    "/targets/{target_id}/assets/{asset_id}/protocol-inventory-imports",
    response_model=PaginatedProtocolInventoryResponse,
)
def list_protocol_imports(
    target_id: UUID,
    asset_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[ProtocolInventoryService, Depends(_service)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedProtocolInventoryResponse:
    return service.list_for_asset(target_id, asset_id, limit=limit, offset=offset)
