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

    def get_import_batch(self, batch_id: UUID) -> OpenApiImportBatch | None:
        return self.db.get(OpenApiImportBatch, batch_id)

    def get_operation_by_id(self, operation_id: UUID) -> ApiOperation | None:
        return self.db.get(ApiOperation, operation_id)

    def get_operation(
        self,
        *,
        asset_id: UUID,
        method: ApiOperationMethod,
        path: str,
    ) -> ApiOperation | None:
        return self.db.scalar(
            select(ApiOperation).where(
                ApiOperation.asset_id == asset_id,
                ApiOperation.method == method,
                ApiOperation.path == path,
            )
        )

    def list_operations(
        self,
        asset_id: UUID,
        *,
        method: ApiOperationMethod | None,
        limit: int,
        offset: int,
    ) -> tuple[list[ApiOperation], int]:
        filters = [ApiOperation.asset_id == asset_id]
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
