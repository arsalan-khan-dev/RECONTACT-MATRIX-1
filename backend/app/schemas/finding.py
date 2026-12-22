"""Pydantic v2 schemas for synthetic Findings and Risk Summary aggregation."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.core.sanitization import sanitize_string
from app.models.finding import FindingOrigin, FindingSeverity, FindingStatus, RiskPriority
from app.schemas.evidence import EvidenceRead


class FindingCreate(BaseModel):
    """Request schema for creating a synthetic finding on an eligible assessment."""

    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    severity: FindingSeverity
    risk_priority: RiskPriority = RiskPriority.P3
    risk_score: Decimal | None = Field(default=None, ge=Decimal("0.0"), le=Decimal("10.0"))
    affected_component: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=5, max_length=4000)
    remediation_guidance: str = Field(min_length=5, max_length=4000)

    @field_validator("title", "category", "affected_component")
    @classmethod
    def sanitize_text(cls, value: str, info: ValidationInfo) -> str:
        """Trim and sanitize all user-provided finding labels and references."""
        max_lengths = {"title": 200, "category": 100, "affected_component": 255}
        max_length = max_lengths[info.field_name]
        cleaned = sanitize_string(value.strip(), max_length=max_length)
        if not cleaned:
            raise ValueError("Field must not be blank.")
        if len(cleaned) > max_length:
            raise ValueError("Field is too long.")
        return cleaned

    @field_validator("description", "remediation_guidance")
    @classmethod
    def sanitize_prose(cls, value: str) -> str:
        """Sanitize synthetic description and remediation text."""
        cleaned = sanitize_string(value.strip(), max_length=4000)
        if len(cleaned) < 5 or len(cleaned) > 4000:
            raise ValueError("Field must be between 5 and 4000 characters.")
        return cleaned


class FindingUpdate(BaseModel):
    """Partial update schema for synthetic finding metadata (severity change is admin-only)."""

    title: str | None = Field(default=None, min_length=3, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    severity: FindingSeverity | None = None
    risk_priority: RiskPriority | None = None
    risk_score: Decimal | None = Field(default=None, ge=Decimal("0.0"), le=Decimal("10.0"))
    affected_component: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=5, max_length=4000)
    remediation_guidance: str | None = Field(default=None, min_length=5, max_length=4000)

    @field_validator("title", "category", "affected_component")
    @classmethod
    def sanitize_optional_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        """Trim and sanitize optional finding labels and references."""
        if value is None:
            return None
        lengths = {
            "title": (3, 200),
            "category": (2, 100),
            "affected_component": (1, 255),
        }
        min_length, max_length = lengths[info.field_name]
        cleaned = sanitize_string(value.strip(), max_length=max_length)
        if not min_length <= len(cleaned) <= max_length:
            raise ValueError(f"Field must be between {min_length} and {max_length} characters.")
        return cleaned

    @field_validator("description", "remediation_guidance")
    @classmethod
    def sanitize_optional_prose(cls, value: str | None) -> str | None:
        """Sanitize optional prose fields."""
        if value is None:
            return None
        cleaned = sanitize_string(value.strip(), max_length=4000)
        if len(cleaned) < 5 or len(cleaned) > 4000:
            raise ValueError("Field must be between 5 and 4000 characters.")
        return cleaned

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self) -> "FindingUpdate":
        """Allow null only for risk_score, which is an explicitly nullable field."""
        for field_name in self.model_fields_set - {"risk_score"}:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class FindingStatusUpdate(BaseModel):
    """Status transition payload (accepted_risk requires admin + rationale)."""

    status: FindingStatus
    risk_rationale: str | None = Field(default=None, max_length=2000)

    @field_validator("risk_rationale")
    @classmethod
    def sanitize_rationale(cls, value: str | None) -> str | None:
        """Sanitize optional risk rationale."""
        if value is None:
            return None
        cleaned = sanitize_string(value.strip(), max_length=2000)
        if len(cleaned) > 2000:
            raise ValueError("risk_rationale must not exceed 2000 characters.")
        return cleaned


class FindingRead(BaseModel):
    """Finding representation including explicit provenance."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    target_id: UUID
    title: str
    category: str
    severity: FindingSeverity
    status: FindingStatus
    risk_priority: RiskPriority
    risk_score: Decimal | None
    origin: FindingOrigin = FindingOrigin.SYNTHETIC_FIXTURE
    execution_mode: str = "synthetic"
    source_profile_id: str | None = None
    source_fixture_id: str | None = None
    source_fixture_version: str | None = None
    check_id: str | None = None
    check_version: str | None = None
    affected_url: str | None = None
    observed_at: datetime | None = None
    affected_component: str
    description: str
    remediation_guidance: str
    risk_rationale: str | None
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    created_by: UUID
    updated_by: UUID | None
    created_at: datetime
    updated_at: datetime


class FindingDetailRead(FindingRead):
    """Finding detail enriched with metadata-only evidence items."""

    evidence_items: list[EvidenceRead] = Field(default_factory=list)


class PaginatedFindingsResponse(BaseModel):
    """Paginated synthetic findings response."""

    items: list[FindingRead]
    total: int
    limit: int
    offset: int


class RiskSummaryRead(BaseModel):
    """Database-aggregated synthetic risk summary."""

    target_id: UUID | None = None
    assessment_id: UUID | None = None
    total_findings: int
    total_evidence: int
    accepted_risk_count: int
    by_severity: dict[str, int]
    by_status: dict[str, int]
    by_priority: dict[str, int]
