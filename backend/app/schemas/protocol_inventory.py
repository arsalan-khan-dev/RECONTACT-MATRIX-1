"""Strict contracts for local GraphQL and WebSocket fixture inventory."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.synthetic_inventory import InventoryDocumentFormat, InventoryOrigin

_SOURCE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,79}$")
_STATIC_PATH_SEGMENT = re.compile(r"^[A-Za-z0-9._~-]+$")
_PATH_PARAMETER_SEGMENT = re.compile(r"^\{[A-Za-z_][A-Za-z0-9_]*\}$")
_SUBPROTOCOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_URL = re.compile(r"(?i)\b(?:https?|ftp)://")


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WebSocketEndpointFixture(StrictSchema):
    path: str = Field(min_length=1, max_length=500)
    transport: Literal["ws", "wss"]
    authentication: Literal["required", "not_declared"]
    origin_policy: Literal["allowlist", "same_origin", "wildcard", "not_declared"]
    subprotocols: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        path = value.strip()
        segments = path.split("/")[1:]
        if path.startswith("//") or not path.startswith("/") or len(path) > 500:
            raise ValueError("WebSocket endpoints must be local absolute route templates.")
        if segments and segments[-1] == "":
            segments = segments[:-1]
        if any(
            segment in {"", ".", ".."}
            or not (
                _STATIC_PATH_SEGMENT.fullmatch(segment)
                or _PATH_PARAMETER_SEGMENT.fullmatch(segment)
            )
            for segment in segments
        ):
            raise ValueError("WebSocket endpoint paths must use safe route-template segments.")
        return path

    @field_validator("subprotocols")
    @classmethod
    def validate_subprotocols(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(not _SUBPROTOCOL.fullmatch(item) for item in value):
            raise ValueError("WebSocket subprotocols must be unique safe labels.")
        return value


class ProtocolFixtureDocument(StrictSchema):
    schema_version: Literal[1]
    graphql_schema: str = Field(min_length=1, max_length=131_072)
    websocket_endpoints: list[WebSocketEndpointFixture] = Field(max_length=100)

    @field_validator("graphql_schema")
    @classmethod
    def validate_graphql_schema(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("GraphQL schema must not be blank.")
        if _URL.search(value):
            raise ValueError("GraphQL fixtures must not contain external URL references.")
        return value

    @field_validator("websocket_endpoints")
    @classmethod
    def unique_paths(cls, value: list[WebSocketEndpointFixture]) -> list[WebSocketEndpointFixture]:
        paths = [endpoint.path for endpoint in value]
        if len(paths) != len(set(paths)):
            raise ValueError("WebSocket endpoint paths must be unique within a fixture.")
        return value


class ProtocolFixtureImport(StrictSchema):
    source_name: str = Field(min_length=2, max_length=80)
    document_format: InventoryDocumentFormat
    document: str = Field(min_length=2, max_length=262_144)

    @field_validator("source_name")
    @classmethod
    def validate_source_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not _SOURCE_NAME.fullmatch(cleaned):
            raise ValueError("source_name must be a short local label.")
        return cleaned


class GraphqlArgumentRead(BaseModel):
    name: str
    type: str


class GraphqlFieldRead(BaseModel):
    name: str
    type: str
    arguments: list[GraphqlArgumentRead]


class GraphqlTypeRead(BaseModel):
    name: str
    kind: str
    fields: list[GraphqlFieldRead]


class ProtocolValidationFindingRead(BaseModel):
    rule_id: str
    severity: Literal["info", "warning"]
    title: str
    description: str
    evidence: dict[str, str]


class ProtocolInventoryImportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_id: UUID
    source_name: str
    document_format: InventoryDocumentFormat
    origin: InventoryOrigin
    document_sha256: str
    graphql_type_count: int
    graphql_field_count: int
    websocket_endpoint_count: int
    graphql_types: list[GraphqlTypeRead]
    websocket_endpoints: list[WebSocketEndpointFixture]
    validation_findings: list[ProtocolValidationFindingRead]
    submitted_by: UUID
    created_at: datetime


class PaginatedProtocolInventoryResponse(BaseModel):
    items: list[ProtocolInventoryImportRead]
    total: int
    limit: int
    offset: int
