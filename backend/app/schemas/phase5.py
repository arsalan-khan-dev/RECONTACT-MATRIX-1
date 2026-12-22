"""Pydantic contracts for Phase 5 dashboard, history, comparison, and reports."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.assessment import AssessmentStatus, AssessmentType
from app.models.finding import FindingOrigin, FindingSeverity, FindingStatus


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DashboardFilters(StrictSchema):
    date_from: datetime | None = None
    date_to: datetime | None = None
    target_id: UUID | None = None
    assessment_type: AssessmentType | None = None
    assessment_status: AssessmentStatus | None = None
    finding_status: FindingStatus | None = None
    finding_severity: FindingSeverity | None = None
    origin: FindingOrigin | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_range(self) -> "DashboardFilters":
        if self.date_from is not None and self.date_from.tzinfo is None:
            raise ValueError("date_from must include a timezone.")
        if self.date_to is not None and self.date_to.tzinfo is None:
            raise ValueError("date_to must include a timezone.")
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_to <= self.date_from
        ):
            raise ValueError("date_to must be later than date_from.")
        return self


class RemediationProgressRead(BaseModel):
    open: int
    triaged: int
    remediated: int
    false_positive: int
    accepted_risk: int
    remediation_rate: float


class DashboardSummaryRead(BaseModel):
    total_assessments: int
    assessment_status_distribution: dict[str, int]
    assessment_type_distribution: dict[str, int]
    total_findings: int
    finding_severity_distribution: dict[str, int]
    finding_status_distribution: dict[str, int]
    cvss_distribution: dict[str, int]
    confidence_distribution: dict[str, int]
    total_evidence: int
    accepted_risk_count: int
    remediation_progress: RemediationProgressRead


class TrendPointRead(BaseModel):
    period: str
    total_assessments: int
    total_findings: int
    remediated_findings: int


class DashboardTrendsRead(BaseModel):
    granularity: Literal["day", "week", "month"]
    items: list[TrendPointRead]


class RecentAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    assessment_type: str
    status: str
    target_id: UUID
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class RecentFindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    assessment_id: UUID
    title: str
    category: str
    severity: str
    status: str
    origin: str
    cvss_score: float | None = None
    confidence: str | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedRecentAssessments(BaseModel):
    items: list[RecentAssessmentRead]
    total: int
    limit: int
    offset: int


class PaginatedRecentFindings(BaseModel):
    items: list[RecentFindingRead]
    total: int
    limit: int
    offset: int


class SnapshotFindingRead(BaseModel):
    id: UUID
    finding_id: UUID | None
    fingerprint: str
    title: str
    category: str
    affected_component: str
    severity: str
    status: str
    risk_priority: str
    risk_score: float | None
    origin: str
    execution_mode: str
    cvss_vector: str | None
    cvss_score: float | None
    cvss_severity: str | None
    cvss_version: str | None
    confidence: str | None
    confidence_basis: str | None
    remediation_guidance: str
    captured_at: datetime


class AssessmentSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    snapshot_version: int
    captured_at: datetime
    assessment_status: str
    assessment_type: str
    target_id: UUID
    scope_policy_id: UUID
    scope_policy_version: int
    aggregate_payload: dict[str, object]
    timeline_payload: dict[str, object]
    source_hash: str
    created_by: UUID
    created_at: datetime


class AssessmentSnapshotDetailRead(AssessmentSnapshotRead):
    findings: list[SnapshotFindingRead] = Field(default_factory=list)


class AssessmentHistoryRead(BaseModel):
    id: UUID
    name: str
    assessment_type: str
    status: str
    target_id: UUID
    target_name: str
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    snapshot_count: int


class PaginatedAssessmentHistory(BaseModel):
    items: list[AssessmentHistoryRead]
    total: int
    limit: int
    offset: int


class AssessmentComparisonCreate(StrictSchema):
    baseline_assessment_id: UUID
    current_assessment_id: UUID
    baseline_snapshot_id: UUID | None = None
    current_snapshot_id: UUID | None = None
    allow_cross_target: bool = False
    persist: bool = False


class AssessmentComparisonRead(BaseModel):
    id: UUID | None = None
    baseline_assessment_id: UUID
    current_assessment_id: UUID
    baseline_snapshot_id: UUID
    current_snapshot_id: UUID
    result_payload: dict[str, object]
    result_hash: str
    calculated_at: datetime


class ReportCreate(StrictSchema):
    report_type: Literal["technical", "executive", "remediation", "full"]
    format: Literal["pdf", "html", "json", "markdown"]
    snapshot_id: UUID | None = None


class ReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    snapshot_id: UUID
    report_type: str
    format: str
    template_version: str
    status: str
    canonical_payload_hash: str
    created_by: UUID
    created_at: datetime
    completed_at: datetime | None
    expires_at: datetime | None


class PaginatedReports(BaseModel):
    items: list[ReportRead]
    total: int
    limit: int
    offset: int
