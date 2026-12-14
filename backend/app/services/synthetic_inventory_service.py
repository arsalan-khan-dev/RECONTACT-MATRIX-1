"""Record-only workflows for caller-supplied synthetic asset and OpenAPI fixtures."""

import hashlib
import json
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.audit_log import AuditOutcome
from app.models.synthetic_inventory import (
    ApiOperation,
    ApiOperationMethod,
    AssetImportBatch,
    DiscoveredAsset,
    InventoryAssetKind,
    InventoryOrigin,
    OpenApiImportBatch,
)
from app.models.target import Target
from app.models.user import User
from app.repositories.asset_repository import AssetRepository
from app.repositories.openapi_repository import OpenApiRepository
from app.schemas.synthetic_inventory import (
    AssetFixtureDocument,
    AssetFixtureImport,
    AssetFixtureRecord,
    OpenApiFixtureImport,
    PaginatedApiOperationsResponse,
    PaginatedAssetsResponse,
)
from app.services.audit_service import AuditService
from app.services.inventory_parsers import (
    InvalidInventoryDocument,
    parse_asset_fixture,
    parse_openapi_fixture,
)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _asset_fingerprint(record: AssetFixtureRecord) -> str:
    data = record.model_dump(mode="json", exclude={"source_record_id"})
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256(encoded)


def _operation_fingerprint(operation: dict[str, object]) -> str:
    encoded = json.dumps(operation, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256(encoded)


class SyntheticInventoryService:
    """Imports bounded fixture text into local records; never reads paths or makes network calls."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.assets = AssetRepository(db)
        self.openapi = OpenApiRepository(db)
        self.audit = audit_service or AuditService(db)

    def _require_target(self, target_id: UUID) -> Target | None:
        if self.workspace_id is None:
            return None
        return self.db.scalar(
            select(Target).where(
                Target.id == target_id,
                Target.workspace_id == self.workspace_id,
            )
        )

    def _audit(
        self,
        *,
        event_type: str,
        resource_type: str,
        resource_id: str,
        action: str,
        outcome: AuditOutcome,
        actor: User,
        metadata: dict[str, object],
    ) -> None:
        self.audit.record_event(
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            outcome=outcome,
            actor=actor,
            metadata=metadata,
            strict=True,
        )

    @staticmethod
    def _parse_asset_payload(
        payload: AssetFixtureImport,
    ) -> tuple[AssetFixtureDocument, str]:
        try:
            fixture = parse_asset_fixture(payload.document, payload.document_format)
        except InvalidInventoryDocument as exc:
            raise AppError(
                "Asset fixture is malformed or outside the supported local schema.",
                code="invalid_inventory_fixture",
                status_code=422,
            ) from exc
        return fixture, _sha256(payload.document)

    def import_assets(
        self,
        target_id: UUID,
        payload: AssetFixtureImport,
        actor: User,
    ) -> AssetImportBatch:
        if self._require_target(target_id) is None:
            raise NotFoundError("Target not found.")
        fixture, document_sha256 = self._parse_asset_payload(payload)

        prepared: list[tuple[AssetFixtureRecord, str, DiscoveredAsset | None]] = []
        for record in fixture.assets:
            fingerprint = _asset_fingerprint(record)
            existing = self.assets.get_by_source_record(
                target_id=target_id,
                workspace_id=self.workspace_id,
                source_name=payload.source_name,
                source_record_id=record.source_record_id,
            )
            if existing is not None and existing.fingerprint != fingerprint:
                self._audit(
                    event_type="asset_import.conflict",
                    resource_type="target",
                    resource_id=str(target_id),
                    action="import",
                    outcome=AuditOutcome.DENIED,
                    actor=actor,
                    metadata={"reason": "source_record_changed"},
                )
                raise ConflictError(
                    "A source record ID was already imported with different asset metadata."
                )
            prepared.append((record, fingerprint, existing))

        created_count = sum(existing is None for _, _, existing in prepared)
        linked_count = len(prepared) - created_count
        batch = self.assets.create_import_batch(
            AssetImportBatch(
                workspace_id=self.workspace_id,
                target_id=target_id,
                source_name=payload.source_name,
                document_format=payload.document_format,
                origin=InventoryOrigin.SYNTHETIC_FIXTURE,
                document_sha256=document_sha256,
                total_records=len(prepared),
                created_count=created_count,
                linked_count=linked_count,
                submitted_by=actor.id,
            )
        )
        for record, fingerprint, existing in prepared:
            if existing is not None:
                continue
            self.assets.create_asset(
                DiscoveredAsset(
                    workspace_id=self.workspace_id,
                    target_id=target_id,
                    import_batch_id=batch.id,
                    source_name=payload.source_name,
                    source_record_id=record.source_record_id,
                    origin=InventoryOrigin.SYNTHETIC_FIXTURE,
                    fingerprint=fingerprint,
                    name=record.name,
                    asset_kind=record.asset_kind,
                    description=record.description,
                    created_by=actor.id,
                )
            )
        self.db.flush()
        self._audit(
            event_type="asset_import.completed",
            resource_type="asset_import_batch",
            resource_id=str(batch.id),
            action="import",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "target_id": str(target_id),
                "source_name": payload.source_name,
                "document_format": payload.document_format.value,
                "origin": InventoryOrigin.SYNTHETIC_FIXTURE.value,
                "total_records": batch.total_records,
                "created_count": batch.created_count,
                "linked_count": batch.linked_count,
            },
        )
        self.db.refresh(batch)
        return batch

    def list_assets(
        self,
        target_id: UUID,
        *,
        asset_kind: InventoryAssetKind | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> PaginatedAssetsResponse:
        if self._require_target(target_id) is None:
            raise NotFoundError("Target not found.")
        rows, total = self.assets.list_for_target(
            target_id,
            workspace_id=self.workspace_id,
            asset_kind=asset_kind,
            search=search,
            limit=limit,
            offset=offset,
        )
        return PaginatedAssetsResponse(
            items=rows,
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_asset(self, asset_id: UUID) -> DiscoveredAsset:
        asset = self.assets.get_by_id(asset_id, workspace_id=self.workspace_id)
        if asset is None:
            raise NotFoundError("Asset not found.")
        return asset

    def get_asset_for_target(self, target_id: UUID, asset_id: UUID) -> DiscoveredAsset:
        if self._require_target(target_id) is None:
            raise NotFoundError("Target not found.")
        asset = self.get_asset(asset_id)
        if asset.target_id != target_id:
            raise NotFoundError("Asset not found for this target.")
        return asset

    def get_asset_import_batch(self, batch_id: UUID) -> AssetImportBatch:
        batch = self.assets.get_import_batch(batch_id, workspace_id=self.workspace_id)
        if batch is None:
            raise NotFoundError("Asset import batch not found.")
        return batch

    def import_openapi(
        self,
        asset_id: UUID,
        payload: OpenApiFixtureImport,
        actor: User,
    ) -> OpenApiImportBatch:
        asset = self.get_asset(asset_id)
        if asset.asset_kind not in (
            InventoryAssetKind.API,
            InventoryAssetKind.WEB_APPLICATION,
        ):
            self._audit(
                event_type="openapi_import.denied",
                resource_type="asset",
                resource_id=str(asset.id),
                action="import",
                outcome=AuditOutcome.DENIED,
                actor=actor,
                metadata={"reason": "asset_kind_not_supported"},
            )
            raise ConflictError("OpenAPI documents can only be linked to API or web assets.")
        try:
            spec_version, title, operations = parse_openapi_fixture(
                payload.document,
                payload.document_format,
            )
        except InvalidInventoryDocument as exc:
            raise AppError(
                "OpenAPI fixture is malformed or outside the supported local schema.",
                code="invalid_openapi_fixture",
                status_code=422,
            ) from exc

        document_sha256 = _sha256(payload.document)
        prepared: list[tuple[dict[str, Any], str, ApiOperation | None]] = []
        for operation in operations:
            fingerprint = _operation_fingerprint(operation)
            existing = self.openapi.get_operation(
                asset_id=asset.id,
                workspace_id=self.workspace_id,
                method=operation["method"],
                path=str(operation["path"]),
            )
            if existing is not None and existing.fingerprint != fingerprint:
                self._audit(
                    event_type="openapi_import.conflict",
                    resource_type="asset",
                    resource_id=str(asset.id),
                    action="import",
                    outcome=AuditOutcome.DENIED,
                    actor=actor,
                    metadata={"reason": "operation_metadata_changed"},
                )
                raise ConflictError(
                    "An operation with this asset, method, and path already has different metadata."
                )
            prepared.append((operation, fingerprint, existing))

        created_count = sum(existing is None for _, _, existing in prepared)
        linked_count = len(prepared) - created_count
        batch = self.openapi.create_import_batch(
            OpenApiImportBatch(
                workspace_id=self.workspace_id,
                asset_id=asset.id,
                source_name=payload.source_name,
                document_format=payload.document_format,
                origin=InventoryOrigin.SYNTHETIC_FIXTURE,
                spec_version=spec_version,
                title=title,
                document_sha256=document_sha256,
                total_operations=len(prepared),
                created_count=created_count,
                linked_count=linked_count,
                submitted_by=actor.id,
            )
        )
        for operation, fingerprint, existing in prepared:
            if existing is not None:
                continue
            self.openapi.create_operation(
                ApiOperation(
                    workspace_id=self.workspace_id,
                    asset_id=asset.id,
                    import_batch_id=batch.id,
                    method=operation["method"],
                    path=str(operation["path"]),
                    operation_id=operation["operation_id"],
                    summary=operation["summary"],
                    deprecated=bool(operation["deprecated"]),
                    parameters=operation["parameters"],
                    request_schemas=operation["request_schemas"],
                    response_schemas=operation["response_schemas"],
                    security_declared=bool(operation["security_declared"]),
                    auth_required=bool(operation["auth_required"]),
                    security_requirements=operation["security_requirements"],
                    security_schemes=operation["security_schemes"],
                    documented_auth_responses=operation["documented_auth_responses"],
                    fingerprint=fingerprint,
                    created_by=actor.id,
                )
            )
        self.db.flush()
        self._audit(
            event_type="openapi_import.completed",
            resource_type="openapi_import_batch",
            resource_id=str(batch.id),
            action="import",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "asset_id": str(asset.id),
                "source_name": payload.source_name,
                "document_format": payload.document_format.value,
                "origin": InventoryOrigin.SYNTHETIC_FIXTURE.value,
                "spec_version": spec_version,
                "total_operations": batch.total_operations,
                "created_count": batch.created_count,
                "linked_count": batch.linked_count,
            },
        )
        self.db.refresh(batch)
        return batch

    def get_openapi_import_batch(self, batch_id: UUID) -> OpenApiImportBatch:
        batch = self.openapi.get_import_batch(batch_id, workspace_id=self.workspace_id)
        if batch is None:
            raise NotFoundError("OpenAPI import batch not found.")
        return batch

    def get_operation(self, operation_id: UUID) -> ApiOperation:
        operation = self.openapi.get_operation_by_id(
            operation_id, workspace_id=self.workspace_id
        )
        if operation is None:
            raise NotFoundError("API operation not found.")
        return operation

    def list_api_operations(
        self,
        asset_id: UUID,
        *,
        method: ApiOperationMethod | None,
        limit: int,
        offset: int,
    ) -> PaginatedApiOperationsResponse:
        self.get_asset(asset_id)
        rows, total = self.openapi.list_operations(
            asset_id,
            workspace_id=self.workspace_id,
            method=method,
            limit=limit,
            offset=offset,
        )
        return PaginatedApiOperationsResponse(
            items=rows,
            total=total,
            limit=limit,
            offset=offset,
        )
