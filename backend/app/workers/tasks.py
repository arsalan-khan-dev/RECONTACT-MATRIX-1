"""Allowlisted Celery health tasks.

No HTTP, DNS, subprocess, scanner, browser, credential, or target APIs are imported or used.
"""

from datetime import UTC, datetime

from app.core.correlation import is_valid_correlation_id
from app.workers.celery_app import HEALTH_TASK_NAME, celery_app, validate_task_name


def _safe_correlation_id(correlation_id: str | None) -> str | None:
    if not correlation_id:
        return None
    value = correlation_id.strip()
    return value if is_valid_correlation_id(value) else None


@celery_app.task(
    name=HEALTH_TASK_NAME,
    bind=False,
    ignore_result=True,
    soft_time_limit=5,
    time_limit=10,
)
def worker_health(
    correlation_id: str | None = None,
    **bounded_kwargs: str,
) -> dict[str, str | None]:
    """Return a bounded worker availability response; it performs no active execution."""
    validate_task_name(HEALTH_TASK_NAME)
    allowed = {"kind", "task_name", "queue_name"}
    unknown = set(bounded_kwargs) - allowed
    if unknown:
        raise ValueError("Health task received unrecognized fields.")
    if bounded_kwargs.get("task_name") not in (None, HEALTH_TASK_NAME):
        raise ValueError("Health task name mismatch.")
    if bounded_kwargs.get("kind") not in (None, "queue_health"):
        raise ValueError("Health task kind mismatch.")
    if bounded_kwargs.get("queue_name") not in (None, "recontact.queue"):
        raise ValueError("Health task queue mismatch.")
    return {
        "status": "ok",
        "task": HEALTH_TASK_NAME,
        "correlation_id": _safe_correlation_id(correlation_id),
        "timestamp": datetime.now(UTC).isoformat(),
    }


# Compatibility names for health-only callers and tests.
health_check = worker_health
health_task = worker_health
ping = worker_health
