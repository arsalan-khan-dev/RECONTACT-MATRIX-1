"""Pydantic v2 schemas for versioned ScopePolicy management."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.hostnames import normalize_exact_hostnames
from app.core.sanitization import sanitize_string
from app.models.scope_policy import (
    ScanIntensity,
    ScopeAuthorizationStatus,
    ScopePolicyStatus,
)


def _normalize_lab_identifiers(values: list[str]) -> list[str]:
    normalized: list[str] = []
    for raw in values:
        item = raw.strip().lower()
        if not item or any(ch.isspace() for ch in item) or "://" in item or "/" in item:
            raise ValueError(
                "Lab identifier must be a non-empty host or host:port without scheme or path."
            )
        if item not in normalized:
            normalized.append(item)
    return normalized


def _normalize_path_rules(values: list[str]) -> list[str]:
    normalized: list[str] = []
    for raw in values:
        item = raw.strip()
        if not item.startswith("/") or any(ch.isspace() for ch in item):
            raise ValueError("Path rules must start with '/' and contain no whitespace.")
        if ".." in item.split("/"):
            raise ValueError("Path rules must not contain '..' traversal segments.")
        if item not in normalized:
            normalized.append(item)
    return normalized


def _validate_future_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("expires_at must include a timezone offset (UTC recommended).")
    if value.astimezone(UTC) <= datetime.now(UTC):
        raise ValueError("expires_at must be strictly in the future.")
    return value.astimezone(UTC)


class ScopePolicyCreate(BaseModel):
    """Request schema for creating a new draft scope policy version."""

    allowed_lab_identifiers: list[str] = Field(min_length=1, max_length=25)
    allowed_hostnames: list[str] = Field(default_factory=list, max_length=100)
    allowed_path_prefixes: list[str] = Field(default_factory=lambda: ["/"], min_length=1)
    excluded_paths: list[str] = Field(default_factory=list, max_length=100)
    max_requests_per_sec: int = Field(default=2, ge=1, le=20)
    scan_intensity: ScanIntensity = ScanIntensity.CONSERVATIVE
    expires_at: datetime

    @field_validator("allowed_lab_identifiers")
    @classmethod
    def check_lab_identifiers(cls, value: list[str]) -> list[str]:
        """Validate and normalize lab host identifiers."""
        return _normalize_lab_identifiers(value)

    @field_validator("allowed_hostnames")
    @classmethod
    def check_allowed_hostnames(cls, value: list[str]) -> list[str]:
        return normalize_exact_hostnames(value)

    @field_validator("allowed_path_prefixes", "excluded_paths")
    @classmethod
    def check_paths(cls, value: list[str]) -> list[str]:
        """Validate path prefix and exclusion rules."""
        return _normalize_path_rules(value)

    @field_validator("expires_at")
    @classmethod
    def check_expires_at(cls, value: datetime) -> datetime:
        """Require future timezone-aware expiration timestamp."""
        return _validate_future_utc(value)


class ScopePolicyUpdate(BaseModel):
    """Partial update schema valid only for pending draft scope policies."""

    allowed_lab_identifiers: list[str] | None = Field(default=None, min_length=1, max_length=25)
    allowed_hostnames: list[str] | None = Field(default=None, max_length=100)
    allowed_path_prefixes: list[str] | None = Field(default=None, min_length=1)
    excluded_paths: list[str] | None = Field(default=None, max_length=100)
    max_requests_per_sec: int | None = Field(default=None, ge=1, le=20)
    scan_intensity: ScanIntensity | None = None
    expires_at: datetime | None = None
    expected_updated_at: datetime | None = None

    @field_validator("allowed_lab_identifiers")
    @classmethod
    def check_lab_identifiers(cls, value: list[str] | None) -> list[str] | None:
        """Validate optional lab identifiers."""
        return None if value is None else _normalize_lab_identifiers(value)

    @field_validator("allowed_hostnames")
    @classmethod
    def check_allowed_hostnames(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else normalize_exact_hostnames(value)

    @field_validator("allowed_path_prefixes", "excluded_paths")
    @classmethod
    def check_paths(cls, value: list[str] | None) -> list[str] | None:
        """Validate optional path rules."""
        return None if value is None else _normalize_path_rules(value)

    @field_validator("expires_at")
    @classmethod
    def check_expires_at(cls, value: datetime | None) -> datetime | None:
        """Validate optional future expiration timestamp."""
        return None if value is None else _validate_future_utc(value)


class ScopePolicyReviewRequest(BaseModel):
    """Admin-only review decision for a pending draft scope policy."""

    decision: Literal["approve", "reject"]
    activate: bool = True
    review_note: str = Field(min_length=10, max_length=1000)
    expected_updated_at: datetime | None = None

    @field_validator("review_note")
    @classmethod
    def sanitize_review_note(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=1000)
        if len(cleaned) < 10:
            raise ValueError("review_note must contain at least 10 characters.")
        return cleaned


class ScopePolicyRevokeRequest(BaseModel):
    """Emergency or administrative revocation request."""

    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        """Trim revocation reason."""
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Revocation reason must be at least 5 characters.")
        return cleaned


class ScopePolicyDisableRequest(BaseModel):
    """Request to disable an active scope policy."""

    reason: str | None = Field(default=None, max_length=1000)


class ScopePolicySummary(BaseModel):
    """Compact scope policy summary embedded in target details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int
    authorization_status: ScopeAuthorizationStatus
    policy_status: ScopePolicyStatus
    expires_at: datetime
    max_requests_per_sec: int
    scan_intensity: ScanIntensity


class ScopePolicyRead(ScopePolicySummary):
    """Full scope policy representation."""

    target_id: UUID
    allowed_lab_identifiers: list[str]
    allowed_hostnames: list[str]
    allowed_path_prefixes: list[str]
    excluded_paths: list[str]
    created_by: UUID
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    review_note: str | None
    revoked_by: UUID | None
    revoked_at: datetime | None
    revocation_reason: str | None
    created_at: datetime
    updated_at: datetime
