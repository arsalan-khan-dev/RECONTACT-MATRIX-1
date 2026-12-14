"""Tests for the canonical deterministic REST fixture assessor."""

from app.models.synthetic_inventory import InventoryDocumentFormat
from app.schemas.rest_assessment import (
    CorsConfigurationFixture,
    ErrorResponseFixture,
    RateLimitConfigurationFixture,
    RestAssessmentFixture,
    TlsConfigurationFixture,
)
from app.services.rest_assessment_service import assess_rest_fixture

OPENAPI = """{
  "openapi": "3.1.0",
  "info": {"title": "Fixture", "version": "1"},
  "paths": {
    "/users/{id}": {
      "get": {"responses": {"200": {"description": "ok"}}},
      "post": {"responses": {"200": {"description": "ok"}}}
    }
  }
}"""


def test_canonical_fixture_assessment_distinguishes_unverified_evidence() -> None:
    fixture = RestAssessmentFixture(
        response_headers=["content-type"],
        cors=CorsConfigurationFixture(
            allow_origins=["*"],
            allow_credentials=False,
        ),
        tls=TlsConfigurationFixture(
            https_enforced=False,
            minimum_version="TLS1.2",
        ),
        rate_limiting=RateLimitConfigurationFixture(configured=False),
        error_responses=[
            ErrorResponseFixture(status_code=500, body="Werkzeug debugger traceback")
        ],
    )

    result = assess_rest_fixture(
        OPENAPI,
        InventoryDocumentFormat.JSON,
        fixture,
    )

    rule_ids = {item["rule_id"] for item in result["findings"]}
    assert "rest.openapi_auth_not_declared" in rule_ids
    assert "rest.security_headers_missing" in rule_ids
    assert "rest.cors_wildcard_origin" in rule_ids
    assert "rest.tls_https_not_enforced" in rule_ids
    assert "rest.rate_limiting_not_configured" in rule_ids
    assert "rest.error_response_discloses_details" in rule_ids
    assert result["assessment_mode"] == "static_fixture_only"
    assert result["live_requests_made"] is False
    assert all(item["verification_status"] == "unverified" for item in result["findings"])
