import asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker, selectinload
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from bot.config import config
from bot.models import CustomIdea, PersonLoveLanguage, Person, LANGUAGE_NAMES
from bot.tasks.celery_app import celery

_engine = create_async_engine(config.database_url, pool_pre_ping=True)
_SessionFactory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

@celery.task(
    name="bot.tasks.send_scheduled_idea.send_scheduled_idea",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_scheduled_idea(self, ci_id: str) -> None:
    try:
        asyncio.run(_send(ci_id))
    except Exception as exc:
        raise self.retry(exc=exc)

async def _send(ci_id: str) -> None:
    async with _SessionFactory() as session:
        result = await session.execute(
            select(CustomIdea)
            .where(CustomIdea.id == ci_id)
            .options(
                selectinload(CustomIdea.person_love_language)
                .selectinload(PersonLoveLanguage.person)
                .selectinload(Person.user)
            )
        )
        ci = result.scalar_one_or_none()
        if not ci or ci.is_done:
            return

        pll = ci.person_love_language
        person = pll.person
        user = person.user
        if not user.is_active:
            return

        lang_name = LANGUAGE_NAMES[pll.love_language]
        text = (
            f"💡 Запланированная идея для {person.name}!\n"
            f"Язык любви: {lang_name}\n\n"
            f"{ci.text}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Сделано", callback_data=f"ci:done:{ci_id}")],
            [InlineKeyboardButton(text="⏰ Напомнить завтра", callback_data=f"ci:snooze:{ci_id}")],
        ])

        bot = Bot(token=config.bot_token)
        try:
            await bot.send_message(chat_id=user.telegram_id, text=text, reply_markup=kb)
        finally:
            await bot.session.close()
