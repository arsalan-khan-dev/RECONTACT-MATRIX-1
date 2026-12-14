"""Phase 4 provenance and advisory APIs; all workflows are record-only."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import (
    ActiveWorkspaceContext,
    get_active_workspace,
    get_workspace_audit_service,
    require_workspace_roles,
)
from app.db.session import get_db
from app.models.security_intelligence import ReviewItemStatus
from app.models.user import User, UserRole
from app.schemas.security_intelligence import (
    AuthorizationCreate,
    AuthorizationRead,
    AuthorizationReview,
    AuthorizationRevoke,
    FindingImportBatchRead,
    FindingImportCreate,
    FindingScoreCreate,
    FindingScoreRead,
    FindingSourceRead,
    GeminiAssessmentSummaryRead,
    IntelligenceRunRead,
    PaginatedReviewItemsResponse,
    ReviewItemCreate,
    ReviewItemDecision,
    ReviewItemRead,
)
from app.services.audit_service import AuditService
from app.services.security_intelligence_service import SecurityIntelligenceService

router = APIRouter(tags=["security-intelligence"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _service(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> SecurityIntelligenceService:
    return SecurityIntelligenceService(
        db=db,
        audit_service=audit_service,
        local_advisory_enabled=request.app.state.settings.APP_ENV != "production",
        gemini_service=request.app.state.gemini_service,
        workspace_id=workspace.workspace_id,
    )


@router.post(
    "/assessments/{assessment_id}/authorizations",
    response_model=AuthorizationRead,
    status_code=status.HTTP_201_CREATED,
)
def create_authorization(
    assessment_id: UUID,
    payload: AuthorizationCreate,
    actor: Annotated[User, Depends(require_workspace_roles(UserRole.ANALYST))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> AuthorizationRead:
    """Create a pending authorization record; ownership needs independent admin review."""
    return AuthorizationRead.model_validate(
        service.create_authorization(assessment_id, payload, actor)
    )


@router.get(
    "/assessments/{assessment_id}/authorizations",
    response_model=list[AuthorizationRead],
)
def list_authorizations(
    assessment_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> list[AuthorizationRead]:
    return [
        AuthorizationRead.model_validate(row) for row in service.list_authorizations(assessment_id)
    ]


@router.post("/authorizations/{authorization_id}/review", response_model=AuthorizationRead)
def review_authorization(
    authorization_id: UUID,
    payload: AuthorizationReview,
    actor: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> AuthorizationRead:
    return AuthorizationRead.model_validate(
        service.review_authorization(authorization_id, payload, actor)
    )


@router.post("/authorizations/{authorization_id}/revoke", response_model=AuthorizationRead)
def revoke_authorization(
    authorization_id: UUID,
    payload: AuthorizationRevoke,
    actor: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> AuthorizationRead:
    return AuthorizationRead.model_validate(
        service.revoke_authorization(authorization_id, payload, actor)
    )


@router.post(
    "/finding-import-batches",
    response_model=FindingImportBatchRead,
    status_code=status.HTTP_201_CREATED,
)
def import_findings(
    payload: FindingImportCreate,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> FindingImportBatchRead:
    return FindingImportBatchRead.model_validate(service.import_findings(payload, actor))


@router.get("/finding-import-batches/{batch_id}", response_model=FindingImportBatchRead)
def get_import_batch(
    batch_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> FindingImportBatchRead:
    return FindingImportBatchRead.model_validate(service.get_import_batch(batch_id))


@router.get("/findings/{finding_id}/sources", response_model=list[FindingSourceRead])
def list_finding_sources(
    finding_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> list[FindingSourceRead]:
    return [FindingSourceRead.model_validate(row) for row in service.list_sources(finding_id)]


@router.get("/findings/{finding_id}/scores", response_model=list[FindingScoreRead])
def list_finding_scores(
    finding_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> list[FindingScoreRead]:
    return [FindingScoreRead.model_validate(row) for row in service.list_scores(finding_id)]


@router.post(
    "/findings/{finding_id}/scores",
    response_model=FindingScoreRead,
    status_code=status.HTTP_201_CREATED,
)
def create_finding_score(
    finding_id: UUID,
    payload: FindingScoreCreate,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> FindingScoreRead:
    return FindingScoreRead.model_validate(service.create_score(finding_id, payload, actor))


@router.get(
    "/findings/{finding_id}/intelligence-runs",
    response_model=list[IntelligenceRunRead],
)
def list_intelligence_runs(
    finding_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> list[IntelligenceRunRead]:
    return [
        IntelligenceRunRead.model_validate(row)
        for row in service.list_intelligence_runs(finding_id)
    ]


@router.post(
    "/findings/{finding_id}/intelligence-runs",
    response_model=IntelligenceRunRead,
    status_code=status.HTTP_201_CREATED,
)
def create_intelligence_run(
    finding_id: UUID,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> IntelligenceRunRead:
    return IntelligenceRunRead.model_validate(service.create_intelligence_run(finding_id, actor))


@router.post(
    "/findings/{finding_id}/gemini-assistance",
    response_model=IntelligenceRunRead,
    status_code=status.HTTP_201_CREATED,
)
def create_gemini_assistance(
    finding_id: UUID,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> IntelligenceRunRead:
    return IntelligenceRunRead.model_validate(
        service.create_gemini_assistance(finding_id, actor)
    )


@router.post(
    "/assessments/{assessment_id}/gemini-summary",
    response_model=GeminiAssessmentSummaryRead,
)
def create_gemini_assessment_summary(
    assessment_id: UUID,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> GeminiAssessmentSummaryRead:
    return GeminiAssessmentSummaryRead.model_validate(
        service.create_gemini_assessment_summary(assessment_id, actor)
    )


@router.get("/intelligence-runs/{run_id}", response_model=IntelligenceRunRead)
def get_intelligence_run(
    run_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> IntelligenceRunRead:
    return IntelligenceRunRead.model_validate(service.get_intelligence_run(run_id))


@router.post(
    "/findings/{finding_id}/review-items",
    response_model=ReviewItemRead,
    status_code=status.HTTP_201_CREATED,
)
def create_review_item(
    finding_id: UUID,
    payload: ReviewItemCreate,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> ReviewItemRead:
    return ReviewItemRead.model_validate(service.create_review_item(finding_id, payload, actor))


@router.get("/review-items", response_model=PaginatedReviewItemsResponse)
def list_review_items(
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
    status_filter: Annotated[ReviewItemStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedReviewItemsResponse:
    rows, total = service.list_review_items(status_filter=status_filter, limit=limit, offset=offset)
    return PaginatedReviewItemsResponse(
        items=[ReviewItemRead.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/review-items/{item_id}", response_model=ReviewItemRead)
def get_review_item(
    item_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> ReviewItemRead:
    return ReviewItemRead.model_validate(service.get_review_item(item_id))


@router.post("/review-items/{item_id}/decision", response_model=ReviewItemRead)
def decide_review_item(
    item_id: UUID,
    payload: ReviewItemDecision,
    actor: Annotated[User, Depends(require_workspace_roles(UserRole.ADMIN))],
    service: Annotated[SecurityIntelligenceService, Depends(_service)],
) -> ReviewItemRead:
    return ReviewItemRead.model_validate(service.decide_review_item(item_id, payload, actor))
