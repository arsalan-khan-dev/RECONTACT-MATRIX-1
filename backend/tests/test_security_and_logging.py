"""Unit tests for password hashing, JWT tokens, and log secret redaction."""

from uuid import uuid4

import pytest

from app.core.exceptions import AuthenticationError
from app.core.logging import _redact_sensitive_values
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from tests.conftest import make_test_settings


def test_argon2_password_hashing_round_trip() -> None:
    """Argon2id hashes verify matching plaintext and reject mismatches."""
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert hashed.startswith("$argon2")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass123!", hashed) is False


def test_jwt_create_and_decode() -> None:
    """Signed JWT contains subject/role claims and rejects tampering."""
    settings = make_test_settings()
    user_id = uuid4()
    token, expires_in = create_access_token(subject=user_id, role="analyst", settings=settings)

    assert expires_in == 1800
    claims = decode_access_token(token, settings)
    assert claims["sub"] == str(user_id)
    assert claims["role"] == "analyst"
    assert claims["type"] == "access"

    with pytest.raises(AuthenticationError):
        decode_access_token(f"{token}tampered", settings)


def test_log_redaction_masks_sensitive_keys() -> None:
    """Sensitive keys in nested log payloads must be redacted."""
    event = {
        "event": "login_attempt",
        "email": "operator@recontact.local",
        "password": "SuperSecretPassword1",
        "nested": {
            "authorization": "Bearer abc.def.ghi",
            "api_key": "gemini-key-xyz",
            "safe_field": "visible",
        },
    }
    redacted = _redact_sensitive_values(None, "info", event)
    assert redacted["password"] == "[REDACTED]"
    assert redacted["nested"]["authorization"] == "[REDACTED]"
    assert redacted["nested"]["api_key"] == "[REDACTED]"
    assert redacted["nested"]["safe_field"] == "visible"
    assert redacted["email"] == "operator@recontact.local"
