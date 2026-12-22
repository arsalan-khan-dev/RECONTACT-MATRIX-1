"""Persistence queries for local OpenAPI inventory."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.synthetic_inventory import (
    ApiOperation,
    ApiOperationMethod,
    OpenApiImportBatch,
)


class OpenApiRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_import_batch(
        self, batch_id: UUID, workspace_id: UUID | None = None
    ) -> OpenApiImportBatch | None:
        if workspace_id is None:
            return None
        return self.db.scalar(
            select(OpenApiImportBatch).where(
                OpenApiImportBatch.id == batch_id,
                OpenApiImportBatch.workspace_id == workspace_id,
            )
        )

    def get_operation_by_id(
        self, operation_id: UUID, workspace_id: UUID | None = None
    ) -> ApiOperation | None:
        if workspace_id is None:
            return None
        return self.db.scalar(
            select(ApiOperation).where(
                ApiOperation.id == operation_id,
                ApiOperation.workspace_id == workspace_id,
            )
        )

    def get_operation(
        self,
        *,
        asset_id: UUID,
        workspace_id: UUID | None = None,
        method: ApiOperationMethod,
        path: str,
    ) -> ApiOperation | None:
        if workspace_id is None:
            return None
        return self.db.scalar(
            select(ApiOperation).where(
                ApiOperation.asset_id == asset_id,
                ApiOperation.workspace_id == workspace_id,
                ApiOperation.method == method,
                ApiOperation.path == path,
            )
        )

    def list_operations(
        self,
        asset_id: UUID,
        *,
        workspace_id: UUID | None = None,
        method: ApiOperationMethod | None,
        limit: int,
        offset: int,
    ) -> tuple[list[ApiOperation], int]:
        if workspace_id is None:
            return [], 0
        filters = [
            ApiOperation.asset_id == asset_id,
            ApiOperation.workspace_id == workspace_id,
        ]
        if method is not None:
            filters.append(ApiOperation.method == method)
        total = int(
            self.db.scalar(select(func.count()).select_from(ApiOperation).where(*filters)) or 0
        )
        rows = list(
            self.db.scalars(
                select(ApiOperation)
                .where(*filters)
                .order_by(ApiOperation.path, ApiOperation.method)
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return rows, total

    def create_import_batch(self, batch: OpenApiImportBatch) -> OpenApiImportBatch:
        self.db.add(batch)
        self.db.flush()
        return batch

    def create_operation(self, operation: ApiOperation) -> ApiOperation:
        self.db.add(operation)
        self.db.flush()
        return operation
