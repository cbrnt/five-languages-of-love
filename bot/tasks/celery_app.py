from celery import Celery
from bot.config import config

celery = Celery("lovebot", broker=config.redis_url, backend=config.redis_url)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "check-notifications": {
            "task": "bot.tasks.check_and_dispatch.check_and_dispatch",
            "schedule": 60.0,
        },
    },
)

celery.autodiscover_tasks(["bot.tasks"])
