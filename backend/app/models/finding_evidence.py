"""Metadata-only FindingEvidence ORM model with explicit record origin."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.finding import Finding
    from app.models.user import User


class EvidenceType(StrEnum):
    """Classification of synthetic or sanitized evidence metadata."""

    SYNTHETIC_OBSERVATION = "synthetic_observation"
    CONFIGURATION_NOTE = "configuration_note"
    HEADER_SNAPSHOT = "header_snapshot"
    SCHEMA_REFERENCE = "schema_reference"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class FindingEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Inert synthetic evidence metadata record linked to a Finding."""

    __tablename__ = "finding_evidence"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint("finding_id", "evidence_reference", name="uq_finding_evidence_ref"),
        CheckConstraint(
            "origin IN ('synthetic_fixture', 'authorized_import')",
            name="origin_allowed",
        ),
        CheckConstraint(
            "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
            "'authorized_config', 'authorized_live')",
            name="evidence_execution_mode_allowed",
        ),
    )

    finding_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    evidence_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_type: Mapped[EvidenceType] = mapped_column(
        Enum(EvidenceType, name="evidence_type", values_callable=_enum_values),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    provenance: Mapped[str] = mapped_column(String(80), nullable=False)
    origin: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="synthetic_fixture",
        server_default="synthetic_fixture",
    )
    execution_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="synthetic", server_default="synthetic"
    )
    check_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    check_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    affected_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    integrity_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    finding: Mapped["Finding"] = relationship("Finding", back_populates="evidence_items")
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
