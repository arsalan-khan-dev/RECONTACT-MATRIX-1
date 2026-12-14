"""Persistence queries for local GraphQL/WebSocket inventory batches."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.protocol_inventory import ProtocolInventoryImport


class ProtocolInventoryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, record: ProtocolInventoryImport) -> ProtocolInventoryImport:
        self.db.add(record)
        self.db.flush()
        return record

    def list_for_asset(
        self,
        asset_id: UUID,
        *,
        workspace_id: UUID | None = None,
        limit: int,
        offset: int,
    ) -> tuple[list[ProtocolInventoryImport], int]:
        if workspace_id is None:
            return [], 0
        total = int(
            self.db.scalar(
                select(func.count())
                .select_from(ProtocolInventoryImport)
                .where(
                    ProtocolInventoryImport.asset_id == asset_id,
                    ProtocolInventoryImport.workspace_id == workspace_id,
                )
            )
            or 0
        )
        rows = list(
            self.db.scalars(
                select(ProtocolInventoryImport)
                .where(
                    ProtocolInventoryImport.asset_id == asset_id,
                    ProtocolInventoryImport.workspace_id == workspace_id,
                )
                .order_by(ProtocolInventoryImport.created_at.desc(), ProtocolInventoryImport.id)
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return rows, total
