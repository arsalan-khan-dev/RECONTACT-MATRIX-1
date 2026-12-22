"""System health endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.config import Settings, get_settings
from app.db.session import (
    check_database_health,
    check_redis_health,
    check_report_storage_health,
)
from app.schemas.health import (
    DependencyChecks,
    HealthResponse,
    LivenessResponse,
    ReadinessResponse,
)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(
    response: Response,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Backward-compatible readiness summary for existing probes and dashboards."""
    settings = getattr(request.app.state, "settings", settings)
    db_ok = check_database_health()
    redis_ok = check_redis_health(settings)
    storage_ok = check_report_storage_health(settings)
    redis_required = settings.QUEUE_REQUIRE_REDIS
    overall = (
        "healthy"
        if db_ok and storage_ok and (redis_ok or not redis_required)
        else "degraded"
    )

    if overall != "healthy":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status=overall,
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        checks=DependencyChecks(
            database="ok" if db_ok else "unavailable",
            redis="ok" if redis_ok else "unavailable",
            report_storage="ok" if storage_ok else "unavailable",
        ),
    )


@router.get("/health/live", response_model=LivenessResponse)
@router.get("/live", response_model=LivenessResponse, include_in_schema=False)
def get_liveness(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LivenessResponse:
    """Liveness is process-only and must remain available during dependency outages."""
    settings = getattr(request.app.state, "settings", settings)
    return LivenessResponse(
        status="live",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
    )


@router.get("/health/ready", response_model=ReadinessResponse)
@router.get("/ready", response_model=ReadinessResponse, include_in_schema=False)
def get_readiness(
    response: Response,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReadinessResponse:
    """Readiness reports database, required Redis, and report-storage availability."""
    settings = getattr(request.app.state, "settings", settings)
    db_ok = check_database_health()
    redis_ok = check_redis_health(settings)
    storage_ok = check_report_storage_health(settings)
    ready = db_ok and storage_ok and (redis_ok or not settings.QUEUE_REQUIRE_REDIS)

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if ready else "not_ready",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        checks=DependencyChecks(
            database="ok" if db_ok else "unavailable",
            redis="ok" if redis_ok else "unavailable",
            report_storage="ok" if storage_ok else "unavailable",
        ),
    )
