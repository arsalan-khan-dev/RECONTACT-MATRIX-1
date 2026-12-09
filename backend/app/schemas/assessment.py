"""Pydantic v2 schemas for Assessment record-management and lifecycle APIs."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.sanitization import sanitize_string
from app.models.assessment import AssessmentStatus, AssessmentType
from app.schemas.scope_policy import ScopePolicySummary


class AssessmentCreate(BaseModel):
    """Request schema for creating a draft assessment record."""

    target_id: UUID
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    assessment_type: AssessmentType
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank names."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Assessment name must be at least 2 characters.")
        return cleaned


class AssessmentUpdate(BaseModel):
    """Partial update schema valid only while assessment is in draft status."""

    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    assessment_type: AssessmentType | None = None
    notes: str | None = Field(default=None, max_length=4000)
    expected_updated_at: datetime | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        """Trim optional assessment name."""
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Assessment name must be at least 2 characters.")
        return cleaned


class AssessmentReviewRequest(BaseModel):
    """Admin-only review decision for a pending_approval assessment."""

    decision: Literal["approve", "reject"]
    review_note: str = Field(min_length=10, max_length=1000)
    expected_updated_at: datetime | None = None

    @field_validator("review_note")
    @classmethod
    def strip_note(cls, value: str) -> str:
        """Trim and sanitize review rationale."""
        cleaned = sanitize_string(value.strip(), max_length=1000)
        if len(cleaned) < 10:
            raise ValueError("review_note must contain at least 10 characters.")
        return cleaned


class AssessmentCancelRequest(BaseModel):
    """Cancellation payload with optional operator rationale."""

    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        """Trim optional cancellation reason."""
        return value.strip() if value is not None else None


class AssessmentRead(BaseModel):
    """Standard assessment representation (record-management metadata only)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    target_id: UUID
    scope_policy_id: UUID
    name: str
    description: str | None
    assessment_type: AssessmentType
    status: AssessmentStatus
    notes: str | None
    approved_by: UUID | None
    approved_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    cancellation_reason: str | None
    created_by: UUID
    updated_by: UUID | None
    created_at: datetime
    updated_at: datetime
    submitted_by: UUID | None = None
    submitted_at: datetime | None = None
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None


class AssessmentDetailRead(AssessmentRead):
    """Assessment detail enriched with target name and pinned scope policy summary."""

    target_name: str
    pinned_scope_policy: ScopePolicySummary


class PaginatedAssessmentsResponse(BaseModel):
    """Paginated assessment list response."""

    items: list[AssessmentRead]
    total: int
    limit: int
    offset: int


class AssessmentSummaryRead(BaseModel):
    """Aggregated synthetic finding and evidence counts for an assessment."""

    assessment_id: UUID
    status: AssessmentStatus
    total_findings: int
    total_evidence: int
    by_severity: dict[str, int]
    by_status: dict[str, int]
