"""Bounded parsers for caller-supplied local JSON/YAML inventory fixtures."""

import json
import re
from typing import Any

import yaml
from pydantic import ValidationError
from yaml.events import AliasEvent
from yaml.nodes import MappingNode

from app.core.sanitization import sanitize_string
from app.models.synthetic_inventory import (
    ApiOperationMethod,
    InventoryDocumentFormat,
)
from app.schemas.synthetic_inventory import (
    ApiOperationParameterRead,
    AssetFixtureDocument,
)

MAX_DOCUMENT_BYTES = 262_144
MAX_OPENAPI_PATHS = 500
MAX_OPENAPI_OPERATIONS = 2_000
MAX_OPENAPI_PARAMETERS = 100
_SUPPORTED_METHODS = {method.value for method in ApiOperationMethod}
_PARAMETER_LOCATIONS = {"path", "query", "header", "cookie"}
_PARAMETER_TYPES = {"array", "boolean", "file", "integer", "number", "object", "string"}
_VERSION_PATTERN = re.compile(r"^3\.(?:0|1)\.\d+$")
_PATH_PARAMETER_PATTERN = re.compile(r"\{[^{}]+\}")
_RAW_HTTP_PATTERN = re.compile(
    r"(?im)^\s*(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|CONNECT|TRACE)\s+\S+\s+HTTP/\d(?:\.\d)?\s*$"
    r"|^\s*HTTP/\d(?:\.\d)?\s+\d{3}\b"
    r"|^\s*(?:authorization|proxy-authorization|cookie|set-cookie)\s*:"
)
_SENSITIVE_VALUE_PATTERN = re.compile(
    r"(?i)\b(?:password|passwd|secret|token|api[_ -]?key|access[_ -]?token|client[_ -]?secret)"
    r"\s*[:=]\s*\S+|\bbearer\s+[A-Za-z0-9._~+/-]+"
)


class InvalidInventoryDocument(ValueError):
    """Raised when bounded fixture content is malformed or unsupported."""


def _safe_text(value: str, *, max_length: int, field: str) -> str:
    if _RAW_HTTP_PATTERN.search(value) or _SENSITIVE_VALUE_PATTERN.search(value):
        raise InvalidInventoryDocument(f"OpenAPI {field} contains request or credential data.")
    return sanitize_string(value.strip(), max_length=max_length)


class _LocalFixtureLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects aliases and duplicate mapping keys."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(AliasEvent):
            raise InvalidInventoryDocument("YAML aliases are unsupported.")
        return super().compose_node(parent, index)

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Any, Any]:
        if not isinstance(node, MappingNode):
            raise InvalidInventoryDocument("YAML mappings must use object keys.")
        mapping: dict[Any, Any] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                duplicate = key in mapping
            except TypeError as exc:
                raise InvalidInventoryDocument("YAML mappings must use scalar keys.") from exc
            if duplicate:
                raise InvalidInventoryDocument("Duplicate YAML mapping keys are unsupported.")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


def _json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InvalidInventoryDocument("Duplicate JSON object keys are unsupported.")
        result[key] = value
    return result


def load_local_document(document: str, document_format: InventoryDocumentFormat) -> dict[str, Any]:
    """Parse only bounded JSON/YAML text supplied in the request body."""
    try:
        encoded = document.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise InvalidInventoryDocument("Document must be valid UTF-8 text.") from exc
    if not encoded or len(encoded) > MAX_DOCUMENT_BYTES:
        raise InvalidInventoryDocument("Document exceeds the local fixture size limit.")

    try:
        if document_format == InventoryDocumentFormat.JSON:
            parsed = json.loads(document, object_pairs_hook=_json_object)
        elif document_format == InventoryDocumentFormat.YAML:
            parsed = yaml.load(document, Loader=_LocalFixtureLoader)
        else:
            raise InvalidInventoryDocument("Only JSON and YAML fixtures are supported.")
    except InvalidInventoryDocument:
        raise
    except (json.JSONDecodeError, yaml.YAMLError, ValueError, TypeError, RecursionError) as exc:
        raise InvalidInventoryDocument("Document is not valid JSON or YAML.") from exc

    if not isinstance(parsed, dict):
        raise InvalidInventoryDocument("Fixture root must be an object.")
    return parsed


def parse_asset_fixture(
    document: str,
    document_format: InventoryDocumentFormat,
) -> AssetFixtureDocument:
    """Validate a small synthetic asset fixture with no locator/network fields."""
    parsed = load_local_document(document, document_format)
    try:
        return AssetFixtureDocument.model_validate(parsed)
    except ValidationError as exc:
        raise InvalidInventoryDocument(
            "Asset fixture does not match the supported schema."
        ) from exc


def _normalize_path(value: object) -> str:
    if not isinstance(value, str):
        raise InvalidInventoryDocument("OpenAPI path keys must be strings.")
    path = value.strip()
    if (
        not path
        or len(path) > 500
        or any(character.isspace() for character in path)
        or not path.startswith("/")
        or path.startswith("//")
        or "://" in path
        or any(character in path for character in ("?", "#", "\\"))
        or any(segment in {".", ".."} for segment in path.split("/"))
        or path.count("{") != path.count("}")
        or ("{" in path and not _PATH_PARAMETER_PATTERN.search(path))
    ):
        raise InvalidInventoryDocument("OpenAPI paths must be local absolute route templates.")
    return path


def _parse_parameters(
    path_item: dict[str, Any],
    operation: dict[str, Any],
) -> list[ApiOperationParameterRead]:
    merged: dict[tuple[str, str], ApiOperationParameterRead] = {}
    for source in (path_item.get("parameters", []), operation.get("parameters", [])):
        if not isinstance(source, list):
            raise InvalidInventoryDocument("OpenAPI parameters must be lists.")
        if len(source) > MAX_OPENAPI_PARAMETERS:
            raise InvalidInventoryDocument("OpenAPI parameter count exceeds the supported limit.")
        for raw_parameter in source:
            if not isinstance(raw_parameter, dict):
                raise InvalidInventoryDocument("OpenAPI parameters must be objects.")
            if "$ref" in raw_parameter:
                continue
            name = raw_parameter.get("name")
            location = raw_parameter.get("in")
            if not isinstance(name, str) or not name.strip() or len(name) > 120:
                raise InvalidInventoryDocument("OpenAPI parameter names must be bounded strings.")
            if not isinstance(location, str) or location not in _PARAMETER_LOCATIONS:
                continue
            required = raw_parameter.get("required", location == "path")
            if not isinstance(required, bool) or (location == "path" and not required):
                raise InvalidInventoryDocument("OpenAPI path parameters must be required.")
            schema = raw_parameter.get("schema")
            schema_type = (
                schema.get("type") if isinstance(schema, dict) else raw_parameter.get("type")
            )
            if not isinstance(schema_type, str) or schema_type not in _PARAMETER_TYPES:
                schema_type = None
            normalized_name = sanitize_string(name.strip(), max_length=120)
            parameter = ApiOperationParameterRead(
                name=normalized_name,
                location=location,
                required=required,
                schema_type=schema_type,
            )
            key = (location, normalized_name.casefold())
            merged[key] = parameter
    return list(merged.values())


def parse_openapi_fixture(
    document: str,
    document_format: InventoryDocumentFormat,
) -> tuple[str, str, list[dict[str, Any]]]:
    """Extract route/method metadata without resolving references or using server URLs."""
    parsed = load_local_document(document, document_format)
    version = parsed.get("openapi")
    if isinstance(version, str) and _VERSION_PATTERN.fullmatch(version):
        spec_version = version
    elif parsed.get("swagger") == "2.0":
        spec_version = "2.0"
    else:
        raise InvalidInventoryDocument("Only OpenAPI 3.0/3.1 and Swagger 2.0 are supported.")

    info = parsed.get("info")
    paths = parsed.get("paths")
    if not isinstance(info, dict) or not isinstance(info.get("title"), str):
        raise InvalidInventoryDocument("OpenAPI info.title is required.")
    if not isinstance(paths, dict) or not paths or len(paths) > MAX_OPENAPI_PATHS:
        raise InvalidInventoryDocument("OpenAPI paths are missing or exceed the supported limit.")
    title = _safe_text(info["title"], max_length=200, field="title")
    if not title:
        raise InvalidInventoryDocument("OpenAPI info.title must not be blank.")

    operations: list[dict[str, Any]] = []
    for raw_path, raw_path_item in paths.items():
        path = _normalize_path(raw_path)
        if not isinstance(raw_path_item, dict):
            raise InvalidInventoryDocument("OpenAPI path items must be objects.")
        if "$ref" in raw_path_item:
            raise InvalidInventoryDocument("Referenced OpenAPI path items are unsupported.")
        for raw_method, raw_operation in raw_path_item.items():
            method = str(raw_method).lower()
            if method.startswith("x-") or method in {
                "parameters",
                "summary",
                "description",
                "servers",
            }:
                continue
            if method not in _SUPPORTED_METHODS:
                continue
            if not isinstance(raw_operation, dict):
                raise InvalidInventoryDocument("OpenAPI operations must be objects.")
            operation_id = raw_operation.get("operationId")
            if operation_id is not None and not isinstance(operation_id, str):
                raise InvalidInventoryDocument("OpenAPI operationId must be a string.")
            summary = raw_operation.get("summary")
            if summary is not None and not isinstance(summary, str):
                raise InvalidInventoryDocument("OpenAPI summary must be a string.")
            deprecated = raw_operation.get("deprecated", False)
            if not isinstance(deprecated, bool):
                raise InvalidInventoryDocument("OpenAPI deprecated must be a boolean.")
            operations.append(
                {
                    "method": ApiOperationMethod(method),
                    "path": path,
                    "operation_id": (
                        _safe_text(operation_id, max_length=120, field="operationId")
                        if operation_id and operation_id.strip()
                        else None
                    ),
                    "summary": (
                        _safe_text(summary, max_length=500, field="summary")
                        if summary and summary.strip()
                        else None
                    ),
                    "deprecated": deprecated,
                    "parameters": [
                        parameter.model_dump()
                        for parameter in _parse_parameters(raw_path_item, raw_operation)
                    ],
                }
            )
            if len(operations) > MAX_OPENAPI_OPERATIONS:
                raise InvalidInventoryDocument(
                    "OpenAPI operation count exceeds the supported limit."
                )

    if not operations:
        raise InvalidInventoryDocument("OpenAPI document contains no supported operations.")
    return spec_version, title, operations
