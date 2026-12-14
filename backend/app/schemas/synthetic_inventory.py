"""Strict API contracts for synthetic assets and local OpenAPI inventory."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.sanitization import sanitize_string
from app.models.synthetic_inventory import (
    ApiOperationMethod,
    InventoryAssetKind,
    InventoryDocumentFormat,
    InventoryOrigin,
)

_SOURCE_LABEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,79}$")
_SOURCE_RECORD_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}$")
_ASSET_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{1,119}$")
_URL_PATTERN = re.compile(r"(?i)\b(?:https?|ftp)://")
_RAW_HTTP_PATTERN = re.compile(
    r"(?im)^\s*(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|CONNECT|TRACE)\s+\S+\s+HTTP/\d(?:\.\d)?\s*$"
    r"|^\s*HTTP/\d(?:\.\d)?\s+\d{3}\b"
    r"|^\s*(?:authorization|proxy-authorization|cookie|set-cookie)\s*:"
)
_SENSITIVE_VALUE_PATTERN = re.compile(
    r"(?i)\b(?:password|passwd|secret|token|api[_ -]?key|access[_ -]?token|client[_ -]?secret)"
    r"\s*[:=]\s*\S+|\bbearer\s+[A-Za-z0-9._~+/-]+"
)


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _validate_source_name(value: str) -> str:
    cleaned = value.strip()
    if not _SOURCE_LABEL_PATTERN.fullmatch(cleaned):
        raise ValueError("source_name must be a short local label, not a path or URL.")
    return cleaned


def _validate_local_description(value: str | None) -> str | None:
    if value is None:
        return None
    if (
        _URL_PATTERN.search(value)
        or _RAW_HTTP_PATTERN.search(value)
        or _SENSITIVE_VALUE_PATTERN.search(value)
    ):
        raise ValueError("Descriptions must not contain URLs, raw HTTP data, or credentials.")
    cleaned = sanitize_string(value.strip(), max_length=1000)
    if not cleaned:
        return None
    return cleaned


class AssetFixtureRecord(StrictSchema):
    source_record_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=2, max_length=120)
    asset_kind: InventoryAssetKind
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("source_record_id")
    @classmethod
    def validate_source_record_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not _SOURCE_RECORD_PATTERN.fullmatch(cleaned):
            raise ValueError("source_record_id must be a safe fixture identifier.")
        return cleaned

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not _ASSET_NAME_PATTERN.fullmatch(cleaned):
            raise ValueError("Asset names must be local labels, not URLs or network locators.")
        return cleaned

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _validate_local_description(value)


class AssetFixtureDocument(StrictSchema):
    schema_version: Literal[1]
    assets: list[AssetFixtureRecord] = Field(min_length=1, max_length=100)

    @field_validator("assets")
    @classmethod
    def unique_source_record_ids(cls, value: list[AssetFixtureRecord]) -> list[AssetFixtureRecord]:
        identifiers = [item.source_record_id for item in value]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Asset source_record_id values must be unique within a fixture.")
        return value


class AssetFixtureImport(StrictSchema):
    source_name: str = Field(min_length=2, max_length=80)
    document_format: InventoryDocumentFormat
    document: str = Field(min_length=2, max_length=262_144)

    @field_validator("source_name")
    @classmethod
    def validate_source_name(cls, value: str) -> str:
        return _validate_source_name(value)


class OpenApiFixtureImport(StrictSchema):
    source_name: str = Field(min_length=2, max_length=80)
    document_format: InventoryDocumentFormat
    document: str = Field(min_length=2, max_length=262_144)

    @field_validator("source_name")
    @classmethod
    def validate_source_name(cls, value: str) -> str:
        return _validate_source_name(value)




class AssetImportBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    target_id: UUID
    source_name: str
    document_format: InventoryDocumentFormat
    origin: InventoryOrigin
    document_sha256: str
    total_records: int
    created_count: int
    linked_count: int
    submitted_by: UUID
    created_at: datetime
    updated_at: datetime


class DiscoveredAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    target_id: UUID
    import_batch_id: UUID
    source_name: str
    source_record_id: str
    origin: InventoryOrigin
    fingerprint: str
    name: str
    asset_kind: InventoryAssetKind
    description: str | None
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class PaginatedAssetsResponse(BaseModel):
    items: list[DiscoveredAssetRead]
    total: int
    limit: int
    offset: int


class OpenApiImportBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_id: UUID
    source_name: str
    document_format: InventoryDocumentFormat
    origin: InventoryOrigin
    spec_version: str
    title: str
    document_sha256: str
    total_operations: int
    created_count: int
    linked_count: int
    submitted_by: UUID
    created_at: datetime
    updated_at: datetime


class ApiOperationParameterRead(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    location: Literal["path", "query", "header", "cookie"]
    required: bool
    schema_type: str | None
    schema_metadata: dict[str, object] | None = Field(default=None, alias="schema")


class ApiOperationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_id: UUID
    import_batch_id: UUID
    method: ApiOperationMethod
    path: str
    operation_id: str | None
    summary: str | None
    deprecated: bool
    parameters: list[ApiOperationParameterRead]
    request_schemas: list[dict[str, object]]
    response_schemas: list[dict[str, object]]
    security_declared: bool
    auth_required: bool
    security_requirements: list[list[str]]
    security_schemes: list[dict[str, str]]
    documented_auth_responses: list[str]
    fingerprint: str
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class PaginatedApiOperationsResponse(BaseModel):
    items: list[ApiOperationRead]
    total: int
    limit: int
    offset: int
