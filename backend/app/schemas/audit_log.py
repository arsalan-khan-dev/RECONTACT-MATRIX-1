"""Pydantic v2 schemas for structured audit events and read-only outputs."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.audit_log import AuditOutcome


class AuditEventCreate(BaseModel):
    """Internal validated contract for creating an immutable audit event."""

    event_type: str = Field(min_length=2, max_length=80)
    resource_type: str = Field(min_length=2, max_length=50)
    resource_id: str | None = Field(default=None, max_length=64)
    action: str = Field(min_length=2, max_length=64)
    outcome: AuditOutcome
    actor_id: UUID | None = None
    actor_email: str | None = Field(default=None, max_length=255)
    correlation_id: str | None = Field(default=None, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AuditLogRead(BaseModel):
    """Read-only audit log output representation."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    actor_id: UUID | None
    actor_email: str | None
    event_type: str
    resource_type: str
    resource_id: str | None
    action: str
    outcome: AuditOutcome
    correlation_id: str
    metadata: dict[str, Any] = Field(validation_alias="metadata_payload")
    created_at: datetime


class PaginatedAuditLogsResponse(BaseModel):
    """Paginated read-only audit log collection."""

    items: list[AuditLogRead]
    total: int
    limit: int
    offset: int
