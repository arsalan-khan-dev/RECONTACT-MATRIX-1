"""Phase 4 provenance, score, advisory, and record-only review models."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AuthorizationStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"


class OwnershipVerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class FindingImportOrigin(StrEnum):
    SYNTHETIC_FIXTURE = "synthetic_fixture"
    AUTHORIZED_IMPORT = "authorized_import"


class FindingConfidence(StrEnum):
    TENTATIVE = "tentative"
    FIRM = "firm"
    CONFIRMED = "confirmed"


class IntelligenceRunStatus(StrEnum):
    COMPLETED = "completed"


class ReviewRecommendationType(StrEnum):
    MANUAL_REVIEW = "manual_review"
    CONSIDER_REMEDIATION = "consider_remediation"
    COLLECT_SYNTHETIC_EVIDENCE = "collect_synthetic_evidence"


class ReviewItemStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    return [member.value for member in enum_cls]


class AssessmentAuthorization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Reviewed authorization reference associated with an assessment record."""

    __tablename__ = "assessment_authorizations"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint("valid_until > valid_from", name="valid_window"),
        CheckConstraint(
            "jsonb_typeof(authorized_hostnames) = 'array'",
            name="authorized_hostnames_array",
        ),
        CheckConstraint(
            "evidence_metadata IS NULL OR ("
            "jsonb_typeof(evidence_metadata) = 'object' "
            "AND evidence_metadata ? 'type' "
            "AND evidence_metadata->>'type' IN "
            "('authorization_letter', 'domain_control', 'contract', 'local_fixture_consent') "
            "AND (evidence_metadata - ARRAY['type', 'sha256']::text[]) = '{}'::jsonb "
            "AND (NOT (evidence_metadata ? 'sha256') OR ("
            "jsonb_typeof(evidence_metadata->'sha256') = 'string' "
            "AND evidence_metadata->>'sha256' ~ '^[A-Fa-f0-9]{64}$')))",
            name="evidence_metadata_object",
        ),
    )

    assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    authorization_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    authorized_hostnames: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    evidence_metadata: Mapped[dict[str, str] | None] = mapped_column(JSONB, nullable=True)
    authorized_party: Mapped[str] = mapped_column(String(200), nullable=False)
    purpose: Mapped[str] = mapped_column(String(500), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[AuthorizationStatus] = mapped_column(
        Enum(
            AuthorizationStatus,
            name="authorization_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=AuthorizationStatus.PENDING,
        index=True,
    )
    ownership_verification_status: Mapped[OwnershipVerificationStatus] = mapped_column(
        Enum(
            OwnershipVerificationStatus,
            name="ownership_verification_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=OwnershipVerificationStatus.PENDING,
        server_default=OwnershipVerificationStatus.PENDING.value,
        index=True,
    )
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class FindingImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Bounded structured finding import batch; raw payloads are not retained."""

    __tablename__ = "finding_import_batches"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    origin: Mapped[FindingImportOrigin] = mapped_column(
        Enum(FindingImportOrigin, name="finding_import_origin", values_callable=_enum_values),
        nullable=False,
    )
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    authorization_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_authorizations.id", ondelete="RESTRICT"),
    )
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    total_records: Mapped[int] = mapped_column(Integer, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    linked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FindingSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Source lineage and deterministic fingerprint for normalized findings."""

    __tablename__ = "finding_sources"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "source_name",
            "source_record_id",
            name="uq_finding_sources_source_record",
        ),
        CheckConstraint("normalization_version >= 1", name="normalization_version_positive"),
    )

    finding_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    batch_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("finding_import_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(120), nullable=False)
    origin: Mapped[FindingImportOrigin] = mapped_column(
        Enum(FindingImportOrigin, name="finding_import_origin", values_callable=_enum_values),
        nullable=False,
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    normalization_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class FindingScoreAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only server-calculated CVSS v3.1 and confidence record."""

    __tablename__ = "finding_score_assessments"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint("cvss_score >= 0 AND cvss_score <= 10", name="cvss_score_bounds"),
    )

    finding_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vector: Mapped[str] = mapped_column(String(100), nullable=False)
    cvss_version: Mapped[str] = mapped_column(String(8), nullable=False, default="3.1")
    cvss_score: Mapped[float] = mapped_column(nullable=False)
    cvss_severity: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[FindingConfidence] = mapped_column(
        Enum(FindingConfidence, name="finding_confidence", values_callable=_enum_values),
        nullable=False,
    )
    confidence_basis: Mapped[str] = mapped_column(String(1000), nullable=False)
    calculated_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    calculator_version: Mapped[str] = mapped_column(String(30), nullable=False, default="cvss31-v1")


class FindingIntelligenceRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Sanitized advisory-only analysis result; no raw prompt or external payload."""

    __tablename__ = "finding_intelligence_runs"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    finding_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[IntelligenceRunStatus] = mapped_column(
        Enum(IntelligenceRunStatus, name="intelligence_run_status", values_callable=_enum_values),
        nullable=False,
    )
    input_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_advisory: Mapped[bool] = mapped_column(nullable=False, default=True)


class FindingReviewItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Recommendation review record that has no execution or job relationship."""

    __tablename__ = "finding_review_items"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    finding_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    intelligence_run_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("finding_intelligence_runs.id", ondelete="SET NULL"),
    )
    recommendation_type: Mapped[ReviewRecommendationType] = mapped_column(
        Enum(
            ReviewRecommendationType,
            name="review_recommendation_type",
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[ReviewItemStatus] = mapped_column(
        Enum(ReviewItemStatus, name="review_item_status", values_callable=_enum_values),
        nullable=False,
        default=ReviewItemStatus.PENDING,
        index=True,
    )
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    decision_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
