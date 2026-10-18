from celery import Celery
from celery.signals import worker_process_init

from app.core.config import get_settings
from app.core.database import engine

redis_url = get_settings().redis_url
celery_app = Celery(
    "clauseguard",
    broker=redis_url,
    backend=redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)


@worker_process_init.connect
def reset_inherited_connections(**_kwargs: object) -> None:
    engine.dispose(close=False)
