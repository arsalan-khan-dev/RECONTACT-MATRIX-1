"""Unit tests for local-only inventory document parsing."""

import json

import pytest

from app.models.synthetic_inventory import InventoryDocumentFormat
from app.services.inventory_parsers import (
    InvalidInventoryDocument,
    load_local_document,
    parse_asset_fixture,
    parse_openapi_fixture,
)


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
        {"name": "recordId", "location": "path", "required": True, "schema_type": "string"},
        {"name": "page", "location": "query", "required": False, "schema_type": "integer"},
    ]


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
