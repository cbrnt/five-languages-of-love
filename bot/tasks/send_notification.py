import asyncio
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker, selectinload
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from bot.config import config
from bot.models import (NotificationSettings, PersonLoveLanguage, Person,
                        SentIdea, CustomIdea, LANGUAGE_NAMES)
from bot.services.ideas_service import get_ideas_for_notification
from bot.services.notification_service import compute_next_send_at
from bot.tasks.celery_app import celery

_engine = create_async_engine(config.database_url, pool_pre_ping=True)
_SessionFactory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

@celery.task(
    name="bot.tasks.send_notification.send_regular_notification",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_regular_notification(self, ns_id: str) -> None:
    try:
        asyncio.run(_send(ns_id))
    except Exception as exc:
        raise self.retry(exc=exc)

async def _send(ns_id: str) -> None:
    async with _SessionFactory() as session:
        result = await session.execute(
            select(NotificationSettings)
            .where(NotificationSettings.id == ns_id)
            .options(
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.person)
                .selectinload(Person.user),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.sent_ideas),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.custom_ideas),
            )
        )
        ns = result.scalar_one_or_none()
        if not ns:
            return

        pll = ns.person_love_language
        person = pll.person
        user = person.user
        if not user.is_active:
            return

        pending_custom = [ci for ci in pll.custom_ideas if not ci.is_done and ci.scheduled_for is None]
        sent_texts = [si.idea_text for si in pll.sent_ideas]

        ai_count = max(0, 3 - len(pending_custom))
        ai_ideas = []
        if ai_count > 0:
            ai_ideas = await get_ideas_for_notification(
                person.name, pll.love_language.value, sent_texts, count=ai_count
            )

        custom_texts = [ci.text for ci in pending_custom[:3]]
        all_ideas = custom_texts + ai_ideas

        lang_name = LANGUAGE_NAMES[pll.love_language]
        ideas_text = "\n".join(f"{i+1}. {idea}" for i, idea in enumerate(all_ideas))
        text = (
            f"💝 Время позаботиться о {person.name}!\n"
            f"Язык любви: {lang_name}\n\n"
            f"{ideas_text}"
        )

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Сделано", callback_data=f"notif:done:{ns_id}")],
            [InlineKeyboardButton(text="⏰ Напомнить завтра", callback_data=f"notif:snooze:{ns_id}")],
            [InlineKeyboardButton(text="🔄 Другие идеи", callback_data=f"notif:more:{ns_id}")],
        ])

        bot = Bot(token=config.bot_token)
        try:
            await bot.send_message(chat_id=user.telegram_id, text=text, reply_markup=kb)
        finally:
            await bot.session.close()

        ns.last_sent_at = datetime.now(timezone.utc)
        ns.next_send_at = compute_next_send_at(datetime.now(timezone.utc), ns.frequency_days)

        for idea in ai_ideas:
            session.add(SentIdea(person_love_language_id=pll.id, idea_text=idea))

        await session.commit()
