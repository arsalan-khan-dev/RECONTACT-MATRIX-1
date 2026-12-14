"""Record-only service for local GraphQL and WebSocket fixture inventory."""

import hashlib
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.models.audit_log import AuditOutcome
from app.models.protocol_inventory import ProtocolInventoryImport
from app.models.synthetic_inventory import InventoryOrigin
from app.models.target import Target
from app.models.user import User
from app.repositories.asset_repository import AssetRepository
from app.repositories.protocol_inventory_repository import ProtocolInventoryRepository
from app.schemas.protocol_inventory import (
    PaginatedProtocolInventoryResponse,
    ProtocolFixtureImport,
)
from app.services.audit_service import AuditService
from app.services.inventory_parsers import InvalidInventoryDocument
from app.services.protocol_inventory_parsers import parse_protocol_fixture


class ProtocolInventoryService:
    """Imports bounded fixture text without reading local paths or contacting endpoints."""

    def __init__(
        self,
        db: Session,
        audit_service: AuditService | None = None,
        workspace_id: UUID | None = None,
    ) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.assets = AssetRepository(db)
        self.protocols = ProtocolInventoryRepository(db)
        self.audit = audit_service or AuditService(db)

    def import_fixture(
        self,
        asset_id: UUID,
        payload: ProtocolFixtureImport,
        actor: User,
    ) -> ProtocolInventoryImport:
        if self.workspace_id is None:
            raise NotFoundError("Asset not found.")
        asset = self.assets.get_by_id(asset_id, workspace_id=self.workspace_id)
        if asset is None:
            raise NotFoundError("Asset not found.")
        target_filters = (
            [
                Target.id == asset.target_id,
                Target.workspace_id == self.workspace_id,
            ]
            if asset.target_id is not None
            else []
        )
        if not target_filters or self.db.scalar(select(Target).where(*target_filters)) is None:
            raise NotFoundError("Asset not found.")
        if asset.asset_kind.value not in ("api", "web_application"):
            raise AppError(
                "Protocol fixtures can only be linked to API or web assets.",
                code="asset_kind_not_supported",
                status_code=409,
            )
        try:
            types, endpoints, findings, field_count = parse_protocol_fixture(
                payload.document,
                payload.document_format,
            )
        except InvalidInventoryDocument as exc:
            raise AppError(
                "Protocol fixture is malformed or outside the supported local schema.",
                code="invalid_protocol_fixture",
                status_code=422,
            ) from exc

        record = self.protocols.create(
            ProtocolInventoryImport(
                workspace_id=self.workspace_id,
                asset_id=asset_id,
                source_name=payload.source_name,
                document_format=payload.document_format,
                origin=InventoryOrigin.SYNTHETIC_FIXTURE,
                document_sha256=hashlib.sha256(payload.document.encode("utf-8")).hexdigest(),
                graphql_type_count=len(types),
                graphql_field_count=field_count,
                websocket_endpoint_count=len(endpoints),
                graphql_types=types,
                websocket_endpoints=endpoints,
                validation_findings=findings,
                submitted_by=actor.id,
            )
        )
        self.audit.record_event(
            event_type="protocol_inventory.imported",
            resource_type="protocol_inventory_import",
            resource_id=str(record.id),
            action="import",
            outcome=AuditOutcome.SUCCESS,
            actor=actor,
            metadata={
                "asset_id": str(asset_id),
                "source_name": payload.source_name,
                "document_format": payload.document_format.value,
                "origin": InventoryOrigin.SYNTHETIC_FIXTURE.value,
                "graphql_type_count": len(types),
                "graphql_field_count": field_count,
                "websocket_endpoint_count": len(endpoints),
                "validation_finding_count": len(findings),
            },
            strict=True,
        )
        self.db.refresh(record)
        return record

    def list_for_asset(
        self,
        target_id: UUID,
        asset_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> PaginatedProtocolInventoryResponse:
        if self.workspace_id is None:
            raise NotFoundError("Target not found.")
        target_filters = [
            Target.id == target_id,
            Target.workspace_id == self.workspace_id,
        ]
        if self.db.scalar(select(Target).where(*target_filters)) is None:
            raise NotFoundError("Target not found.")
        asset = self.assets.get_by_id(asset_id, workspace_id=self.workspace_id)
        if asset is None or asset.target_id != target_id:
            raise NotFoundError("Asset not found for this target.")
        rows, total = self.protocols.list_for_asset(
            asset_id,
            workspace_id=self.workspace_id,
            limit=limit,
            offset=offset,
        )
        return PaginatedProtocolInventoryResponse(
            items=rows,
            total=total,
            limit=limit,
            offset=offset,
        )
