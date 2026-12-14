"""Synthetic-only asset and OpenAPI inventory models."""

from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class InventoryOrigin(StrEnum):
    SYNTHETIC_FIXTURE = "synthetic_fixture"


class InventoryDocumentFormat(StrEnum):
    JSON = "json"
    YAML = "yaml"


class InventoryAssetKind(StrEnum):
    WEB_APPLICATION = "web_application"
    API = "api"
    SERVICE = "service"
    OTHER = "other"


class ApiOperationMethod(StrEnum):
    GET = "get"
    POST = "post"
    PUT = "put"
    PATCH = "patch"
    DELETE = "delete"
    OPTIONS = "options"
    HEAD = "head"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class AssetImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Provenance and bounded counts for one locally supplied asset fixture."""

    __tablename__ = "asset_import_batches"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint(
            "length(document_sha256) = 64",
            name="document_sha256_length",
        ),
        CheckConstraint("total_records BETWEEN 1 AND 100", name="record_count_bounds"),
        CheckConstraint(
            "created_count >= 0 AND linked_count >= 0 "
            "AND created_count + linked_count = total_records",
            name="record_result_counts",
        ),
    )

    target_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("targets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_name: Mapped[str] = mapped_column(String(80), nullable=False)
    document_format: Mapped[InventoryDocumentFormat] = mapped_column(
        Enum(
            InventoryDocumentFormat,
            name="inventory_document_format",
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    origin: Mapped[InventoryOrigin] = mapped_column(
        Enum(InventoryOrigin, name="inventory_origin", values_callable=_enum_values),
        nullable=False,
        default=InventoryOrigin.SYNTHETIC_FIXTURE,
    )
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    total_records: Mapped[int] = mapped_column(Integer, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    linked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class DiscoveredAsset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Synthetic asset metadata; locator and network interaction fields are omitted."""

    __tablename__ = "discovered_assets"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint(
            "target_id",
            "source_name",
            "source_record_id",
            name="uq_discovered_assets_source_record",
        ),
        CheckConstraint("length(fingerprint) = 64", name="fingerprint_length"),
    )

    target_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("targets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    import_batch_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("asset_import_batches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_name: Mapped[str] = mapped_column(String(80), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(120), nullable=False)
    origin: Mapped[InventoryOrigin] = mapped_column(
        Enum(InventoryOrigin, name="inventory_origin", values_callable=_enum_values),
        nullable=False,
        default=InventoryOrigin.SYNTHETIC_FIXTURE,
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    asset_kind: Mapped[InventoryAssetKind] = mapped_column(
        Enum(
            InventoryAssetKind,
            name="inventory_asset_kind",
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class OpenApiImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Provenance and counts for a supplied local OpenAPI JSON/YAML document."""

    __tablename__ = "openapi_import_batches"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint(
            "length(document_sha256) = 64",
            name="document_sha256_length",
        ),
        CheckConstraint("total_operations BETWEEN 1 AND 2000", name="operation_count_bounds"),
        CheckConstraint(
            "created_count >= 0 AND linked_count >= 0 "
            "AND created_count + linked_count = total_operations",
            name="operation_result_counts",
        ),
    )

    asset_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("discovered_assets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_name: Mapped[str] = mapped_column(String(80), nullable=False)
    document_format: Mapped[InventoryDocumentFormat] = mapped_column(
        Enum(
            InventoryDocumentFormat,
            name="inventory_document_format",
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    origin: Mapped[InventoryOrigin] = mapped_column(
        Enum(InventoryOrigin, name="inventory_origin", values_callable=_enum_values),
        nullable=False,
        default=InventoryOrigin.SYNTHETIC_FIXTURE,
    )
    spec_version: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    total_operations: Mapped[int] = mapped_column(Integer, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    linked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class ApiOperation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Path/method and minimal parameter metadata parsed from a local OpenAPI fixture."""

    __tablename__ = "api_operations"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint("asset_id", "method", "path", name="uq_api_operations_asset_method_path"),
        CheckConstraint("length(fingerprint) = 64", name="fingerprint_length"),
        CheckConstraint("path LIKE '/%'", name="path_must_be_absolute"),
    )

    asset_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("discovered_assets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    import_batch_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("openapi_import_batches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    method: Mapped[ApiOperationMethod] = mapped_column(
        Enum(
            ApiOperationMethod,
            name="api_operation_method",
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    path: Mapped[str] = mapped_column(String(500), nullable=False)
    operation_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    deprecated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parameters: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    request_schemas: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    response_schemas: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    security_declared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auth_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    security_requirements: Mapped[list[list[str]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    security_schemes: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    documented_auth_responses: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
