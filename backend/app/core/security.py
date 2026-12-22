"""Password hashing (Argon2id) and JWT token helpers."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_access_token(
    *,
    subject: UUID,
    role: str,
    auth_version: int = 1,
    settings: Settings,
) -> tuple[str, int]:
    """Generate a signed JWT access token and return (token, expires_in_seconds)."""
    now = datetime.now(UTC)
    expires_delta = timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    expires_at = now + expires_delta

    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "auth_version": auth_version,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and validate an access JWT token."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "type", "auth_version"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    if payload.get("type") != "access":
        raise AuthenticationError("Invalid token type.")
    return payload
