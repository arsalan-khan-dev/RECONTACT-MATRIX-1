"""Administrator-only routes for writing and auditing target credentials."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_workspace_audit_service,
    require_workspace_roles,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.target_credential import TargetCredentialStatusRead, TargetCredentialWrite
from app.services.audit_service import AuditService
from app.services.target_credential_vault import TargetCredentialVault

router = APIRouter(prefix="/targets/{target_id}/credentials", tags=["target credentials"])


def _get_vault(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> TargetCredentialVault:
    return TargetCredentialVault(
        db=db,
        audit_service=audit_service,
        settings=settings,
        workspace_id=workspace.workspace_id,
    )


@router.get("", response_model=TargetCredentialStatusRead)
def get_target_credential_status(
    target_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    vault: Annotated[TargetCredentialVault, Depends(_get_vault)],
) -> TargetCredentialStatusRead:
    """Return whether credentials are configured, never their contents."""
    return vault.get_status(target_id, actor=operator)


@router.put("", response_model=TargetCredentialStatusRead)
def put_target_credentials(
    target_id: UUID,
    payload: TargetCredentialWrite,
    operator: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    vault: Annotated[TargetCredentialVault, Depends(_get_vault)],
) -> TargetCredentialStatusRead:
    """Encrypt or replace target credentials without echoing submitted secrets."""
    return vault.set_credentials(target_id, payload, actor=operator)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_target_credentials(
    target_id: UUID,
    operator: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    vault: Annotated[TargetCredentialVault, Depends(_get_vault)],
) -> Response:
    """Remove a target's encrypted credential record."""
    vault.delete_credentials(target_id, actor=operator)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
