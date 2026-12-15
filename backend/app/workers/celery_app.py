"""Configured Celery application for ReconTact Matrix queue infrastructure."""

from celery import Celery
from kombu import Exchange, Queue

from app.core.config import Settings, get_settings
from app.services.assessment_adapters import LOCAL_TASK_NAME
from app.services.authorized_config_contract import AUTHORIZED_CONFIG_TASK_NAME
from app.services.authorized_live_contract import AUTHORIZED_LIVE_TASK_NAME
from app.services.synthetic_worker_profiles import SYNTHETIC_RUN_TASK_NAME

HEALTH_QUEUE = "recontact.queue"
HEALTH_TASK_NAME = "worker.health"
OUTBOX_DISPATCH_TASK_NAME = "worker.dispatch_outbox"
HEALTH_TASK_NAMES = frozenset({HEALTH_TASK_NAME})
ALLOWED_TASK_NAMES = frozenset(
    {
        HEALTH_TASK_NAME,
        OUTBOX_DISPATCH_TASK_NAME,
        SYNTHETIC_RUN_TASK_NAME,
        LOCAL_TASK_NAME,
        AUTHORIZED_CONFIG_TASK_NAME,
        AUTHORIZED_LIVE_TASK_NAME,
    }
)


def validate_task_name(task_name: str) -> str:
    """Reject every task name outside the explicit infrastructure allowlist."""
    if task_name not in ALLOWED_TASK_NAMES:
        raise ValueError(f"Task name is not allowlisted: {task_name}")
    return task_name


def create_celery_app(settings_override: Settings | None = None) -> Celery:
    settings = settings_override or get_settings()
    broker_url = (
        settings.CELERY_BROKER_URL.strip()
        if settings.CELERY_BROKER_URL and settings.CELERY_BROKER_URL.strip()
        else settings.REDIS_URL
    )
    result_backend = (
        settings.CELERY_RESULT_BACKEND.strip()
        if settings.CELERY_RESULT_BACKEND and settings.CELERY_RESULT_BACKEND.strip()
        else None
    )
    queue_name = settings.CELERY_TASK_DEFAULT_QUEUE.strip() or HEALTH_QUEUE
    if queue_name != HEALTH_QUEUE:
        queue_name = HEALTH_QUEUE

    app = Celery(
        "recontact_matrix",
        broker=broker_url,
        backend=result_backend,
        include=[
            "app.workers.tasks",
            "app.workers.synthetic_tasks",
            "app.workers.controlled_local_tasks",
            "app.workers.authorized_config_tasks",
            "app.workers.authorized_live_tasks",
        ],
    )
    app.conf.update(
        task_default_queue=queue_name,
        task_queues=(Queue(queue_name, Exchange(queue_name), routing_key=queue_name),),
        task_routes={
            HEALTH_TASK_NAME: {"queue": queue_name},
            OUTBOX_DISPATCH_TASK_NAME: {"queue": queue_name},
            SYNTHETIC_RUN_TASK_NAME: {"queue": queue_name},
            LOCAL_TASK_NAME: {"queue": queue_name},
            AUTHORIZED_CONFIG_TASK_NAME: {"queue": queue_name},
            AUTHORIZED_LIVE_TASK_NAME: {"queue": queue_name},
        },
        beat_schedule={
            "dispatch-pending-outbox": {
                "task": OUTBOX_DISPATCH_TASK_NAME,
                "schedule": 5.0,
                "options": {"queue": queue_name},
            },
        },
        task_serializer=settings.CELERY_TASK_SERIALIZER,
        accept_content=[settings.CELERY_ACCEPT_CONTENT],
        result_serializer=settings.CELERY_RESULT_SERIALIZER,
        task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
        task_eager_propagates=True,
        task_ignore_result=True,
        task_store_eager_result=False,
        task_track_started=True,
        task_acks_late=settings.CELERY_TASK_ACKS_LATE,
        task_reject_on_worker_lost=settings.CELERY_TASK_REJECT_ON_WORKER_LOST,
        task_publish_retry=True,
        task_publish_retry_policy={
            "max_retries": settings.CELERY_TASK_MAX_RETRIES,
            "interval_start": 0,
            "interval_step": 0.5,
            "interval_max": 5,
        },
        task_soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
        task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
        broker_connection_retry_on_startup=True,
        broker_connection_max_retries=settings.CELERY_BROKER_CONNECTION_MAX_RETRIES,
        broker_transport_options={
            "visibility_timeout": settings.CELERY_VISIBILITY_TIMEOUT,
            "max_connections": 10,
        },
        broker_pool_limit=10,
        worker_prefetch_multiplier=settings.CELERY_WORKER_PREFETCH_MULTIPLIER,
        worker_max_tasks_per_child=settings.CELERY_WORKER_MAX_TASKS_PER_CHILD,
        worker_cancel_long_running_tasks_on_connection_loss=True,
        worker_disable_rate_limits=True,
        timezone="UTC",
        enable_utc=True,
        result_expires=300,
    )
    app.autodiscover_tasks(["app.workers"])
    return app


celery_app = create_celery_app()
make_celery_app = create_celery_app


def get_celery_app() -> Celery:
    return celery_app
