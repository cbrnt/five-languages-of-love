from datetime import datetime, timezone, timedelta
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from bot.database import get_session
from bot.models import NotificationSettings, CustomIdea, PersonLoveLanguage, SentIdea, LANGUAGE_NAMES
from bot.services.notification_service import advance_schedule, snooze_schedule
from bot.services.ideas_service import get_ideas_for_notification

router = Router()

@router.callback_query(F.data.startswith("notif:done:"))
async def notif_done(callback: CallbackQuery) -> None:
    ns_id = callback.data.split(":")[-1]
    async for session in get_session():
        await advance_schedule(session, ns_id)
        result = await session.execute(
            select(NotificationSettings).where(NotificationSettings.id == ns_id)
        )
        ns = result.scalar_one()
        result2 = await session.execute(
            select(CustomIdea).where(
                CustomIdea.person_love_language_id == ns.person_love_language_id,
                CustomIdea.is_done.is_(False),
                CustomIdea.scheduled_for.is_(None),
            )
        )
        for ci in result2.scalars():
            ci.is_done = True
        await session.commit()
    await callback.message.edit_text(
        callback.message.text + "\n\n✅ Отлично! Следующее напоминание придёт по расписанию."
    )
    await callback.answer()

@router.callback_query(F.data.startswith("notif:snooze:"))
async def notif_snooze(callback: CallbackQuery) -> None:
    ns_id = callback.data.split(":")[-1]
    async for session in get_session():
        await snooze_schedule(session, ns_id, days=1.0)
    await callback.message.edit_text(callback.message.text + "\n\n⏰ Напомню завтра!")
    await callback.answer()

@router.callback_query(F.data.startswith("notif:more:"))
async def notif_more(callback: CallbackQuery) -> None:
    ns_id = callback.data.split(":")[-1]
    async for session in get_session():
        result = await session.execute(
            select(NotificationSettings)
            .where(NotificationSettings.id == ns_id)
            .options(
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.person),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.sent_ideas),
            )
        )
        ns = result.scalar_one()
        pll = ns.person_love_language
        person = pll.person
        sent_texts = [si.idea_text for si in pll.sent_ideas]
        new_ideas = await get_ideas_for_notification(
            person.name, pll.love_language.value, sent_texts, count=3
        )
        lang_name = LANGUAGE_NAMES[pll.love_language]
        ideas_text = "\n".join(f"{i+1}. {idea}" for i, idea in enumerate(new_ideas))
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Сделано", callback_data=f"notif:done:{ns_id}")],
            [InlineKeyboardButton(text="⏰ Напомнить завтра", callback_data=f"notif:snooze:{ns_id}")],
            [InlineKeyboardButton(text="🔄 Другие идеи", callback_data=f"notif:more:{ns_id}")],
        ])
        await callback.message.edit_text(
            f"💝 Другие идеи для {person.name}!\nЯзык любви: {lang_name}\n\n{ideas_text}",
            reply_markup=kb
        )
    await callback.answer()

@router.callback_query(F.data.startswith("ci:done:"))
async def ci_done(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[-1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        ci.is_done = True
        await session.commit()
    await callback.message.edit_text(callback.message.text + "\n\n✅ Отмечено как выполненное!")
    await callback.answer()

@router.callback_query(F.data.startswith("ci:snooze:"))
async def ci_snooze(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[-1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        ci.scheduled_for = datetime.now(timezone.utc) + timedelta(days=1)
        await session.commit()
    await callback.message.edit_text(callback.message.text + "\n\n⏰ Напомню завтра!")
    await callback.answer()
