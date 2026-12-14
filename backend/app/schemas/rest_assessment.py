"""Strict request and result contracts for deterministic REST fixture assessment."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.synthetic_inventory import InventoryDocumentFormat


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CorsConfigurationFixture(StrictSchema):
    allow_origins: list[Literal["*", "same_origin", "fixture_origin"]] = Field(
        min_length=1, max_length=20
    )
    allow_credentials: bool | None = None


class TlsConfigurationFixture(StrictSchema):
    https_enforced: bool | None = None
    minimum_version: Literal["TLS1.0", "TLS1.1", "TLS1.2", "TLS1.3", "unknown"] | None = None


class RateLimitConfigurationFixture(StrictSchema):
    configured: bool


class ErrorResponseFixture(StrictSchema):
    status_code: int = Field(ge=400, le=599)
    body: str = Field(max_length=4000)


class RestAssessmentFixture(StrictSchema):
    response_headers: list[str] | None = Field(default=None, max_length=100)
    cors: CorsConfigurationFixture | None = None
    tls: TlsConfigurationFixture | None = None
    rate_limiting: RateLimitConfigurationFixture | None = None
    error_responses: list[ErrorResponseFixture] = Field(default_factory=list, max_length=50)

    @field_validator("response_headers")
    @classmethod
    def validate_response_headers(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        normalized = [header.strip().casefold() for header in value]
        if any(not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", item) for item in normalized):
            raise ValueError("Response headers must contain header names only.")
        if len(normalized) != len(set(normalized)):
            raise ValueError("Response header names must be unique.")
        return normalized


class RestAssessmentRequest(StrictSchema):
    document_format: InventoryDocumentFormat
    openapi_document: str = Field(min_length=2, max_length=262_144)
    fixture: RestAssessmentFixture
    assessment_id: UUID | None = None


class RestFindingRead(BaseModel):
    finding_id: str
    rule_id: str
    title: str
    severity: Literal["info", "low", "medium"]
    cvss_vector: str
    cvss_score: float
    cvss_severity: Literal["none", "low", "medium"]
    component: str
    verification_status: Literal["unverified"]
    basis: Literal["inferred", "fixture_observation"]
    evidence: dict[str, str | int | bool | list[str]]


class RestAssessmentRead(BaseModel):
    assessment_mode: Literal["static_fixture_only"] = "static_fixture_only"
    live_requests_made: Literal[False] = False
    operation_count: int
    findings: list[RestFindingRead]
    persisted_finding_ids: list[UUID] = []
