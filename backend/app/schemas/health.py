"""Health-check response contract."""

from typing import Literal

from pydantic import BaseModel


class DependencyChecks(BaseModel):
    """Individual dependency connectivity flags."""

    database: Literal["ok", "unavailable"]
    redis: Literal["ok", "unavailable"]
    report_storage: Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    """Structured backend health response."""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    environment: str
    checks: DependencyChecks


class LivenessResponse(BaseModel):
    """Process liveness contract; it intentionally excludes dependencies."""

    status: Literal["live"]
    service: str
    version: str
    environment: str


class ReadinessResponse(BaseModel):
    """Readiness contract for database, broker, and persistent report storage."""

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    environment: str
    checks: DependencyChecks
