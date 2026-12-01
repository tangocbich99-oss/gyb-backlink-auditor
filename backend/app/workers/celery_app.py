from __future__ import annotations

from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "gyb_backlink_auditor",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
)


@celery_app.task(name="health.ping")
def ping() -> str:
    """Minimal worker health task for Phase 1."""
    return "pong"
