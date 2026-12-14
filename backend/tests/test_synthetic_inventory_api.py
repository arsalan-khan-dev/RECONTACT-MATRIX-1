"""API tests for synthetic fixture-only asset and OpenAPI inventory."""

import json
from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ApiOperation,
    AssetImportBatch,
    AuditLog,
    DiscoveredAsset,
    InventoryDocumentFormat,
    InventoryOrigin,
    OpenApiImportBatch,
    ProtocolInventoryImport,
    Target,
)
from app.schemas.protocol_inventory import ProtocolInventoryImportRead
from tests.test_findings_and_evidence_api import _seed_assessment


def _asset_document(name: str = "Synthetic Inventory API") -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "assets": [
                {
                    "source_record_id": "fixture-api-001",
                    "name": name,
                    "asset_kind": "api",
                    "description": "Locally supplied synthetic asset fixture.",
                }
            ],
        }
    )


def _openapi_document(summary: str = "Read a synthetic record") -> str:
    template = """
openapi: 3.0.3
info:
  title: Synthetic Inventory API
  version: 1.0.0
security:
  - FixtureBearer: []
components:
  securitySchemes:
    FixtureBearer:
      type: http
      scheme: bearer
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
      summary: {summary}
      parameters:
        - name: page
          in: query
          schema:
            type: integer
      responses:
        "200":
          description: A local response schema
          content:
            application/json:
              schema:
                type: object
                properties:
                  items:
                    type: array
                    items:
                      type: string
        "401":
          description: Authentication metadata
        "403":
          description: Access-control metadata
    post:
      operationId: createRecord
      summary: Create a synthetic record
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                label:
                  type: string
      responses:
        "201":
          description: Created
"""
    return template.replace("{summary}", summary)


def test_synthetic_asset_and_openapi_inventory_are_local_and_idempotent(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    assessment, _, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="SyntheticInventory"
    )
    target = pg_session.get(Target, assessment.target_id)
    assert target is not None
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    denied_import = pg_client.post(
        f"/api/v1/targets/{target.id}/asset-imports",
        json={
            "source_name": "synthetic-assets",
            "document_format": "json",
            "document": _asset_document(),
        },
        headers=viewer_headers,
    )
    assert denied_import.status_code == 403

    asset_import = pg_client.post(
        f"/api/v1/targets/{target.id}/asset-imports",
        json={
            "source_name": "synthetic-assets",
            "document_format": "json",
            "document": _asset_document(),
        },
        headers=analyst_headers,
    )
    assert asset_import.status_code == 201
    assert asset_import.json()["origin"] == "synthetic_fixture"
    assert asset_import.json()["created_count"] == 1
    asset_batch_id = asset_import.json()["id"]

    asset_import_repeat = pg_client.post(
        f"/api/v1/targets/{target.id}/asset-imports",
        json={
            "source_name": "synthetic-assets",
            "document_format": "json",
            "document": _asset_document(),
        },
        headers=analyst_headers,
    )
    assert asset_import_repeat.status_code == 201
    assert asset_import_repeat.json()["created_count"] == 0
    assert asset_import_repeat.json()["linked_count"] == 1

    changed_source = pg_client.post(
        f"/api/v1/targets/{target.id}/asset-imports",
        json={
            "source_name": "synthetic-assets",
            "document_format": "json",
            "document": _asset_document(name="Changed Synthetic API"),
        },
        headers=analyst_headers,
    )
    assert changed_source.status_code == 409

    assets = pg_client.get(
        f"/api/v1/targets/{target.id}/assets",
        headers=viewer_headers,
    )
    assert assets.status_code == 200
    assert assets.json()["total"] == 1
    asset_id = assets.json()["items"][0]["id"]
    assert assets.json()["items"][0]["target_id"] == str(target.id)

    openapi_payload = {
        "source_name": "synthetic-openapi",
        "document_format": "yaml",
        "document": _openapi_document(),
    }
    openapi_import = pg_client.post(
        f"/api/v1/assets/{asset_id}/openapi-imports",
        json=openapi_payload,
        headers=analyst_headers,
    )
    assert openapi_import.status_code == 201
    assert openapi_import.json()["origin"] == "synthetic_fixture"
    assert openapi_import.json()["spec_version"] == "3.0.3"
    assert openapi_import.json()["total_operations"] == 2
    assert openapi_import.json()["created_count"] == 2

    operations = pg_client.get(
        f"/api/v1/targets/{target.id}/assets/{asset_id}/api-operations",
        headers=viewer_headers,
    )
    assert operations.status_code == 200
    assert operations.json()["total"] == 2
    get_operation = next(item for item in operations.json()["items"] if item["method"] == "get")
    assert get_operation["path"] == "/records/{recordId}"
    assert get_operation["summary"] == "Read a synthetic record"
    assert [parameter["name"] for parameter in get_operation["parameters"]] == [
        "recordId",
        "page",
    ]
    assert get_operation["auth_required"] is True
    assert get_operation["security_schemes"] == [{"name": "FixtureBearer", "type": "http:bearer"}]
    assert get_operation["documented_auth_responses"] == ["401", "403"]
    assert get_operation["parameters"][0]["schema"] == {"type": "string"}
    assert get_operation["response_schemas"][0]["schema"]["properties"]["items"]["items"] == {
        "type": "string"
    }
    post_operation = next(item for item in operations.json()["items"] if item["method"] == "post")
    assert post_operation["request_schemas"][0]["schema"]["properties"]["label"] == {
        "type": "string"
    }

    openapi_repeat = pg_client.post(
        f"/api/v1/assets/{asset_id}/openapi-imports",
        json={**openapi_payload, "source_name": "repeat-openapi"},
        headers=analyst_headers,
    )
    assert openapi_repeat.status_code == 201
    assert openapi_repeat.json()["created_count"] == 0
    assert openapi_repeat.json()["linked_count"] == 2

    changed_operation = pg_client.post(
        f"/api/v1/assets/{asset_id}/openapi-imports",
        json={
            **openapi_payload,
            "document": _openapi_document(summary="Changed operation metadata"),
        },
        headers=analyst_headers,
    )
    assert changed_operation.status_code == 409

    assert pg_session.get(AssetImportBatch, asset_batch_id) is not None
    assert pg_session.scalar(select(DiscoveredAsset.id).where(DiscoveredAsset.id == asset_id))
    assert pg_session.scalar(select(OpenApiImportBatch.id)) is not None
    assert len(list(pg_session.scalars(select(ApiOperation)))) == 2
    audits = list(
        pg_session.scalars(
            select(AuditLog).where(
                AuditLog.event_type.in_(("asset_import.completed", "openapi_import.completed"))
            )
        )
    )
    assert len(audits) == 4
    assert sum(entry.event_type == "asset_import.completed" for entry in audits) == 2
    assert sum(entry.event_type == "openapi_import.completed" for entry in audits) == 2
    assert all("document" not in entry.metadata_payload for entry in audits)
    assert all(
        "must-not-be-contacted.invalid" not in str(entry.metadata_payload) for entry in audits
    )


def test_inventory_rejects_non_local_or_malformed_fixture_data(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    assessment, _, analyst_token, _ = _seed_assessment(pg_session, name="InvalidInventory")
    target = pg_session.get(Target, assessment.target_id)
    assert target is not None
    headers = {"Authorization": f"Bearer {analyst_token}"}

    malformed_asset = pg_client.post(
        f"/api/v1/targets/{target.id}/asset-imports",
        json={
            "source_name": "bad-fixture",
            "document_format": "json",
            "document": json.dumps(
                {
                    "assets": [
                        {
                            "source_record_id": "asset-1",
                            "name": "https://example.invalid",
                            "asset_kind": "api",
                        }
                    ]
                }
            ),
        },
        headers=headers,
    )
    assert malformed_asset.status_code == 422

    malformed_format = pg_client.post(
        f"/api/v1/targets/{target.id}/asset-imports",
        json={
            "source_name": "bad-format",
            "document_format": "xml",
            "document": "<assets/>",
        },
        headers=headers,
    )
    assert malformed_format.status_code == 422

    no_assets = pg_client.get(
        f"/api/v1/targets/{target.id}/assets",
        headers=headers,
    )
    assert no_assets.status_code == 200
    assert no_assets.json()["total"] == 0


def test_protocol_fixture_import_persists_sanitized_inventory_and_static_findings(
    pg_client: TestClient,
    pg_session: Session,
) -> None:
    assessment, _, analyst_token, viewer_token = _seed_assessment(
        pg_session, name="ProtocolInventory"
    )
    target = pg_session.get(Target, assessment.target_id)
    assert target is not None
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    asset_import = pg_client.post(
        f"/api/v1/targets/{target.id}/asset-imports",
        headers=analyst_headers,
        json={
            "source_name": "protocol-assets",
            "document_format": "json",
            "document": _asset_document(),
        },
    )
    assert asset_import.status_code == 201
    asset_id = pg_client.get(
        f"/api/v1/targets/{target.id}/assets",
        headers=viewer_headers,
    ).json()["items"][0]["id"]

    fixture = {
        "schema_version": 1,
        "graphql_schema": ('"""fixture token=synthetic-marker""" type Query { status: String! }'),
        "websocket_endpoints": [
            {
                "path": "/ws/events",
                "transport": "ws",
                "authentication": "not_declared",
                "origin_policy": "wildcard",
                "subprotocols": [],
            }
        ],
    }
    denied = pg_client.post(
        f"/api/v1/assets/{asset_id}/protocol-fixture-imports",
        headers=viewer_headers,
        json={
            "source_name": "protocol-fixture",
            "document_format": "json",
            "document": json.dumps(fixture),
        },
    )
    assert denied.status_code == 403

    imported = pg_client.post(
        f"/api/v1/assets/{asset_id}/protocol-fixture-imports",
        headers=analyst_headers,
        json={
            "source_name": "protocol-fixture",
            "document_format": "json",
            "document": json.dumps(fixture),
        },
    )
    assert imported.status_code == 201
    result = imported.json()
    assert result["origin"] == "synthetic_fixture"
    assert result["graphql_type_count"] == 1
    assert result["graphql_field_count"] == 1
    assert result["websocket_endpoint_count"] == 1
    assert {item["rule_id"] for item in result["validation_findings"]} == {
        "websocket.cleartext_transport_declared",
        "websocket.authentication_not_declared",
        "websocket.origin_policy_needs_review",
    }
    assert "synthetic-marker" not in str(result)

    listed = pg_client.get(
        f"/api/v1/targets/{target.id}/assets/{asset_id}/protocol-inventory-imports",
        headers=viewer_headers,
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert pg_session.get(ProtocolInventoryImport, result["id"]) is not None
    audit = pg_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "protocol_inventory.imported")
    )
    assert audit is not None
    assert "synthetic-marker" not in str(audit.metadata_payload)
    assert "graphql_schema" not in audit.metadata_payload


def test_protocol_inventory_response_serializes_only_normalized_orm_fields() -> None:
    now = datetime.now(UTC)
    record = ProtocolInventoryImport(
        id=uuid4(),
        asset_id=uuid4(),
        source_name="protocol-fixture",
        document_format=InventoryDocumentFormat.JSON,
        origin=InventoryOrigin.SYNTHETIC_FIXTURE,
        document_sha256="a" * 64,
        graphql_type_count=1,
        graphql_field_count=1,
        websocket_endpoint_count=0,
        graphql_types=[
            {
                "name": "Query",
                "kind": "object",
                "fields": [{"name": "status", "type": "String!", "arguments": []}],
            }
        ],
        websocket_endpoints=[],
        validation_findings=[],
        submitted_by=uuid4(),
        created_at=now,
        updated_at=now,
    )

    response = ProtocolInventoryImportRead.model_validate(record)
    assert response.graphql_types[0].fields[0].name == "status"
    assert not hasattr(response, "graphql_schema")
