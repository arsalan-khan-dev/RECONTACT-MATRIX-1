"""API schemas for database-only approved-run dispatch and recovery."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.sanitization import sanitize_string
from app.models.assessment_run import AssessmentRunStatus
from app.models.run_dispatch import (
    RunDispatchAttemptStatus,
    RunDispatchRequestType,
    RunDispatchStatus,
)

_IDEMPOTENCY_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$"
_PLAN_HASH_PATTERN = r"^[0-9a-f]{64}$"


class RunDispatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(
        min_length=8,
        max_length=128,
        pattern=_IDEMPOTENCY_PATTERN,
    )
    expected_revision: int = Field(ge=1)
    plan_hash: str = Field(min_length=64, max_length=64, pattern=_PLAN_HASH_PATTERN)

    @field_validator("idempotency_key")
    @classmethod
    def strip_idempotency_key(cls, value: str) -> str:
        return value.strip()


class RunDispatchRecoveryRequest(RunDispatchRequest):
    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("reason")
    @classmethod
    def sanitize_reason(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=1000)
        if len(cleaned) < 10:
            raise ValueError("reason must contain at least 10 characters.")
        return cleaned


class RunDispatchAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    outbox_id: UUID
    attempt_number: int
    request_type: RunDispatchRequestType
    idempotency_key: str
    status: RunDispatchAttemptStatus
    requested_by: UUID
    correlation_id: str
    request_correlation_id: str
    reason: str | None
    failure_code: str | None
    retry_of_attempt_id: UUID | None
    created_at: datetime
    completed_at: datetime | None


class RunDispatchStatusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    task_name: Literal[
        "worker.health", "synthetic.run", "controlled_local.run", "authorized_config.run"
    ]
    plan_hash: str
    status: RunDispatchStatus
    attempt_count: int
    available_at: datetime
    correlation_id: str
    request_correlation_id: str
    requested_by: UUID
    last_error_code: str | None
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime
    attempts: list[RunDispatchAttemptRead]


class RunDispatchResponse(BaseModel):
    run_id: UUID
    run_status: AssessmentRunStatus
    run_revision: int
    dispatch: RunDispatchStatusRead
