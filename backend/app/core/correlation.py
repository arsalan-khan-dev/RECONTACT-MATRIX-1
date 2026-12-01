"""Request correlation ID context and FastAPI middleware."""

import re
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from uuid import uuid4

import structlog
from fastapi import Request, Response

CORRELATION_HEADER = "X-Request-ID"
_VALID_CORRELATION_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")


def is_valid_correlation_id(value: str | None) -> bool:
    """Return True if an incoming correlation ID matches safe format and length bounds."""
    if not value:
        return False
    return bool(_VALID_CORRELATION_RE.fullmatch(value.strip()))


def normalize_or_generate_correlation_id(incoming: str | None) -> str:
    """Use validated incoming correlation ID or generate a fresh UUIDv4."""
    if incoming is not None:
        stripped = incoming.strip()
        if is_valid_correlation_id(stripped):
            return stripped
    return str(uuid4())


def get_correlation_id() -> str:
    """Return the active request correlation ID, or generate a fallback UUID."""
    current = _correlation_id_var.get()
    return current if current else str(uuid4())


async def correlation_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Bind a validated correlation ID to contextvars, request.state, logs, and response."""
    correlation_id = normalize_or_generate_correlation_id(
        request.headers.get(CORRELATION_HEADER)
    )
    token = _correlation_id_var.set(correlation_id)
    request.state.correlation_id = correlation_id
    structlog.contextvars.bind_contextvars(correlation_id=correlation_id)

    try:
        response = await call_next(request)
    finally:
        structlog.contextvars.unbind_contextvars("correlation_id")
        _correlation_id_var.reset(token)

    response.headers[CORRELATION_HEADER] = correlation_id
    return response
