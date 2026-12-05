from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "letterhead_studio",
    broker=settings.CELERY_BROKER_URL or "memory://",
    backend=settings.CELERY_RESULT_BACKEND or "cache+memory://",
)

celery_app.conf.update(
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER or not bool(settings.REDIS_URL),
    task_eager_propagates=False,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_soft_time_limit=settings.PROCESSING_TIMEOUT_SECONDS + 30,
    task_time_limit=settings.PROCESSING_TIMEOUT_SECONDS + 60,
    imports=("app.workers.tasks",),
    beat_schedule={
        "cleanup-expired-artifacts-hourly": {
            "task": "letterhead_studio.cleanup_expired_artifacts",
            "schedule": crontab(minute=15),
        }
    },
)
