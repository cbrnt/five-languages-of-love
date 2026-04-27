import asyncio
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from bot.config import config
from bot.models import NotificationSettings, CustomIdea
from bot.tasks.celery_app import celery

_engine = create_async_engine(config.database_url, pool_pre_ping=True)
_SessionFactory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

@celery.task(name="bot.tasks.check_and_dispatch.check_and_dispatch")
def check_and_dispatch() -> None:
    asyncio.run(_run())

async def _run() -> None:
    async with _SessionFactory() as session:
        now = datetime.now(timezone.utc)

        result = await session.execute(
            select(NotificationSettings).where(
                NotificationSettings.next_send_at <= now,
                NotificationSettings.is_active.is_(True),
            )
        )
        for ns in result.scalars():
            from bot.tasks.send_notification import send_regular_notification
            send_regular_notification.delay(ns.id)

        result2 = await session.execute(
            select(CustomIdea).where(
                CustomIdea.scheduled_for <= now,
                CustomIdea.scheduled_for.isnot(None),
                CustomIdea.is_done.is_(False),
            )
        )
        for ci in result2.scalars():
            from bot.tasks.send_scheduled_idea import send_scheduled_idea
            send_scheduled_idea.delay(ci.id)
