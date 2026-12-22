"""Immutable Phase 5 assessment snapshots and comparison models."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ComparisonFindingClass(StrEnum):
    NEW = "new"
    PERSISTENT = "persistent"
    REMEDIATED = "remediated"
    ACCEPTED_RISK = "accepted_risk"
    FALSE_POSITIVE = "false_positive"
    SEVERITY_CHANGED = "severity_changed"
    RISK_SCORE_CHANGED = "risk_score_changed"
    CVSS_CHANGED = "cvss_changed"
    ORIGIN_CHANGED = "origin_changed"
    UNMATCHED = "unmatched"


class AssessmentSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assessment_snapshots"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        UniqueConstraint(
            "assessment_id", "snapshot_version", name="uq_assessment_snapshot_version"
        ),
        CheckConstraint("snapshot_version >= 1", name="snapshot_version_positive"),
        CheckConstraint("length(source_hash) = 64", name="snapshot_source_hash_length"),
    )

    assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    snapshot_version: Mapped[int] = mapped_column(Integer, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    assessment_status: Mapped[str] = mapped_column(String(32), nullable=False)
    assessment_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("targets.id", ondelete="RESTRICT"), nullable=False
    )
    scope_policy_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("scope_policies.id", ondelete="RESTRICT"), nullable=False
    )
    scope_policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    aggregate_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    timeline_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class AssessmentFindingSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assessment_finding_snapshots"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint(
            "origin IN ('synthetic_fixture', 'authorized_import', 'unknown', 'legacy')",
            name="finding_snapshot_origin_allowed",
        ),
        CheckConstraint(
            "execution_mode IN ('synthetic', 'controlled_local', 'authorized_architecture', "
            "'authorized_config', 'authorized_live')",
            name="finding_snapshot_execution_mode_allowed",
        ),
        CheckConstraint("length(fingerprint) = 64", name="finding_snapshot_fingerprint_length"),
    )

    assessment_snapshot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_snapshots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    finding_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("findings.id", ondelete="SET NULL"), nullable=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    affected_component: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_priority: Mapped[str] = mapped_column(String(8), nullable=False)
    risk_score: Mapped[float | None] = mapped_column(nullable=True)
    origin: Mapped[str] = mapped_column(String(32), nullable=False)
    execution_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="synthetic", server_default="synthetic"
    )
    check_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    check_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    affected_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cvss_vector: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cvss_score: Mapped[float | None] = mapped_column(nullable=True)
    cvss_severity: Mapped[str | None] = mapped_column(String(16), nullable=True)
    cvss_version: Mapped[str | None] = mapped_column(String(8), nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)
    confidence_basis: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    remediation_guidance: Mapped[str] = mapped_column(String(4000), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AssessmentComparison(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assessment_comparisons"
    workspace_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    __table_args__ = (
        CheckConstraint("length(result_hash) = 64", name="comparison_result_hash_length"),
    )

    baseline_assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False
    )
    current_assessment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False
    )
    baseline_snapshot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    current_snapshot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("assessment_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    result_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    calculated_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
