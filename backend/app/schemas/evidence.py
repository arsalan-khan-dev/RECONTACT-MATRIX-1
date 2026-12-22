"""Pydantic v2 schemas for metadata-only FindingEvidence records."""

import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.sanitization import sanitize_string
from app.models.finding_evidence import EvidenceType

_REF_RE = re.compile(r"^[A-Za-z0-9_.-]{2,64}$")
_ALLOWED_PROVENANCE = {
    "documentation_example",
    "manual_simulation",
    "synthetic_dataset",
    "synthetic_fixture",
    "test_harness",
}


class EvidenceCreate(BaseModel):
    """Create schema for inert synthetic evidence metadata."""

    evidence_reference: str = Field(min_length=2, max_length=64)
    evidence_type: EvidenceType
    description: str = Field(min_length=3, max_length=2000)
    provenance: str = Field(min_length=2, max_length=80)
    generate_integrity_hash: bool = True

    @field_validator("evidence_reference")
    @classmethod
    def validate_reference(cls, value: str) -> str:
        """Validate safe identifier format for evidence_reference."""
        cleaned = value.strip()
        if not _REF_RE.fullmatch(cleaned):
            raise ValueError(
                "evidence_reference must be 2-64 chars of letters, digits, '.', '_', or '-'."
            )
        return cleaned

    @field_validator("description")
    @classmethod
    def sanitize_description(cls, value: str) -> str:
        """Trim and sanitize synthetic evidence description."""
        cleaned = sanitize_string(value.strip(), max_length=2000)
        if len(cleaned) < 3 or len(cleaned) > 2000:
            raise ValueError("description must be between 3 and 2000 characters.")
        return cleaned

    @field_validator("provenance")
    @classmethod
    def sanitize_provenance(cls, value: str) -> str:
        """Accept only explicitly synthetic or test-only provenance labels."""
        cleaned = sanitize_string(value.strip(), max_length=80)
        if cleaned not in _ALLOWED_PROVENANCE:
            raise ValueError("provenance must identify an approved synthetic source.")
        return cleaned


class EvidenceUpdate(BaseModel):
    """Partial update schema for synthetic evidence metadata."""

    evidence_type: EvidenceType | None = None
    description: str | None = Field(default=None, min_length=3, max_length=2000)
    provenance: str | None = Field(default=None, min_length=2, max_length=80)

    @field_validator("description")
    @classmethod
    def sanitize_description(cls, value: str | None) -> str | None:
        """Sanitize optional description."""
        if value is None:
            return None
        cleaned = sanitize_string(value.strip(), max_length=2000)
        if len(cleaned) < 3 or len(cleaned) > 2000:
            raise ValueError("description must be between 3 and 2000 characters.")
        return cleaned

    @field_validator("provenance")
    @classmethod
    def sanitize_provenance(cls, value: str | None) -> str | None:
        """Validate optional provenance against approved synthetic sources."""
        if value is None:
            return None
        cleaned = sanitize_string(value.strip(), max_length=80)
        if cleaned not in _ALLOWED_PROVENANCE:
            raise ValueError("provenance must identify an approved synthetic source.")
        return cleaned

    @model_validator(mode="after")
    def reject_null_fields(self) -> "EvidenceUpdate":
        """Reject explicit nulls for fields that cannot be cleared."""
        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class EvidenceRead(BaseModel):
    """Output representation of evidence metadata with explicit origin."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finding_id: UUID
    evidence_reference: str
    evidence_type: EvidenceType
    description: str
    provenance: str
    origin: str = "synthetic_fixture"
    execution_mode: str = "synthetic"
    check_id: str | None = None
    check_version: str | None = None
    affected_url: str | None = None
    observed_at: datetime | None = None
    integrity_hash: str | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
