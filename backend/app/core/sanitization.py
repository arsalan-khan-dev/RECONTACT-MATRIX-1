"""Centralized sanitization and redaction for logs and audit metadata."""

import json
import re
from typing import Any

SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "credential",
    "private_key",
    "jwt",
    "session_id",
    "raw_body",
    "request_body",
)

_BEARER_RE = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]+")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b")
_INLINE_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|access_token|refresh_token|api_key|apikey|"
    r"authorization|cookie)\s*([:=])\s*([^\s,;\"']+)"
)

MAX_METADATA_DEPTH = 5
MAX_COLLECTION_ITEMS = 50
MAX_STRING_LENGTH = 500
MAX_METADATA_BYTES = 8192


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(fragment in lowered for fragment in SENSITIVE_KEY_FRAGMENTS)


def sanitize_string(value: str, *, max_length: int = MAX_STRING_LENGTH) -> str:
    """Scrub embedded tokens, credentials, and inline secret patterns from strings."""
    cleaned = _BEARER_RE.sub(lambda m: f"{m.group(1)} [REDACTED]", value)
    cleaned = _JWT_RE.sub("[REDACTED_JWT]", cleaned)
    cleaned = _INLINE_SECRET_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]",
        cleaned,
    )
    if len(cleaned) > max_length:
        return f"{cleaned[:max_length]}...[TRUNCATED]"
    return cleaned


def _sanitize_value(value: Any, *, depth: int, max_depth: int) -> Any:
    if depth > max_depth:
        return "[TRUNCATED_DEPTH]"

    if value is None or isinstance(value, bool | int | float):
        return value

    if isinstance(value, str):
        return sanitize_string(value)

    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for idx, (k, v) in enumerate(value.items()):
            if idx >= MAX_COLLECTION_ITEMS:
                result["_truncated_items"] = True
                break
            key_str = str(k)
            if _is_sensitive_key(key_str):
                result[key_str] = "[REDACTED]"
            else:
                result[key_str] = _sanitize_value(v, depth=depth + 1, max_depth=max_depth)
        return result

    if isinstance(value, list | tuple | set):
        items = list(value)
        sanitized_list = [
            _sanitize_value(item, depth=depth + 1, max_depth=max_depth)
            for item in items[:MAX_COLLECTION_ITEMS]
        ]
        if len(items) > MAX_COLLECTION_ITEMS:
            sanitized_list.append("[TRUNCATED_ITEMS]")
        return sanitized_list

    return sanitize_string(str(value))


def sanitize_mapping(
    data: dict[str, Any],
    *,
    max_depth: int = MAX_METADATA_DEPTH,
    max_bytes: int | None = MAX_METADATA_BYTES,
) -> dict[str, Any]:
    """Recursively sanitize a dictionary for safe logging or audit persistence."""
    sanitized = _sanitize_value(data, depth=0, max_depth=max_depth)
    if not isinstance(sanitized, dict):
        return {}

    try:
        encoded = json.dumps(sanitized, default=str)
    except (TypeError, ValueError):
        return {"_truncated": True, "reason": "unserializable_metadata"}

    if max_bytes is not None and len(encoded.encode("utf-8")) > max_bytes:
        return {
            "_truncated": True,
            "reason": "metadata_size_limit_exceeded",
            "max_bytes": max_bytes,
        }
    return sanitized
