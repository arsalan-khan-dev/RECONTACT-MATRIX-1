"""Typed API schemas for Phase 4 provenance and advisory workflows."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.hostnames import normalize_exact_hostnames
from app.core.sanitization import sanitize_string
from app.models.finding import FindingSeverity
from app.models.finding_evidence import EvidenceType
from app.models.security_intelligence import (
    AuthorizationStatus,
    FindingConfidence,
    FindingImportOrigin,
    OwnershipVerificationStatus,
    ReviewItemStatus,
    ReviewRecommendationType,
)
from app.services.cvss31 import parse_cvss31_base_vector

_RAW_HTTP_PATTERN = re.compile(
    r"(?im)^\s*(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|CONNECT|TRACE)\s+\S+\s+HTTP/\d(?:\.\d)?\s*$"
    r"|^\s*HTTP/\d(?:\.\d)?\s+\d{3}\b"
    r"|^\s*:(?:method|path|authority|scheme)\s*:"
    r"|^\s*(?:authorization|proxy-authorization|cookie|set-cookie)\s*:"
)
_SENSITIVE_VALUE_PATTERN = re.compile(
    r"(?i)\b(?:password|passwd|secret|api[_ -]?key|access[_ -]?token|client[_ -]?secret)"
    r"\s*[:=]\s*\S+|\bbearer\s+[A-Za-z0-9._~+/-]+"
)
_AUTHORIZATION_EVIDENCE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{2,119}$")
_LOCAL_FIXTURE_AUTH_HOSTNAME = "controlled-fixture"


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AuthorizationEvidenceMetadata(StrictSchema):
    type: Literal[
        "authorization_letter",
        "domain_control",
        "contract",
        "local_fixture_consent",
    ]
    sha256: str | None = Field(default=None, pattern="^[A-Fa-f0-9]{64}$")

    @field_validator("sha256")
    @classmethod
    def lowercase_sha256(cls, value: str | None) -> str | None:
        return value.lower() if value is not None else None


class AuthorizationCreate(StrictSchema):
    authorization_reference: str = Field(min_length=3, max_length=255)
    evidence_reference: str | None = Field(default=None, min_length=3, max_length=120)
    authorized_party: str = Field(min_length=3, max_length=200)
    purpose: str = Field(min_length=5, max_length=500)
    authorized_hostnames: list[str] = Field(min_length=1, max_length=100)
    evidence_metadata: AuthorizationEvidenceMetadata
    valid_from: datetime
    valid_until: datetime

    @field_validator("authorization_reference", "authorized_party", "purpose")
    @classmethod
    def clean_text(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=500)
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("evidence_reference")
    @classmethod
    def validate_evidence_reference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not _AUTHORIZATION_EVIDENCE_PATTERN.fullmatch(cleaned):
            raise ValueError(
                "evidence_reference must be a safe identifier, not a URL or file path."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_window(self) -> "AuthorizationCreate":
        if self.valid_from.tzinfo is None or self.valid_until.tzinfo is None:
            raise ValueError("Authorization dates must include a timezone.")
        if self.valid_until <= self.valid_from:
            raise ValueError("valid_until must be later than valid_from.")
        if self.evidence_metadata.type == "local_fixture_consent":
            if self.authorized_hostnames != [_LOCAL_FIXTURE_AUTH_HOSTNAME]:
                raise ValueError(
                    "Local fixture consent must name only the built-in controlled fixture."
                )
            if not self.evidence_reference:
                raise ValueError(
                    "Local fixture consent requires a reference to the user's approval."
                )
        else:
            self.authorized_hostnames = normalize_exact_hostnames(
                self.authorized_hostnames, min_items=1
            )
        return self


class AuthorizationReview(StrictSchema):
    decision: str = Field(pattern="^(approve|reject)$")
    ownership_verification: Literal["verified", "rejected"]
    review_note: str = Field(min_length=10, max_length=1000)

    @field_validator("review_note")
    @classmethod
    def clean_note(cls, value: str) -> str:
        result = sanitize_string(value.strip(), max_length=1000)
        if len(result) < 10:
            raise ValueError("review_note must contain at least 10 characters.")
        return result


class AuthorizationRevoke(StrictSchema):
    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        result = sanitize_string(value.strip(), max_length=1000)
        if len(result) < 10:
            raise ValueError("reason must contain at least 10 characters.")
        return result


class AuthorizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    authorization_reference: str
    evidence_reference: str | None = None
    authorized_party: str
    purpose: str
    valid_from: datetime
    valid_until: datetime
    status: AuthorizationStatus
    authorized_hostnames: list[str]
    evidence_metadata: AuthorizationEvidenceMetadata | None
    ownership_verification_status: OwnershipVerificationStatus
    review_note: str | None
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class FindingImportRecord(StrictSchema):
    source_record_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    severity: FindingSeverity
    affected_component: str = Field(min_length=1, max_length=255)
    check_id: str | None = Field(default=None, min_length=2, max_length=120)
    check_version: str | None = Field(default=None, min_length=1, max_length=32)
    affected_url: str | None = Field(default=None, min_length=1, max_length=2048)
    observed_at: datetime | None = None
    description: str = Field(min_length=5, max_length=4000)
    remediation_guidance: str = Field(min_length=5, max_length=4000)
    cvss_vector: str | None = Field(default=None, max_length=100)
    confidence: FindingConfidence = FindingConfidence.TENTATIVE
    confidence_basis: str = Field(min_length=5, max_length=1000)
    evidence: list["EvidenceImportRecord"] = Field(default_factory=list, max_length=20)

    @field_validator("cvss_vector")
    @classmethod
    def canonicalize_cvss_vector(cls, value: str | None) -> str | None:
        if value is None:
            return None
        canonical, _ = parse_cvss31_base_vector(value)
        return canonical

    @field_validator(
        "source_record_id",
        "title",
        "category",
        "affected_component",
        "description",
        "remediation_guidance",
        "confidence_basis",
    )
    @classmethod
    def reject_raw_http_material(cls, value: str) -> str:
        if _RAW_HTTP_PATTERN.search(value):
            raise ValueError("Raw HTTP messages and sensitive headers are not accepted.")
        if _SENSITIVE_VALUE_PATTERN.search(value):
            raise ValueError("Credential-like values are not accepted.")
        return value

    @field_validator(
        "source_record_id",
        "title",
        "category",
        "affected_component",
        "description",
        "remediation_guidance",
        "confidence_basis",
    )
    @classmethod
    def clean_import_text(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=4000)
        if not cleaned:
            raise ValueError("Imported fields must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def unique_evidence_references(self) -> "FindingImportRecord":
        references = [item.evidence_reference for item in self.evidence]
        if len(references) != len(set(references)):
            raise ValueError("Evidence references must be unique within a finding record.")
        if self.severity == FindingSeverity.INFO and self.cvss_vector is not None:
            raise ValueError("Informational records must not include a CVSS vector.")
        if (
            self.confidence != FindingConfidence.TENTATIVE
            and self.cvss_vector is None
            and self.severity != FindingSeverity.INFO
        ):
            raise ValueError("Non-tentative confidence requires a CVSS vector.")
        return self


class EvidenceImportRecord(StrictSchema):
    evidence_reference: str = Field(min_length=2, max_length=64)
    evidence_type: EvidenceType
    description: str = Field(min_length=3, max_length=2000)
    check_id: str | None = Field(default=None, min_length=2, max_length=120)
    check_version: str | None = Field(default=None, min_length=1, max_length=32)
    affected_url: str | None = Field(default=None, min_length=1, max_length=2048)
    observed_at: datetime | None = None
    generate_integrity_hash: bool = True

    @field_validator("evidence_reference")
    @classmethod
    def clean_reference(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=64)
        if not cleaned or not re.fullmatch(r"[A-Za-z0-9_.-]{2,64}", cleaned):
            raise ValueError("evidence_reference must be a safe 2-64 character identifier.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=2000)
        if len(cleaned) < 3 or len(cleaned) > 2000:
            raise ValueError("Evidence descriptions must be 3-2000 characters.")
        if _RAW_HTTP_PATTERN.search(cleaned):
            raise ValueError("Raw HTTP messages and sensitive headers are not accepted.")
        if _SENSITIVE_VALUE_PATTERN.search(cleaned):
            raise ValueError("Credential-like values are not accepted.")
        return cleaned


class FindingImportCreate(StrictSchema):
    assessment_id: UUID
    origin: FindingImportOrigin
    source_name: str = Field(min_length=2, max_length=80)
    authorization_id: UUID | None = None
    records: list[FindingImportRecord] = Field(min_length=1, max_length=50)

    @field_validator("source_name")
    @classmethod
    def clean_source_name(cls, value: str) -> str:
        cleaned = sanitize_string(value.strip(), max_length=80)
        if not cleaned:
            raise ValueError("source_name must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def require_authorization_for_import(self) -> "FindingImportCreate":
        if self.origin == FindingImportOrigin.AUTHORIZED_IMPORT and self.authorization_id is None:
            raise ValueError("authorized_import requires authorization_id.")
        if (
            self.origin == FindingImportOrigin.SYNTHETIC_FIXTURE
            and self.authorization_id is not None
        ):
            raise ValueError("synthetic_fixture must not include authorization_id.")
        source_record_ids = [record.source_record_id for record in self.records]
        if len(source_record_ids) != len(set(source_record_ids)):
            raise ValueError("source_record_id values must be unique within an import batch.")
        return self


class FindingImportBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    origin: FindingImportOrigin
    source_name: str
    authorization_id: UUID | None
    submitted_by: UUID
    total_records: int
    created_count: int
    linked_count: int
    created_at: datetime
    updated_at: datetime


class FindingSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finding_id: UUID
    assessment_id: UUID
    batch_id: UUID
    source_name: str
    source_record_id: str
    origin: FindingImportOrigin
    fingerprint: str
    normalization_version: int
    created_at: datetime


class FindingScoreCreate(StrictSchema):
    vector: str = Field(min_length=20, max_length=100)
    confidence: FindingConfidence
    confidence_basis: str = Field(min_length=5, max_length=1000)

    @field_validator("vector")
    @classmethod
    def canonicalize_vector(cls, value: str) -> str:
        canonical, _ = parse_cvss31_base_vector(value)
        return canonical

    @field_validator("confidence_basis")
    @classmethod
    def clean_confidence_basis(cls, value: str) -> str:
        result = sanitize_string(value.strip(), max_length=1000)
        if not result:
            raise ValueError("confidence_basis must not be blank.")
        return result


class FindingScoreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finding_id: UUID
    vector: str
    cvss_version: str
    cvss_score: float
    cvss_severity: str
    confidence: FindingConfidence
    confidence_basis: str
    calculated_by: UUID
    calculator_version: str
    created_at: datetime


class IntelligenceRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID | None = None
    finding_id: UUID
    provider: str
    status: str
    input_fingerprint: str
    result: dict[str, object]
    is_advisory: bool
    created_at: datetime


class GeminiAssessmentSummaryRead(BaseModel):
    workspace_id: UUID | None = None
    provider: Literal["google-gemini", "local-rule-based-advisory-v1"]
    status: Literal["completed"]
    is_advisory: bool
    assessment_id: UUID
    finding_count: int
    summary: str
    explanation: str
    suggested_remediation: str
    severity_explanation: str
    assessment_summary: str
    source_records: dict[str, object]
    explanation_notice: str


class ReviewItemCreate(StrictSchema):
    recommendation_type: ReviewRecommendationType
    summary: str = Field(min_length=5, max_length=1000)
    intelligence_run_id: UUID | None = None

    @field_validator("summary")
    @classmethod
    def clean_summary(cls, value: str) -> str:
        result = sanitize_string(value.strip(), max_length=1000)
        if not result:
            raise ValueError("summary must not be blank.")
        return result


class ReviewItemDecision(StrictSchema):
    decision: str = Field(pattern="^(approve|reject)$")
    rationale: str = Field(min_length=10, max_length=2000)

    @field_validator("rationale")
    @classmethod
    def clean_rationale(cls, value: str) -> str:
        result = sanitize_string(value.strip(), max_length=2000)
        if len(result) < 10:
            raise ValueError("rationale must contain at least 10 characters.")
        return result


class ReviewItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finding_id: UUID
    intelligence_run_id: UUID | None
    recommendation_type: ReviewRecommendationType
    summary: str
    status: ReviewItemStatus
    submitted_by: UUID
    reviewed_by: UUID | None
    decision_rationale: str | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaginatedReviewItemsResponse(BaseModel):
    items: list[ReviewItemRead]
    total: int
    limit: int
    offset: int
