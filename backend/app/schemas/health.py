"""Health-check response contract."""

from typing import Literal

from pydantic import BaseModel


class DependencyChecks(BaseModel):
    """Individual dependency connectivity flags."""

    database: Literal["ok", "unavailable"]
    redis: Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    """Structured backend health response."""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    environment: str
    checks: DependencyChecks
