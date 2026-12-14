"""Synthetic-only asset and local OpenAPI inventory endpoints."""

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
from app.models.finding import FindingSeverity, RiskPriority
from app.models.finding_evidence import EvidenceType
from app.models.synthetic_inventory import ApiOperationMethod, InventoryAssetKind
from app.models.user import User, UserRole
from app.schemas.evidence import EvidenceCreate
from app.schemas.finding import FindingCreate
from app.schemas.rest_assessment import RestAssessmentRead, RestAssessmentRequest
from app.schemas.synthetic_inventory import (
    ApiOperationRead,
    AssetFixtureImport,
    AssetImportBatchRead,
    DiscoveredAssetRead,
    OpenApiFixtureImport,
    OpenApiImportBatchRead,
    PaginatedApiOperationsResponse,
    PaginatedAssetsResponse,
)
from app.services.audit_service import AuditService
from app.services.evidence_service import EvidenceService
from app.services.finding_service import FindingService
from app.services.rest_assessment_service import assess_rest_fixture
from app.services.synthetic_inventory_service import SyntheticInventoryService

router = APIRouter(tags=["synthetic-inventory"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


@router.post("/rest-api-assessment/fixture", response_model=RestAssessmentRead)
def run_rest_fixture_assessment(
    payload: RestAssessmentRequest,
    _workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
) -> RestAssessmentRead:
    """Run a deterministic assessment over OpenAPI and caller-supplied response fixtures."""
    result = assess_rest_fixture(
        openapi_document=payload.openapi_document,
        document_format=payload.document_format,
        fixture=payload.fixture,
    )
    persisted_ids: list[UUID] = []
    if payload.assessment_id is not None:
        finding_service = FindingService(
            db,
            audit_service=audit_service,
            workspace_id=_workspace.workspace_id,
        )
        evidence_service = EvidenceService(
            db,
            audit_service=audit_service,
            workspace_id=_workspace.workspace_id,
        )
        for finding in result["findings"]:
            severity = {
                "info": FindingSeverity.INFO,
                "low": FindingSeverity.LOW,
                "medium": FindingSeverity.MEDIUM,
            }[finding["severity"]]
            priority = {
                "info": RiskPriority.P4,
                "low": RiskPriority.P3,
                "medium": RiskPriority.P2,
            }[finding["severity"]]
            created = finding_service.create_finding(
                payload.assessment_id,
                FindingCreate(
                    title=finding["title"],
                    category="rest_api",
                    severity=severity,
                    risk_priority=priority,
                    risk_score=None,
                    affected_component=finding["component"],
                    description=(
                        "Static fixture assessment finding; runtime behavior is unverified."
                    ),
                    remediation_guidance=(
                        "Review the configuration in an authorized environment and "
                        "record observed behavior before remediation."
                    ),
                ),
                actor=actor,
            )
            persisted_ids.append(created.id)
            evidence_service.create_evidence(
                created.id,
                EvidenceCreate(
                    evidence_reference=finding["finding_id"],
                    evidence_type=EvidenceType.CONFIGURATION_NOTE,
                    description=(
                        f"Rule {finding['rule_id']} is evidenced by "
                        "static fixture metadata."
                    ),
                    provenance="synthetic_fixture",
                ),
                actor=actor,
            )
    response = dict(result)
    response["persisted_finding_ids"] = persisted_ids
    return RestAssessmentRead.model_validate(response)


def _service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_workspace_audit_service)],
    workspace: Annotated[ActiveWorkspaceContext, Depends(get_active_workspace)],
) -> SyntheticInventoryService:
    return SyntheticInventoryService(
        db=db,
        audit_service=audit_service,
        workspace_id=workspace.workspace_id,
    )


@router.get(
    "/targets/{target_id}/assets",
    response_model=PaginatedAssetsResponse,
)
def list_assets(
    target_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
    asset_kind: InventoryAssetKind | None = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedAssetsResponse:
    return service.list_assets(
        target_id,
        asset_kind=asset_kind,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/targets/{target_id}/asset-imports",
    response_model=AssetImportBatchRead,
    status_code=status.HTTP_201_CREATED,
)
def import_asset_fixture(
    target_id: UUID,
    payload: AssetFixtureImport,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> AssetImportBatchRead:
    return AssetImportBatchRead.model_validate(service.import_assets(target_id, payload, actor))


@router.get(
    "/targets/{target_id}/assets/{asset_id}",
    response_model=DiscoveredAssetRead,
)
def get_asset(
    target_id: UUID,
    asset_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> DiscoveredAssetRead:
    return DiscoveredAssetRead.model_validate(service.get_asset_for_target(target_id, asset_id))


@router.get(
    "/asset-import-batches/{batch_id}",
    response_model=AssetImportBatchRead,
)
def get_asset_import_batch(
    batch_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> AssetImportBatchRead:
    return AssetImportBatchRead.model_validate(service.get_asset_import_batch(batch_id))


@router.post(
    "/assets/{asset_id}/openapi-imports",
    response_model=OpenApiImportBatchRead,
    status_code=status.HTTP_201_CREATED,
)
def import_openapi_fixture(
    asset_id: UUID,
    payload: OpenApiFixtureImport,
    actor: Annotated[User, Depends(require_workspace_roles(*_WRITE_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> OpenApiImportBatchRead:
    return OpenApiImportBatchRead.model_validate(service.import_openapi(asset_id, payload, actor))


@router.get(
    "/openapi-import-batches/{batch_id}",
    response_model=OpenApiImportBatchRead,
)
def get_openapi_import_batch(
    batch_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> OpenApiImportBatchRead:
    return OpenApiImportBatchRead.model_validate(service.get_openapi_import_batch(batch_id))


@router.get(
    "/targets/{target_id}/assets/{asset_id}/api-operations",
    response_model=PaginatedApiOperationsResponse,
)
def list_api_operations(
    target_id: UUID,
    asset_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
    method: ApiOperationMethod | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedApiOperationsResponse:
    service.get_asset_for_target(target_id, asset_id)
    return service.list_api_operations(asset_id, method=method, limit=limit, offset=offset)


@router.get(
    "/api-operations/{operation_id}",
    response_model=ApiOperationRead,
)
def get_api_operation(
    operation_id: UUID,
    _actor: Annotated[User, Depends(require_workspace_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> ApiOperationRead:
    operation = service.get_operation(operation_id)
    return ApiOperationRead.model_validate(operation)
