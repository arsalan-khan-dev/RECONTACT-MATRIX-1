from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.services.assessment_capability_contract import (
    AssessmentContext,
    CapabilityManifest,
    validate_context_record,
)


def _context(**overrides: object) -> AssessmentContext:
    now = datetime.now(UTC)
    values: dict[str, object] = {
        "assessment_id": uuid4(),
        "target_id": uuid4(),
        "authorization_id": uuid4(),
        "authorization_status": "approved",
        "authorization_valid_from": now - timedelta(minutes=5),
        "authorization_valid_until": now + timedelta(hours=1),
        "scope_policy_id": uuid4(),
        "scope_policy_version": 1,
        "scope_policy_status": "active",
        "scope_policy_expires_at": now + timedelta(hours=1),
        "approved_profile_id": "read-only-v1",
        "approved_profile_version": 1,
        "correlation_id": "test-correlation",
    }
    values.update(overrides)
    return AssessmentContext.model_validate(values)


def test_context_record_fails_closed_for_expired_authorization() -> None:
    now = datetime.now(UTC)
    context = _context(authorization_valid_until=now - timedelta(seconds=1))

    allowed, reasons = validate_context_record(context, now=now)

    assert not allowed
    assert reasons == ("authorization_expired",)


def test_context_record_requires_active_scope_policy() -> None:
    context = _context(scope_policy_status="revoked")

    allowed, reasons = validate_context_record(context, now=datetime.now(UTC))

    assert not allowed
    assert reasons == ("scope_policy_not_active",)


def test_capability_manifest_bounds_controls_and_has_no_execution_contract() -> None:
    manifest = CapabilityManifest(
        capability_id="offline-metadata-review",
        version="1",
        safety_class="read_only",
        supports_cancellation=True,
        maximum_duration_seconds=60,
        maximum_requests_per_second=1,
    )

    assert manifest.maximum_requests_per_second == 1
    assert not hasattr(manifest, "execute")
    with pytest.raises(ValueError):
        CapabilityManifest(
            capability_id="unbounded-test",
            version="1",
            safety_class="non_destructive",
            supports_cancellation=False,
            maximum_duration_seconds=3601,
            maximum_requests_per_second=100,
        )
