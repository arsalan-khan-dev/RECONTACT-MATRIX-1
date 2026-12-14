"""Persisted, sanitized GraphQL/WebSocket inventory from local fixtures."""

from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.synthetic_inventory import InventoryDocumentFormat, InventoryOrigin


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class ProtocolInventoryImport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Local-only GraphQL/WebSocket fixture data and advisory validation output."""

    __tablename__ = "protocol_inventory_imports"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint("length(document_sha256) = 64", name="document_sha256_length"),
        CheckConstraint("graphql_type_count BETWEEN 1 AND 200", name="graphql_type_count_bounds"),
        CheckConstraint(
            "graphql_field_count BETWEEN 0 AND 2000", name="graphql_field_count_bounds"
        ),
        CheckConstraint(
            "websocket_endpoint_count BETWEEN 0 AND 100", name="websocket_count_bounds"
        ),
        CheckConstraint("jsonb_typeof(graphql_types) = 'array'", name="graphql_types_array"),
        CheckConstraint(
            "jsonb_typeof(websocket_endpoints) = 'array'", name="websocket_endpoints_array"
        ),
        CheckConstraint(
            "jsonb_typeof(validation_findings) = 'array'", name="validation_findings_array"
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
        Enum(
            InventoryOrigin,
            name="inventory_origin",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=InventoryOrigin.SYNTHETIC_FIXTURE,
    )
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    graphql_type_count: Mapped[int] = mapped_column(Integer, nullable=False)
    graphql_field_count: Mapped[int] = mapped_column(Integer, nullable=False)
    websocket_endpoint_count: Mapped[int] = mapped_column(Integer, nullable=False)
    graphql_types: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    websocket_endpoints: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    validation_findings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
