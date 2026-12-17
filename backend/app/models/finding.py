"""Finding ORM model with synthetic and authorized-import provenance."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.assessment import Assessment
    from app.models.finding_evidence import FindingEvidence
    from app.models.target import Target
    from app.models.user import User


class FindingSeverity(StrEnum):
    """Standardized 5-level vulnerability severity classification."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingStatus(StrEnum):
    """Triage and remediation lifecycle status for synthetic findings."""

    OPEN = "open"
    TRIAGED = "triaged"
    REMEDIATED = "remediated"
    FALSE_POSITIVE = "false_positive"
    ACCEPTED_RISK = "accepted_risk"


class RiskPriority(StrEnum):
    """Operational prioritization tier."""

    P1 = "p1"
    P2 = "p2"
    P3 = "p3"
    P4 = "p4"


class FindingOrigin(StrEnum):
    """Provenance class for a finding record."""

    SYNTHETIC_FIXTURE = "synthetic_fixture"
    AUTHORIZED_IMPORT = "authorized_import"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class Finding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Synthetic finding record associated with an assessment and target."""

    __tablename__ = "findings"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 0.0 AND risk_score <= 10.0)",
            name="risk_score_bounds",
        ),
        CheckConstraint(
            "(source_profile_id IS NULL AND source_fixture_id IS NULL "
            "AND source_fixture_version IS NULL) OR "
            "(source_profile_id IS NOT NULL AND source_fixture_id IS NOT NULL "
            "AND source_fixture_version IS NOT NULL)",
            name="fixture_provenance_complete",
        ),
        UniqueConstraint(
            "assessment_id",
            "source_profile_id",
            "source_fixture_id",
            name="uq_findings_assessment_profile_fixture",
        ),
        CheckConstraint(
            "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
            "'authorized_config', 'authorized_live')",
            name="finding_execution_mode_allowed",
        ),
    )

    assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("targets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity, name="finding_severity", values_callable=_enum_values),
        nullable=False,
        index=True,
    )
    status: Mapped[FindingStatus] = mapped_column(
        Enum(FindingStatus, name="finding_status", values_callable=_enum_values),
        nullable=False,
        default=FindingStatus.OPEN,
        index=True,
    )
    risk_priority: Mapped[RiskPriority] = mapped_column(
        Enum(RiskPriority, name="risk_priority", values_callable=_enum_values),
        nullable=False,
        default=RiskPriority.P3,
    )
    risk_score: Mapped[Decimal | None] = mapped_column(Numeric(3, 1), nullable=True)
    origin: Mapped[FindingOrigin] = mapped_column(
        Enum(FindingOrigin, name="finding_origin", values_callable=_enum_values),
        nullable=False,
        default=FindingOrigin.SYNTHETIC_FIXTURE,
        server_default=FindingOrigin.SYNTHETIC_FIXTURE.value,
        index=True,
    )
    execution_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="synthetic", server_default="synthetic"
    )
    source_profile_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_fixture_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_fixture_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    check_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    check_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    affected_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    affected_component: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    remediation_guidance: Mapped[str] = mapped_column(Text, nullable=False)
    risk_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)

    reviewed_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    assessment: Mapped["Assessment"] = relationship("Assessment", back_populates="findings")
    target: Mapped["Target"] = relationship("Target", foreign_keys=[target_id])
    evidence_items: Mapped[list["FindingEvidence"]] = relationship(
        "FindingEvidence",
        back_populates="finding",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[reviewed_by])
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])
    updater: Mapped["User | None"] = relationship("User", foreign_keys=[updated_by])
