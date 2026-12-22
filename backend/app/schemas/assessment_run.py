"""Pydantic schemas for the Milestone B1 assessment run foundation."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.sanitization import sanitize_string
from app.models.assessment_run import (
    AssessmentRunStatus,
    RunApprovalDecision,
)
from app.services.assessment_adapters import LOCAL_FIXTURE_ID


class AssessmentRunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_mode: Literal[
        "synthetic",
        "controlled_local",
        "authorized_architecture",
        "authorized_config",
        "authorized_live",
    ] = "synthetic"
    local_fixture_id: str | None = Field(default=None, max_length=80)
    selected_modules: list[str] | None = Field(default=None, max_length=20)
    profile_id: str = Field(default="synthetic_only", min_length=2, max_length=64)
    profile_version: str = Field(default="1", min_length=1, max_length=32)
    synthetic_fixture_id: str | None = Field(default=None, max_length=128)
    fixture_id: str | None = Field(default=None, max_length=128)
    idempotency_key: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
    )
    expected_assessment_updated_at: datetime | None = None
    expected_assessment_revision: datetime | int | str | None = None
    expected_updated_at: datetime | None = None

    @field_validator("profile_id", "profile_version")
    @classmethod
    def strip_profile_fields(cls, value: str) -> str:
        return sanitize_string(value.strip(), max_length=64)

    @field_validator("synthetic_fixture_id", "fixture_id")
    @classmethod
    def strip_fixture_fields(cls, value: str | None) -> str | None:
        return sanitize_string(value.strip(), max_length=128) if value else None

    @field_validator("local_fixture_id")
    @classmethod
    def validate_local_fixture_id(cls, value: str | None) -> str | None:
        if value is not None and value != LOCAL_FIXTURE_ID:
            raise ValueError("local_fixture_id must identify an allowlisted controlled fixture.")
        return value

    @model_validator(mode="after")
    def validate_execution_mode_fields(self) -> "AssessmentRunCreate":
        if self.execution_mode == "controlled_local":
            if self.local_fixture_id != LOCAL_FIXTURE_ID:
                raise ValueError("controlled_local mode requires the allowlisted local_fixture_id.")
            if self.synthetic_fixture_id is not None or self.fixture_id is not None:
                raise ValueError("controlled_local mode cannot include synthetic fixture fields.")
        elif self.local_fixture_id is not None:
            raise ValueError("local_fixture_id is only valid for controlled_local mode.")
        if self.execution_mode == "authorized_config" and (
            self.synthetic_fixture_id is not None or self.fixture_id is not None
        ):
            raise ValueError("authorized_config mode cannot include synthetic fixture fields.")
        return self

    @field_validator("idempotency_key")
    @classmethod
    def strip_idempotency_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("idempotency_key must not be blank.")
        return cleaned


class AssessmentRunSubmit(BaseModel):
    rationale: str | None = Field(default=None, max_length=1000)
    expected_revision: int | None = Field(
        default=None,
        validation_alias=AliasChoices("expected_revision", "revision"),
    )
    expected_updated_at: datetime | None = None

    @field_validator("rationale")
    @classmethod
    def sanitize_rationale(cls, value: str | None) -> str | None:
        return sanitize_string(value.strip(), max_length=1000) if value else None


class AssessmentRunCancellationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=10, max_length=1000)
    expected_revision: int | None = Field(
        default=None,
        ge=1,
        validation_alias=AliasChoices("expected_revision", "revision"),
    )
    expected_updated_at: datetime | None = None

    @field_validator("reason")
    @classmethod
    def sanitize_reason(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=1000)
        if len(cleaned) < 10:
            raise ValueError("reason must contain at least 10 characters.")
        return cleaned


class AssessmentRunPauseResumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int | None = Field(
        default=None,
        ge=1,
        validation_alias=AliasChoices("expected_revision", "revision"),
    )
    expected_updated_at: datetime | None = None


class AssessmentRunStaleRecoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("reason")
    @classmethod
    def sanitize_reason(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=1000)
        if len(cleaned) < 10:
            raise ValueError("reason must contain at least 10 characters.")
        return cleaned


class AssessmentRunControlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int | None = Field(
        default=None,
        validation_alias=AliasChoices("expected_revision", "revision"),
    )
    expected_updated_at: datetime | None = None


class RunDispatchRead(BaseModel):
    id: UUID
    run_id: UUID
    event_type: str
    task_name: str
    queue_name: str
    status: str
    dispatch_attempts: int
    max_attempts: int
    broker_message_id: str | None
    dispatched_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class RunApprovalRequest(BaseModel):
    decision: Literal["approve", "reject"]
    rationale: str | None = Field(
        default=None,
        max_length=1000,
        validation_alias=AliasChoices("rationale", "review_note", "reason"),
    )
    plan_hash: str | None = Field(default=None, min_length=64, max_length=64)
    expected_revision: int | None = Field(
        default=None,
        validation_alias=AliasChoices("expected_revision", "revision"),
    )
    expected_updated_at: datetime | None = None

    @model_validator(mode="after")
    def validate_rationale(self) -> "RunApprovalRequest":
        if not self.rationale:
            raise ValueError("rationale or review_note is required.")
        cleaned = sanitize_string(self.rationale.strip(), max_length=1000)
        if len(cleaned) < 10:
            raise ValueError("rationale must contain at least 10 characters.")
        self.rationale = cleaned
        return self


class AssessmentRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    assessment_name: str | None = None
    target_id: UUID | None = None
    run_number: int
    status: AssessmentRunStatus
    revision: int
    created_by: UUID
    submitted_by: UUID
    approved_by: UUID | None
    approved_at: datetime | None
    scope_policy_id: UUID
    scope_policy_version: int
    authorization_id: UUID | None
    execution_mode: Literal[
        "synthetic",
        "controlled_local",
        "authorized_architecture",
        "authorized_config",
        "authorized_live",
    ]
    adapter_id: str
    local_fixture_id: str | None
    selected_modules: list[str] | None = None
    target_hostname: str | None
    profile_id: str
    profile_version: str
    synthetic_fixture_id: str
    plan_hash: str
    correlation_id: str
    idempotency_key: str
    current_attempt: int
    requested_at: datetime
    queued_at: datetime | None
    started_at: datetime | None
    paused_at: datetime | None
    cancelling_at: datetime | None
    cancelled_at: datetime | None
    completed_at: datetime | None
    deadline_at: datetime | None
    cancel_reason: str | None
    failure_code: str | None
    result_summary: dict | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedAssessmentRunsResponse(BaseModel):
    items: list[AssessmentRunRead]
    total: int
    limit: int
    offset: int


class RunApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    decision_number: int
    decision: RunApprovalDecision
    submitted_by: UUID
    reviewer_id: UUID | None
    rationale: str
    plan_hash: str
    scope_policy_id: UUID
    scope_policy_version: int
    authorization_id: UUID | None
    execution_mode: Literal[
        "synthetic",
        "controlled_local",
        "authorized_architecture",
        "authorized_config",
        "authorized_live",
    ]
    adapter_id: str
    target_hostname: str | None
    profile_id: str
    profile_version: str
    valid_until: datetime
    created_at: datetime
    reviewed_at: datetime


class RunEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    sequence_no: int
    event_type: str
    previous_status: AssessmentRunStatus | None
    new_status: AssessmentRunStatus
    actor_id: UUID | None
    correlation_id: str
    payload: dict
    created_at: datetime


class PaginatedRunEventsResponse(BaseModel):
    items: list[RunEventRead]
    total: int
    limit: int
    offset: int


class AssessmentRunDetailRead(AssessmentRunRead):
    assessment_name: str
    target_name: str
    target_id: UUID
    latest_approval: RunApprovalRead | None = None
