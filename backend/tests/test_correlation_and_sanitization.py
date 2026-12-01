"""Unit tests for request correlation middleware and metadata sanitization."""

import io
import json
import logging

from fastapi.testclient import TestClient

from app.core.correlation import (
    CORRELATION_HEADER,
    is_valid_correlation_id,
    normalize_or_generate_correlation_id,
)
from app.core.logging import configure_logging, get_logger
from app.core.sanitization import (
    MAX_COLLECTION_ITEMS,
    MAX_METADATA_DEPTH,
    sanitize_mapping,
    sanitize_string,
)
from app.main import create_app
from tests.conftest import make_test_settings


def test_correlation_id_validation_and_generation() -> None:
    """Valid IDs are preserved; missing or unsafe IDs are replaced with UUIDv4."""
    assert is_valid_correlation_id("req-12345678_ab") is True
    assert is_valid_correlation_id("bad\nnewline") is False
    assert is_valid_correlation_id("short") is False
    assert is_valid_correlation_id("has spaces here") is False

    preserved = normalize_or_generate_correlation_id("client-corr-001")
    assert preserved == "client-corr-001"

    generated_from_invalid = normalize_or_generate_correlation_id("evil\r\nheader")
    assert generated_from_invalid != "evil\r\nheader"
    assert len(generated_from_invalid) == 36


def test_correlation_middleware_headers_and_structured_logs() -> None:
    """Middleware returns X-Request-ID and binds correlation_id into structlog."""
    stream = io.StringIO()
    settings = make_test_settings()
    app = create_app(settings_override=settings)
    configure_logging("INFO")
    logging.getLogger().handlers[0].stream = stream  # type: ignore[attr-defined]

    @app.get("/_test_corr")
    def _probe() -> dict[str, str]:
        get_logger("test.probe").info("probe_event")
        return {"ok": "true"}

    with TestClient(app) as client:
        # 1. Missing header -> generated UUID returned
        r1 = client.get("/_test_corr")
        assert r1.status_code == 200
        assert CORRELATION_HEADER in r1.headers
        assert len(r1.headers[CORRELATION_HEADER]) == 36

        # 2. Valid incoming header -> echoed back and logged
        r2 = client.get("/_test_corr", headers={CORRELATION_HEADER: "valid-req-id-999"})
        assert r2.status_code == 200
        assert r2.headers[CORRELATION_HEADER] == "valid-req-id-999"

        # 3. Invalid incoming header -> replaced, never echoed
        r3 = client.get("/_test_corr", headers={CORRELATION_HEADER: "bad value!@#"})
        assert r3.status_code == 200
        assert r3.headers[CORRELATION_HEADER] != "bad value!@#"

    log_lines = []
    for line in stream.getvalue().strip().splitlines():
        if line.startswith("{"):
            log_lines.append(json.loads(line))
    probe_logs = [entry for entry in log_lines if entry.get("event") == "probe_event"]
    assert any(entry.get("correlation_id") == "valid-req-id-999" for entry in probe_logs)


def test_sanitize_mapping_nested_lists_and_keys() -> None:
    """Sensitive keys are redacted across nested dicts and lists."""
    payload = {
        "email": "analyst@recontact.dev",
        "password": "PlaintextPassword1",
        "nested": {
            "access_token": "tok_123",
            "refresh_token": "ref_456",
            "cookie": "session=abc",
            "items": [
                {"api_key": "secret-key", "safe": "ok"},
                "Bearer super.secret.token",
            ],
        },
    }
    clean = sanitize_mapping(payload)
    assert clean["email"] == "analyst@recontact.dev"
    assert clean["password"] == "[REDACTED]"
    assert clean["nested"]["access_token"] == "[REDACTED]"
    assert clean["nested"]["refresh_token"] == "[REDACTED]"
    assert clean["nested"]["cookie"] == "[REDACTED]"
    assert clean["nested"]["items"][0]["api_key"] == "[REDACTED]"
    assert clean["nested"]["items"][0]["safe"] == "ok"
    assert clean["nested"]["items"][1] == "Bearer [REDACTED]"


def test_sanitize_string_scrubs_free_form_secrets() -> None:
    """Free-form strings redact Bearer, Basic, JWT, and inline key=value secrets."""
    jwt_sample = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.signaturepart"
    raw = (
        f"Header Authorization: Bearer abc.def.ghi and token={jwt_sample} "
        "and password=MySecret99 Basic dXNlcjpwYXNz"
    )
    cleaned = sanitize_string(raw)
    assert "abc.def.ghi" not in cleaned
    assert jwt_sample not in cleaned
    assert "MySecret99" not in cleaned
    assert "dXNlcjpwYXNz" not in cleaned
    assert "Bearer [REDACTED]" in sanitize_string("Header: Bearer abc.def.ghi")
    assert "Basic [REDACTED]" in cleaned


def test_sanitize_mapping_enforces_depth_item_and_size_limits() -> None:
    """Deep nesting, oversized lists, and huge payloads are bounded safely."""
    deep: dict[str, object] = {"leaf": "ok"}
    for _ in range(MAX_METADATA_DEPTH + 3):
        deep = {"child": deep}

    bounded = sanitize_mapping(deep)
    cursor: object = bounded
    for _ in range(MAX_METADATA_DEPTH + 1):
        assert isinstance(cursor, dict)
        cursor = cursor["child"]
    assert cursor == "[TRUNCATED_DEPTH]"

    many_items = {"arr": list(range(MAX_COLLECTION_ITEMS + 10))}
    clean_items = sanitize_mapping(many_items)
    assert len(clean_items["arr"]) == MAX_COLLECTION_ITEMS + 1
    assert clean_items["arr"][-1] == "[TRUNCATED_ITEMS]"

    huge = {f"k{i}": "x" * 300 for i in range(40)}
    clean_huge = sanitize_mapping(huge)
    assert clean_huge["_truncated"] is True
    assert clean_huge["reason"] == "metadata_size_limit_exceeded"
