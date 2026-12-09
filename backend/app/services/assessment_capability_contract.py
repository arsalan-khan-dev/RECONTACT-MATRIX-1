"""Offline contracts for a future, separately approved assessment capability."""

from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AssessmentContext(BaseModel):
    """Immutable authorization/scope snapshot; not a network request permit."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    assessment_id: UUID
    target_id: UUID
    authorization_id: UUID
    authorization_status: Literal["approved", "pending", "rejected"]
    authorization_valid_from: datetime
    authorization_valid_until: datetime
    scope_policy_id: UUID
    scope_policy_version: int = Field(ge=1)
    scope_policy_status: Literal["active", "inactive", "revoked"]
    scope_policy_expires_at: datetime
    approved_profile_id: str = Field(min_length=1, max_length=80)
    approved_profile_version: int = Field(ge=1)
    correlation_id: str = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def require_aware_timestamps(self) -> "AssessmentContext":
        for field_name in (
            "authorization_valid_from",
            "authorization_valid_until",
            "scope_policy_expires_at",
        ):
            if getattr(self, field_name).tzinfo is None:
                raise ValueError(f"{field_name} must be timezone-aware.")
        if self.authorization_valid_until <= self.authorization_valid_from:
            raise ValueError("Authorization validity window is inverted.")
        return self


class CapabilityManifest(BaseModel):
    """Declarative safety and resource-control requirements, with no execution hook."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    capability_id: str = Field(min_length=3, max_length=80)
    version: str = Field(min_length=1, max_length=30)
    safety_class: Literal["read_only", "non_destructive"]
    supports_cancellation: bool
    maximum_duration_seconds: int = Field(ge=1, le=3600)
    maximum_requests_per_second: int = Field(ge=1, le=20)


class AssessmentCapability(Protocol):
    """Future adapter description contract; intentionally has no run/execute method."""

    manifest: CapabilityManifest

    def validate_context(self, context: AssessmentContext) -> None:
        """Validate a previously constructed, server-owned context snapshot."""


def validate_context_record(
    context: AssessmentContext, *, now: datetime
) -> tuple[bool, tuple[str, ...]]:
    """Fail closed on stale/missing approval metadata without authorizing target traffic."""
    reasons: list[str] = []
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware.")
    if context.authorization_status != "approved":
        reasons.append("authorization_not_approved")
    if context.authorization_valid_from > now:
        reasons.append("authorization_not_yet_valid")
    if context.authorization_valid_until <= now:
        reasons.append("authorization_expired")
    if context.scope_policy_status != "active":
        reasons.append("scope_policy_not_active")
    if context.scope_policy_expires_at <= now:
        reasons.append("scope_policy_expired")
    return not reasons, tuple(reasons)
