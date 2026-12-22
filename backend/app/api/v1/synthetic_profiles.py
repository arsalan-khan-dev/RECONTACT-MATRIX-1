"""Read-only synthetic profile catalog and fixture-only assessment application."""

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
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.synthetic_profiles import (
    SyntheticAssessmentProfile,
    SyntheticProfileApplyRead,
    SyntheticProfileApplyRequest,
    SyntheticProfileCatalogRead,
)
from app.services.audit_service import AuditService
from app.services.synthetic_profile_catalog import get_profile
from app.services.synthetic_profile_service import SyntheticProfileService

router = APIRouter(tags=["synthetic-assessment-profiles"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _get_profile_service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> SyntheticProfileService:
    return SyntheticProfileService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


@router.get("/synthetic-profiles", response_model=SyntheticProfileCatalogRead)
def list_synthetic_profiles(
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SyntheticProfileService, Depends(_get_profile_service)],
) -> SyntheticProfileCatalogRead:
    """List built-in data-only assessment profiles and synthetic finding fixtures."""
    return service.list_profiles()


@router.get("/synthetic-profiles/{profile_id}", response_model=SyntheticAssessmentProfile)
def get_synthetic_profile(
    profile_id: str,
    _user: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
) -> SyntheticAssessmentProfile:
    """Return one immutable built-in profile."""
    profile = get_profile(profile_id)
    if profile is None:
        raise NotFoundError("Synthetic assessment profile not found.")
    return profile


@router.post(
    "/assessments/{assessment_id}/synthetic-profiles/apply",
    response_model=SyntheticProfileApplyRead,
    status_code=status.HTTP_201_CREATED,
)
def apply_synthetic_profile(
    assessment_id: UUID,
    payload: SyntheticProfileApplyRequest,
    operator: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SyntheticProfileService, Depends(_get_profile_service)],
    response: Response,
) -> SyntheticProfileApplyRead:
    """Add synthetic fixture records; this operation never contacts the target."""
    result = service.apply_profile(assessment_id, payload, actor=operator)
    response.status_code = (
        status.HTTP_201_CREATED if result.created_count else status.HTTP_200_OK
    )
    return result
