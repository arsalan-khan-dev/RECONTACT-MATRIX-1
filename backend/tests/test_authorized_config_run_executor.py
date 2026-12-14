"""Persistence-shaping tests for authorized HTTPS configuration results."""

from uuid import uuid4

import pytest

from app.schemas.assessment_run import AssessmentRunCreate
from app.services.authorized_config_contract import (
    authorized_config_run_payload,
    validate_authorized_config_run_payload,
)
from app.services.authorized_config_run_executor import _finding_observations


def _result() -> dict[str, object]:
    return {
        "adapter_id": "authorized.https-config.v1",
        "provenance": "passive_https_configuration",
        "hostname": "example.org",
        "request_count": 1,
        "network_interaction": True,
        "observed_at": "2026-12-07T10:00:00+00:00",
        "observations": {
            "status": {"code": 200},
            "tls_certificate": {
                "valid": True,
                "hostname_match": True,
                "not_before": "2026-01-01T00:00:00+00:00",
                "not_after": "2027-01-01T00:00:00+00:00",
            },
            "headers": {
                "content-security-policy": {"present": False},
                "strict-transport-security": {
                    "present": False,
                    "max_age_seconds": None,
                    "include_subdomains": False,
                    "preload": False,
                },
                "referrer-policy": {"present": True},
                "x-content-type-options": {"present": True},
                "x-frame-options": {"present": True},
                "permissions-policy": {"present": True},
            },
            "cookies": [{"secure": False, "httponly": False, "samesite": None}],
        },
    }


def test_authorized_config_observations_are_evidence_backed_and_redacted() -> None:
    records = _finding_observations(_result(), "example.org", uuid4())

    assert records[0]["category"] == "confirmed_configuration_observation"
    assert records[0]["confidence"] == "confirmed"
    assert all(record["severity"] == "info" for record in records)
    concerns = [
        record
        for record in records
        if record["category"] == "potential_configuration_concern"
    ]
    assert len(concerns) == 5
    assert all(record["confidence"] == "tentative" for record in concerns)
    evidence = "\n".join(str(record["evidence_description"]) for record in records)
    assert "example.org" in evidence
    assert "Set-Cookie" not in evidence
    assert "session=" not in evidence
    assert len({record["source_record_id"] for record in records}) == len(records)


def test_authorized_config_observations_reject_invalid_adapter_result_shape() -> None:
    result = _result()
    result["observations"] = {"status": {"code": "200"}}

    with pytest.raises(ValueError, match="invalid observations"):
        _finding_observations(result, "example.org", uuid4())


def test_authorized_config_run_rejects_synthetic_fixture_overrides() -> None:
    with pytest.raises(ValueError, match="cannot include synthetic fixture fields"):
        AssessmentRunCreate(
            execution_mode="authorized_config",
            synthetic_fixture_id="user-controlled",
        )


def test_authorized_config_dispatch_payload_is_fixed_and_canonical() -> None:
    payload = authorized_config_run_payload(
        run_id=uuid4(),
        workspace_id=uuid4(),
        plan_hash="a" * 64,
        hostname="example.org",
        correlation_id="config-run-001",
        attempt_number=1,
    )
    assert set(payload) == {
        "run_id",
        "workspace_id",
        "plan_hash",
        "hostname",
        "correlation_id",
        "attempt_number",
    }
    assert validate_authorized_config_run_payload(payload) == payload

    with pytest.raises(ValueError):
        validate_authorized_config_run_payload({**payload, "command": "whoami"})
    with pytest.raises(ValueError):
        authorized_config_run_payload(
            run_id=uuid4(),
            workspace_id=uuid4(),
            plan_hash="a" * 64,
            hostname="https://example.org/",
            correlation_id="config-run-002",
            attempt_number=1,
        )
