from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.hostnames import normalize_exact_hostname, normalize_exact_hostnames
from app.schemas.scope_policy import ScopePolicyCreate
from app.schemas.security_intelligence import AuthorizationCreate


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Example.COM", "example.com"),
        ("bücher.example", "xn--bcher-kva.example"),
        ("  api.example.com  ", "api.example.com"),
    ],
)
def test_normalize_exact_hostname(raw: str, expected: str) -> None:
    assert normalize_exact_hostname(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "example.com.",
        ".example.com",
        "example..com",
        "https://example.com",
        "example.com/path",
        "*.example.com",
        "example.com:443",
        "127.0.0.1",
        "2001:db8::1",
        "singlelabel",
        "example.123",
        "example\u3002com",
    ],
)
def test_rejects_non_exact_or_ambiguous_hostname(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_exact_hostname(raw)


def test_hostname_list_rejects_duplicates_after_canonicalization() -> None:
    with pytest.raises(ValueError, match="unique"):
        normalize_exact_hostnames(["Example.com", "example.com"], min_items=1)


def test_authorization_schema_normalizes_hosts_and_rejects_document_or_url_fields() -> None:
    payload = AuthorizationCreate(
        authorization_reference="AUTH-123",
        authorized_party="Example Security Team",
        purpose="Confirm authorized configuration scope.",
        authorized_hostnames=["Example.COM"],
        evidence_metadata={"type": "contract", "sha256": "A" * 64},
        valid_from=datetime.now(UTC),
        valid_until=datetime.now(UTC) + timedelta(days=1),
    )
    assert payload.authorized_hostnames == ["example.com"]
    assert payload.evidence_metadata.sha256 == "a" * 64

    with pytest.raises(ValidationError):
        AuthorizationCreate(
            authorization_reference="AUTH-123",
            authorized_party="Example Security Team",
            purpose="Confirm authorized configuration scope.",
            authorized_hostnames=["example.com"],
            evidence_metadata={"type": "authorization_letter", "url": "https://example.com/doc"},
            valid_from=datetime.now(UTC),
            valid_until=datetime.now(UTC) + timedelta(days=1),
        )


def test_local_fixture_consent_is_bound_to_the_builtin_fixture() -> None:
    now = datetime.now(UTC)
    payload = AuthorizationCreate(
        authorization_reference="CHAT-CONSENT-20261214",
        evidence_reference="chat-approval-20261214",
        authorized_party="ReconTact built-in controlled fixture",
        purpose="Bounded read-only assessment of the built-in fixture.",
        authorized_hostnames=["controlled-fixture"],
        evidence_metadata={"type": "local_fixture_consent"},
        valid_from=now,
        valid_until=now + timedelta(days=1),
    )
    assert payload.authorized_hostnames == ["controlled-fixture"]

    with pytest.raises(ValidationError):
        AuthorizationCreate(
            authorization_reference="CHAT-CONSENT-20261214",
            evidence_reference="chat-approval-20261214",
            authorized_party="ReconTact built-in controlled fixture",
            purpose="Bounded read-only assessment of the built-in fixture.",
            authorized_hostnames=["example.org"],
            evidence_metadata={"type": "local_fixture_consent"},
            valid_from=now,
            valid_until=now + timedelta(days=1),
        )

    with pytest.raises(ValidationError):
        AuthorizationCreate(
            authorization_reference="CHAT-CONSENT-20261214",
            authorized_party="ReconTact built-in controlled fixture",
            purpose="Bounded read-only assessment of the built-in fixture.",
            authorized_hostnames=["controlled-fixture"],
            evidence_metadata={"type": "local_fixture_consent"},
            valid_from=now,
            valid_until=now + timedelta(days=1),
        )


def test_scope_policy_legacy_payload_defaults_to_empty_exact_hostname_list() -> None:
    payload = ScopePolicyCreate(
        allowed_lab_identifiers=["mock-api:8080"],
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    assert payload.allowed_hostnames == []
