"""Contracts for built-in synthetic assessment profiles and finding fixtures."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.assessment import AssessmentType
from app.models.finding import FindingOrigin, FindingSeverity, RiskPriority
from app.schemas.finding import FindingRead


class SyntheticFindingFixture(BaseModel):
    """Immutable, data-only finding template from the synthetic profile catalog."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    fixture_id: str = Field(min_length=3, max_length=100)
    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    severity: FindingSeverity
    risk_priority: RiskPriority
    risk_score: float | None = Field(default=None, ge=0, le=10)
    affected_component: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=5, max_length=4000)
    remediation_guidance: str = Field(min_length=5, max_length=4000)
    origin: Literal[FindingOrigin.SYNTHETIC_FIXTURE] = FindingOrigin.SYNTHETIC_FIXTURE


class SyntheticAssessmentProfile(BaseModel):
    """Built-in profile containing synthetic finding fixtures only."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_id: str = Field(min_length=3, max_length=100)
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(min_length=5, max_length=1000)
    version: str = Field(min_length=1, max_length=40)
    compatible_assessment_types: tuple[AssessmentType, ...]
    execution_mode: Literal["fixture_only"] = "fixture_only"
    fixtures: tuple[SyntheticFindingFixture, ...] = Field(min_length=1, max_length=20)


class SyntheticProfileCatalogRead(BaseModel):
    """Versioned list of built-in synthetic profiles."""

    catalog_version: str
    profiles: list[SyntheticAssessmentProfile]


class SyntheticProfileApplyRequest(BaseModel):
    """Select a built-in profile and optionally a subset of its fixture IDs."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str = Field(min_length=3, max_length=100)
    fixture_ids: list[str] | None = Field(default=None, min_length=1, max_length=20)

    @field_validator("fixture_ids")
    @classmethod
    def reject_duplicate_fixture_ids(cls, values: list[str] | None) -> list[str] | None:
        if values is not None and len(values) != len(set(values)):
            raise ValueError("fixture_ids must not contain duplicates.")
        return values


class SyntheticProfileApplyRead(BaseModel):
    """Result of adding fixture records to an assessment, including provenance."""

    assessment_id: UUID
    profile_id: str
    profile_version: str
    fixture_count: int
    created_count: int
    findings: list[FindingRead]
