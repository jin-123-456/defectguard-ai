"""Celery application configuration for async task processing."""


from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "defectguard",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.inference_tasks",
        "app.tasks.report_tasks",
        "app.tasks.maintenance_tasks",
    ],
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,  # 10 minutes max
    task_soft_time_limit=480,  # 8 minutes soft limit
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    # Task routing
    task_routes={
        "app.tasks.inference_tasks.*": {"queue": "celery"},
        "app.tasks.report_tasks.*": {"queue": "celery"},
        "app.tasks.maintenance_tasks.*": {"queue": "celery"},
    },
)

# Periodic tasks schedule
celery_app.conf.beat_schedule = {
    "cleanup-expired-sessions": {
        "task": "app.tasks.maintenance_tasks.cleanup_expired_sessions",
        "schedule": crontab(hour=3, minute=0),  # Daily at 3:00 AM
    },
    "cleanup-temp-files": {
        "task": "app.tasks.maintenance_tasks.cleanup_temp_files",
        "schedule": crontab(hour=2, minute=0),  # Daily at 2:00 AM
    },
}
