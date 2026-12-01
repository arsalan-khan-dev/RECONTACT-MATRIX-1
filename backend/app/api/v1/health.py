"""System health endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.db.session import check_database_health, check_redis_health
from app.schemas.health import DependencyChecks, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Check API, PostgreSQL, and Redis availability."""
    db_ok = check_database_health()
    redis_ok = check_redis_health()
    overall = "healthy" if (db_ok and redis_ok) else "degraded"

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
        ),
    )
