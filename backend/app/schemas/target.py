"""Pydantic v2 schemas for Target registry management (metadata only)."""

from datetime import datetime
from urllib.parse import urlparse
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.target import TargetStatus, TargetType
from app.schemas.scope_policy import ScopePolicySummary


def validate_http_url_syntax(value: str) -> str:
    """Validate syntactic HTTP/HTTPS URL without performing DNS or network calls."""
    cleaned = value.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise ValueError("URL must be non-empty and contain no whitespace.")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("URL scheme must be http or https.")
    if not parsed.netloc or not parsed.hostname:
        raise ValueError("URL must include a valid host.")
    if parsed.fragment:
        raise ValueError("URL must not contain a fragment.")
    return cleaned


class TargetCreate(BaseModel):
    """Request schema for registering an authorized isolated lab target."""

    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    target_type: TargetType
    base_url: str = Field(min_length=10, max_length=512)
    lab_reference: str = Field(min_length=2, max_length=120)
    authorization_reference: str = Field(min_length=3, max_length=255)
    authorization_confirmed: bool = False

    @field_validator("name", "lab_reference", "authorization_reference")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank strings."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def check_base_url(cls, value: str) -> str:
        """Validate syntactic URL format without network access."""
        return validate_http_url_syntax(value)


class TargetUpdate(BaseModel):
    """Partial update schema for target metadata (lifecycle uses dedicated endpoints)."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    target_type: TargetType | None = None
    base_url: str | None = Field(default=None, min_length=10, max_length=512)
    lab_reference: str | None = Field(default=None, min_length=2, max_length=120)
    authorization_reference: str | None = Field(default=None, min_length=3, max_length=255)
    authorization_confirmed: bool | None = None

    @field_validator("name", "lab_reference", "authorization_reference")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        """Trim optional text fields and reject blank strings."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def check_base_url(cls, value: str | None) -> str | None:
        """Validate optional base_url syntax without network access."""
        if value is None:
            return None
        return validate_http_url_syntax(value)


class TargetLifecycleNote(BaseModel):
    """Optional operator note for target lifecycle transitions."""

    note: str | None = Field(default=None, max_length=500)


class TargetRead(BaseModel):
    """Standard target representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    target_type: TargetType
    base_url: str
    lab_reference: str
    authorization_reference: str
    authorization_confirmed: bool
    status: TargetStatus
    created_by: UUID
    updated_by: UUID | None
    created_at: datetime
    updated_at: datetime


class TargetDetailRead(TargetRead):
    """Target representation enriched with active scope policy summary."""

    active_scope_policy: ScopePolicySummary | None = None


class PaginatedTargetsResponse(BaseModel):
    """Paginated target list response."""

    items: list[TargetRead]
    total: int
    limit: int
    offset: int
