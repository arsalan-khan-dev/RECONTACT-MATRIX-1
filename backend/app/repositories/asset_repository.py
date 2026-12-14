"""Persistence queries for synthetic asset inventory."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.synthetic_inventory import (
    AssetImportBatch,
    DiscoveredAsset,
    InventoryAssetKind,
)


class AssetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(
        self, asset_id: UUID, workspace_id: UUID | None = None
    ) -> DiscoveredAsset | None:
        if workspace_id is None:
            return None
        return self.db.scalar(
            select(DiscoveredAsset).where(
                DiscoveredAsset.id == asset_id,
                DiscoveredAsset.workspace_id == workspace_id,
            )
        )

    def get_import_batch(
        self, batch_id: UUID, workspace_id: UUID | None = None
    ) -> AssetImportBatch | None:
        if workspace_id is None:
            return None
        return self.db.scalar(
            select(AssetImportBatch).where(
                AssetImportBatch.id == batch_id,
                AssetImportBatch.workspace_id == workspace_id,
            )
        )

    def get_by_source_record(
        self,
        *,
        target_id: UUID,
        workspace_id: UUID | None = None,
        source_name: str,
        source_record_id: str,
    ) -> DiscoveredAsset | None:
        if workspace_id is None:
            return None
        return self.db.scalar(
            select(DiscoveredAsset).where(
                DiscoveredAsset.target_id == target_id,
                DiscoveredAsset.workspace_id == workspace_id,
                DiscoveredAsset.source_name == source_name,
                DiscoveredAsset.source_record_id == source_record_id,
            )
        )

    def list_for_target(
        self,
        target_id: UUID,
        *,
        workspace_id: UUID | None = None,
        asset_kind: InventoryAssetKind | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[DiscoveredAsset], int]:
        if workspace_id is None:
            return [], 0
        filters = [
            DiscoveredAsset.target_id == target_id,
            DiscoveredAsset.workspace_id == workspace_id,
        ]
        if asset_kind is not None:
            filters.append(DiscoveredAsset.asset_kind == asset_kind)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    DiscoveredAsset.name.ilike(pattern),
                    DiscoveredAsset.source_name.ilike(pattern),
                )
            )
        total = int(
            self.db.scalar(select(func.count()).select_from(DiscoveredAsset).where(*filters)) or 0
        )
        rows = list(
            self.db.scalars(
                select(DiscoveredAsset)
                .where(*filters)
                .order_by(DiscoveredAsset.created_at.desc(), DiscoveredAsset.id)
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return rows, total

    def create_import_batch(self, batch: AssetImportBatch) -> AssetImportBatch:
        self.db.add(batch)
        self.db.flush()
        return batch

    def create_asset(self, asset: DiscoveredAsset) -> DiscoveredAsset:
        self.db.add(asset)
        self.db.flush()
        return asset
