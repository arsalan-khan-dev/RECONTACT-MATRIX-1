"""Synthetic-only asset and local OpenAPI inventory endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_audit_service, require_roles
from app.db.session import get_db
from app.models.synthetic_inventory import ApiOperationMethod, InventoryAssetKind
from app.models.user import User, UserRole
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
from app.services.synthetic_inventory_service import SyntheticInventoryService

router = APIRouter(tags=["synthetic-inventory"])

_READ_ROLES = (UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)
_WRITE_ROLES = (UserRole.ADMIN, UserRole.ANALYST)


def _service(
    db: Annotated[Session, Depends(get_db)],
    audit_service: Annotated[AuditService, Depends(get_audit_service)],
) -> SyntheticInventoryService:
    return SyntheticInventoryService(db=db, audit_service=audit_service)


@router.get(
    "/targets/{target_id}/assets",
    response_model=PaginatedAssetsResponse,
)
def list_assets(
    target_id: UUID,
    _actor: Annotated[User, Depends(require_roles(*_READ_ROLES))],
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
    actor: Annotated[User, Depends(require_roles(*_WRITE_ROLES))],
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
    _actor: Annotated[User, Depends(require_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> DiscoveredAssetRead:
    return DiscoveredAssetRead.model_validate(service.get_asset_for_target(target_id, asset_id))


@router.get(
    "/asset-import-batches/{batch_id}",
    response_model=AssetImportBatchRead,
)
def get_asset_import_batch(
    batch_id: UUID,
    _actor: Annotated[User, Depends(require_roles(*_READ_ROLES))],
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
    actor: Annotated[User, Depends(require_roles(*_WRITE_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> OpenApiImportBatchRead:
    return OpenApiImportBatchRead.model_validate(service.import_openapi(asset_id, payload, actor))


@router.get(
    "/openapi-import-batches/{batch_id}",
    response_model=OpenApiImportBatchRead,
)
def get_openapi_import_batch(
    batch_id: UUID,
    _actor: Annotated[User, Depends(require_roles(*_READ_ROLES))],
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
    _actor: Annotated[User, Depends(require_roles(*_READ_ROLES))],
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
    _actor: Annotated[User, Depends(require_roles(*_READ_ROLES))],
    service: Annotated[SyntheticInventoryService, Depends(_service)],
) -> ApiOperationRead:
    operation = service.get_operation(operation_id)
    return ApiOperationRead.model_validate(operation)
