import httpx

from app.services.assessment_check_engine import (
    run_openapi_metadata_checks,
    run_web_response_checks,
)


def test_web_check_engine_normalizes_bounded_response_observations() -> None:
    request = httpx.Request("GET", "http://controlled-fixture:8081/web/config")
    response = httpx.Response(
        200,
        request=request,
        headers={
            "Allow": "GET, HEAD, OPTIONS",
            "Server": "fixture-server",
            "Set-Cookie": "fixture_session=controlled-local-only",
        },
    )

    results = run_web_response_checks(response)
    ids = {item.check_id for item in results}

    assert "web.security_headers.missing" in ids
    assert "web.cookie_attributes.incomplete" in ids
    assert "web.content_type.missing" in ids
    assert "web.information_disclosure.technology_headers" in ids
    assert all(item.check_version == "1.0" for item in results)
    assert all(item.observed_at for item in results)


def test_openapi_check_engine_reports_metadata_only_authentication() -> None:
    document = {
        "openapi": "3.1.0",
        "paths": {
            "/users": {
                "get": {
                    "responses": {"200": {"description": "ok"}},
                }
            }
        },
    }

    results = run_openapi_metadata_checks(
        document,
        affected_url="http://controlled-fixture:8081/api/openapi.json",
    )

    assert len(results) == 1
    assert results[0].check_id == "rest.openapi.security_schemes_missing"
    assert "Runtime authentication was not tested" in results[0].summary


def test_openapi_check_engine_respects_top_level_security_inheritance() -> None:
    document = {
        "openapi": "3.1.0",
        "components": {
            "securitySchemes": {"FixtureBearer": {"type": "http", "scheme": "bearer"}}
        },
        "security": [{"FixtureBearer": []}],
        "paths": {
            "/health": {
                "get": {
                    "security": [],
                    "responses": {"200": {"description": "ok"}},
                }
            },
            "/records/{recordId}": {
                "get": {
                    "responses": {"200": {"description": "ok"}},
                }
            },
        },
    }

    results = run_openapi_metadata_checks(
        document,
        affected_url="http://controlled-fixture:8081/api/openapi.json",
    )

    assert results == []
