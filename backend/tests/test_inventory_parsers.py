"""Unit tests for local-only inventory document parsing."""

import json

import pytest

from app.models.synthetic_inventory import InventoryDocumentFormat
from app.schemas.synthetic_inventory import ApiOperationParameterRead
from app.services.inventory_parsers import (
    InvalidInventoryDocument,
    load_local_document,
    parse_asset_fixture,
    parse_openapi_fixture,
)
from app.services.protocol_inventory_parsers import parse_protocol_fixture


def test_asset_fixture_accepts_only_safe_local_metadata() -> None:
    fixture = parse_asset_fixture(
        json.dumps(
            {
                "schema_version": 1,
                "assets": [
                    {
                        "source_record_id": "asset-001",
                        "name": "Synthetic API",
                        "asset_kind": "api",
                    }
                ],
            }
        ),
        InventoryDocumentFormat.JSON,
    )

    assert fixture.assets[0].name == "Synthetic API"
    with pytest.raises(InvalidInventoryDocument):
        parse_asset_fixture(
            json.dumps(
                {
                    "assets": [
                        {
                            "source_record_id": "asset-002",
                            "name": "https://example.invalid",
                            "asset_kind": "api",
                        }
                    ]
                }
            ),
            InventoryDocumentFormat.JSON,
        )
    with pytest.raises(InvalidInventoryDocument):
        parse_asset_fixture(
            json.dumps(
                {
                    "schema_version": 1,
                    "assets": [
                        {
                            "source_record_id": "asset-003",
                            "name": "Synthetic API",
                            "asset_kind": "api",
                            "description": (
                                "GET /records HTTP/1.1\nAuthorization: Bearer local-secret"
                            ),
                        }
                    ],
                }
            ),
            InventoryDocumentFormat.JSON,
        )


def test_openapi_parser_extracts_operations_and_ignores_server_urls() -> None:
    version, title, operations = parse_openapi_fixture(
        """
openapi: 3.1.0
info:
  title: Synthetic Inventory API
  version: 1.0.0
servers:
  - url: https://must-not-be-contacted.invalid
paths:
  /records/{recordId}:
    parameters:
      - name: recordId
        in: path
        required: true
        schema:
          type: string
    get:
      operationId: readRecord
      summary: Read a synthetic record
      parameters:
        - name: page
          in: query
          schema:
            type: integer
    trace:
      operationId: excludedMethod
""",
        InventoryDocumentFormat.YAML,
    )

    assert (version, title) == ("3.1.0", "Synthetic Inventory API")
    assert len(operations) == 1
    assert operations[0]["method"].value == "get"
    assert operations[0]["path"] == "/records/{recordId}"
    assert operations[0]["parameters"] == [
        {
            "name": "recordId",
            "location": "path",
            "required": True,
            "schema_type": "string",
            "schema": {"type": "string"},
        },
        {
            "name": "page",
            "location": "query",
            "required": False,
            "schema_type": "integer",
            "schema": {"type": "integer"},
        },
    ]
    assert operations[0]["auth_required"] is False
    assert operations[0]["security_declared"] is False


def test_openapi_parser_normalizes_methods_schemas_and_security_metadata() -> None:
    _, _, operations = parse_openapi_fixture(
        json.dumps(
            {
                "openapi": "3.1.0",
                "info": {"title": "Metadata fixture", "version": "1"},
                "security": [{"FixtureBearer": []}],
                "components": {
                    "securitySchemes": {"FixtureBearer": {"type": "http", "scheme": "bearer"}}
                },
                "paths": {
                    "/records": {
                        "get": {
                            "security": [],
                            "responses": {"200": {"description": "public"}},
                        },
                        "post": {
                            "requestBody": {
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "required": ["name"],
                                            "properties": {
                                                "name": {"type": "string", "format": "uuid"},
                                                "secret": {
                                                    "type": "string",
                                                    "default": "must-not-be-retained",
                                                    "example": "must-not-be-retained",
                                                },
                                            },
                                        }
                                    }
                                }
                            },
                            "responses": {
                                "201": {
                                    "description": "created",
                                    "content": {
                                        "application/json": {
                                            "schema": {"$ref": "#/components/schemas/Record"}
                                        }
                                    },
                                },
                                "401": {"description": "auth"},
                                "403": {"description": "access"},
                            },
                        },
                    }
                },
            }
        ),
        InventoryDocumentFormat.JSON,
    )

    public, protected = operations
    assert public["method"].value == "get"
    assert public["security_declared"] is True
    assert public["auth_required"] is False
    assert protected["method"].value == "post"
    assert protected["auth_required"] is True
    assert protected["security_requirements"] == [["FixtureBearer"]]
    assert protected["security_schemes"] == [{"name": "FixtureBearer", "type": "http:bearer"}]
    assert protected["documented_auth_responses"] == ["401", "403"]
    assert protected["request_schemas"][0]["schema"]["properties"]["name"] == {
        "type": "string",
        "format": "uuid",
    }
    assert protected["response_schemas"][0]["schema"] == {
        "reference": "#/components/schemas/Record"
    }
    assert "must-not-be-retained" not in json.dumps(protected)


def test_openapi_schema_external_references_are_rejected_without_resolution() -> None:
    with pytest.raises(InvalidInventoryDocument):
        parse_openapi_fixture(
            json.dumps(
                {
                    "openapi": "3.0.3",
                    "info": {"title": "Fixture", "version": "1"},
                    "paths": {
                        "/records": {
                            "get": {
                                "responses": {
                                    "200": {
                                        "description": "response",
                                        "content": {
                                            "application/json": {
                                                "schema": {
                                                    "$ref": "https://external.invalid/schema.json"
                                                }
                                            }
                                        },
                                    }
                                }
                            }
                        }
                    },
                }
            ),
            InventoryDocumentFormat.JSON,
        )


def test_openapi_parser_preserves_supported_methods_and_rejects_bad_security_shape() -> None:
    document = {
        "openapi": "3.0.3",
        "info": {"title": "Method fixture", "version": "1"},
        "paths": {
            "/method-check": {
                method: {"responses": {"204": {"description": "metadata"}}}
                for method in ("get", "head", "options", "post", "put", "patch", "delete")
            }
        },
    }
    _, _, operations = parse_openapi_fixture(
        json.dumps(document),
        InventoryDocumentFormat.JSON,
    )
    assert [operation["method"].value for operation in operations] == [
        "get",
        "head",
        "options",
        "post",
        "put",
        "patch",
        "delete",
    ]

    document["security"] = None
    with pytest.raises(InvalidInventoryDocument):
        parse_openapi_fixture(json.dumps(document), InventoryDocumentFormat.JSON)


def test_parameter_schema_metadata_uses_openapi_schema_response_key() -> None:
    parameter = ApiOperationParameterRead.model_validate(
        {
            "name": "recordId",
            "location": "path",
            "required": True,
            "schema_type": "string",
            "schema": {"type": "string"},
        }
    )
    assert parameter.model_dump(by_alias=True)["schema"] == {"type": "string"}


@pytest.mark.parametrize(
    "document",
    [
        "document: &shared {value: 1}\ncopy: *shared",
        "first: 1\nfirst: 2",
    ],
)
def test_yaml_aliases_and_duplicate_keys_are_rejected(document: str) -> None:
    with pytest.raises(InvalidInventoryDocument):
        load_local_document(document, InventoryDocumentFormat.YAML)


def test_external_openapi_path_references_are_not_resolved() -> None:
    with pytest.raises(InvalidInventoryDocument):
        parse_openapi_fixture(
            json.dumps(
                {
                    "openapi": "3.0.3",
                    "info": {"title": "Synthetic fixture", "version": "1"},
                    "paths": {"/records": {"$ref": "https://example.invalid/path.json"}},
                }
            ),
            InventoryDocumentFormat.JSON,
        )


def test_json_duplicate_keys_and_large_documents_are_rejected() -> None:
    with pytest.raises(InvalidInventoryDocument):
        load_local_document('{"assets":[],"assets":[]}', InventoryDocumentFormat.JSON)
    with pytest.raises(InvalidInventoryDocument):
        load_local_document(
            " " * 262_145,
            InventoryDocumentFormat.JSON,
        )
    with pytest.raises(InvalidInventoryDocument):
        load_local_document(
            "[" * 1_200 + "0" + "]" * 1_200,
            InventoryDocumentFormat.JSON,
        )


def test_protocol_fixture_inventories_graphql_and_flags_only_declared_websocket_metadata() -> None:
    types, endpoints, findings, field_count = parse_protocol_fixture(
        json.dumps(
            {
                "schema_version": 1,
                "graphql_schema": (
                    '"""Documentation not retained."""\n'
                    "type Query { status: String! items(limit: Int): [Item!]! }\n"
                    "type Item { id: ID! name: String! }"
                ),
                "websocket_endpoints": [
                    {
                        "path": "/ws/events",
                        "transport": "ws",
                        "authentication": "not_declared",
                        "origin_policy": "wildcard",
                        "subprotocols": ["events.v1"],
                    }
                ],
            }
        ),
        InventoryDocumentFormat.JSON,
    )

    assert [item["name"] for item in types] == ["Query", "Item"]
    assert types[0]["fields"][1] == {
        "name": "items",
        "type": "[Item!]!",
        "arguments": [{"name": "limit", "type": "Int"}],
    }
    assert field_count == 4
    assert endpoints[0]["path"] == "/ws/events"
    assert {item["rule_id"] for item in findings} == {
        "websocket.cleartext_transport_declared",
        "websocket.authentication_not_declared",
        "websocket.origin_policy_needs_review",
    }
    assert all("Documentation" not in str(item) for item in types + findings)


@pytest.mark.parametrize(
    "fixture",
    [
        {
            "schema_version": 1,
            "graphql_schema": "query Leak { password }",
            "websocket_endpoints": [],
        },
        {
            "schema_version": 1,
            "graphql_schema": "type Query { status: String! }",
            "websocket_endpoints": [
                {
                    "path": "wss://remote.invalid/socket",
                    "transport": "wss",
                    "authentication": "required",
                    "origin_policy": "same_origin",
                }
            ],
        },
        {
            "schema_version": 1,
            "graphql_schema": "type Query { status: MissingType }",
            "websocket_endpoints": [],
        },
        {
            "schema_version": 1,
            "graphql_schema": (
                '"""schema docs https://remote.invalid/schema""" type Query { status: String! }'
            ),
            "websocket_endpoints": [],
        },
    ],
)
def test_protocol_fixture_rejects_executable_invalid_or_remote_data(
    fixture: dict[str, object],
) -> None:
    with pytest.raises(InvalidInventoryDocument):
        parse_protocol_fixture(json.dumps(fixture), InventoryDocumentFormat.JSON)


def test_protocol_fixture_enforces_graphql_type_bound() -> None:
    schema = "type Query { status: String! } " + " ".join(
        f"scalar FixtureType{index}" for index in range(200)
    )
    with pytest.raises(InvalidInventoryDocument):
        parse_protocol_fixture(
            json.dumps(
                {
                    "schema_version": 1,
                    "graphql_schema": schema,
                    "websocket_endpoints": [],
                }
            ),
            InventoryDocumentFormat.JSON,
        )
