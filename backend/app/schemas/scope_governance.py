"""Pydantic v2 schemas for internal simulated scope governance evaluation."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.scope_policy import ScopeAuthorizationStatus, ScopePolicyStatus


class ScopeEvaluationRequest(BaseModel):
    """Inert simulated request metadata for policy evaluation (no network I/O)."""

    simulated_url: str = Field(min_length=1, max_length=512)
    simulated_method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"] = "GET"
    simulated_lab_identifier: str | None = Field(default=None, max_length=120)
    simulated_policy_status: ScopePolicyStatus | None = None
    simulated_authorization_status: ScopeAuthorizationStatus | None = None
    source_module: str = Field(default="scope_simulator", min_length=2, max_length=64)


class ScopeDecisionRead(BaseModel):
    """Deterministic simulated scope governance decision."""

    is_simulation: Literal[True] = True
    allowed: bool
    reason_code: str
    message: str
    target_id: UUID
    policy_id: UUID | None = None
    policy_version: int | None = None
    matched_rule: str | None = None
    normalized_host: str | None = None
    normalized_path: str | None = None
    evaluated_at: datetime
