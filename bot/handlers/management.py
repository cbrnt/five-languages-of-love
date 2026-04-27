from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from bot.database import get_session
from bot.models import (Person, PersonLoveLanguage, LoveLanguage, LANGUAGE_NAMES,
                        NotificationSettings, CustomIdea)
from bot.services.person_service import delete_person, set_notifications_active, get_user_people

router = Router()

@router.message(Command("list"))
async def cmd_list(message: Message) -> None:
    async for session in get_session():
        people = await get_user_people(session, message.from_user.id)
    if not people:
        await message.answer("Список пуст. Добавь первого человека командой /add")
        return
    lines = []
    for person in people:
        lines.append(f"👤 *{person.name}*")
        for pll in sorted(person.love_languages, key=lambda x: x.priority):
            if not pll.is_active:
                continue
            ns = pll.notification_settings
            lang_name = LANGUAGE_NAMES[LoveLanguage(pll.love_language)]
            next_dt = ns.next_send_at.strftime("%d.%m") if ns and ns.next_send_at else "—"
            status = "🔕" if (ns and not ns.is_active) else ""
            lines.append(f"  {status}{lang_name} (приор. {pll.priority}) — след. {next_dt}")
    await message.answer("\n".join(lines), parse_mode="Markdown")

@router.message(Command("pause"))
async def cmd_pause(message: Message) -> None:
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /pause Имя")
        return
    name = args[1].strip()
    async for session in get_session():
        person = await get_user_people(session, message.from_user.id)
        match = next((p for p in person if p.name == name), None)
        if not match:
            await message.answer(f"Человек «{name}» не найден.")
            return
        await set_notifications_active(session, match.id, is_active=False)
    await message.answer(f"🔕 Уведомления для {name} приостановлены.")

@router.message(Command("resume"))
async def cmd_resume(message: Message) -> None:
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /resume Имя")
        return
    name = args[1].strip()
    async for session in get_session():
        people = await get_user_people(session, message.from_user.id)
        match = next((p for p in people if p.name == name), None)
        if not match:
            await message.answer(f"Человек «{name}» не найден.")
            return
        await set_notifications_active(session, match.id, is_active=True)
    await message.answer(f"🔔 Уведомления для {name} возобновлены.")

@router.message(Command("delete"))
async def cmd_delete(message: Message) -> None:
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /delete Имя")
        return
    name = args[1].strip()
    async for session in get_session():
        people = await get_user_people(session, message.from_user.id)
        match = next((p for p in people if p.name == name), None)
        if not match:
            await message.answer(f"Человек «{name}» не найден.")
            return
        person_id = match.id
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"del_confirm:{person_id}:{name}"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="del_cancel"),
    ]])
    await message.answer(f"Удалить {name} и все его/её данные?", reply_markup=kb)

@router.callback_query(F.data.startswith("del_confirm:"))
async def del_confirm(callback: CallbackQuery) -> None:
    _, person_id, name = callback.data.split(":", 2)
    async for session in get_session():
        await delete_person(session, person_id)
    await callback.message.edit_text(f"🗑 {name} удалён(а).")
    await callback.answer()

@router.callback_query(F.data == "del_cancel")
async def del_cancel(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Отменено.")
    await callback.answer()

@router.message(Command("ideas"))
async def cmd_ideas(message: Message) -> None:
    async for session in get_session():
        result = await session.execute(
            select(CustomIdea)
            .join(PersonLoveLanguage)
            .join(Person)
            .where(Person.user_id == message.from_user.id, CustomIdea.is_done.is_(False))
            .options(
                selectinload(CustomIdea.person_love_language)
                .selectinload(PersonLoveLanguage.person)
            )
            .order_by(CustomIdea.created_at)
        )
        ideas = list(result.scalars())
    if not ideas:
        await message.answer("Нет активных пользовательских идей. Добавить: /add_idea")
        return
    lines = []
    for i, ci in enumerate(ideas, 1):
        pll = ci.person_love_language
        person = pll.person
        timing = f"📅 {ci.scheduled_for.strftime('%d.%m.%Y')}" if ci.scheduled_for else "♾ Без срока"
        lines.append(f"{i}. *{person.name}* — {timing}\n   _{ci.text}_")
    buttons = [[
        InlineKeyboardButton(text=f"✅ #{i}", callback_data=f"idea_done:{ci.id}"),
        InlineKeyboardButton(text=f"🗑 #{i}", callback_data=f"idea_delete:{ci.id}"),
    ] for i, ci in enumerate(ideas, 1)]
    await message.answer(
        "Активные идеи:\n\n" + "\n\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown"
    )

@router.callback_query(F.data.startswith("idea_done:"))
async def idea_mark_done(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        ci.is_done = True
        await session.commit()
    await callback.answer("✅ Отмечено как выполненное")
    await callback.message.delete()

@router.callback_query(F.data.startswith("idea_delete:"))
async def idea_delete(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        session.delete(ci)
        await session.commit()
    await callback.answer("🗑 Удалено")
    await callback.message.delete()


class EditPersonStates(StatesGroup):
    choosing_person = State()
    choosing_field = State()
    writing_new_name = State()
    writing_new_days = State()

@router.message(Command("edit"))
async def cmd_edit(message: Message, state: FSMContext) -> None:
    async for session in get_session():
        result = await session.execute(
            select(Person).where(Person.user_id == message.from_user.id)
        )
        people = list(result.scalars())
    if not people:
        await message.answer("Список пуст. /add")
        return
    buttons = [[InlineKeyboardButton(text=p.name, callback_data=f"edit_p:{p.id}:{p.name}")] for p in people]
    await state.set_state(EditPersonStates.choosing_person)
    await message.answer("Кого редактировать?", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))

@router.callback_query(EditPersonStates.choosing_person, F.data.startswith("edit_p:"))
async def edit_choose_person(callback: CallbackQuery, state: FSMContext) -> None:
    _, person_id, name = callback.data.split(":", 2)
    await state.update_data(person_id=person_id, person_name=name)
    await state.set_state(EditPersonStates.choosing_field)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Переименовать", callback_data="edit_field:name")],
        [InlineKeyboardButton(text="🔔 Изменить частоту (дней)", callback_data="edit_field:days")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data="edit_field:delete")],
    ])
    await callback.message.edit_text(f"Что изменить для {name}?", reply_markup=kb)
    await callback.answer()

@router.callback_query(EditPersonStates.choosing_field, F.data == "edit_field:name")
async def edit_field_name(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditPersonStates.writing_new_name)
    await callback.message.edit_text("Введи новое имя:")
    await callback.answer()

@router.message(EditPersonStates.writing_new_name)
async def edit_got_name(message: Message, state: FSMContext) -> None:
    new_name = message.text.strip()
    if not new_name or len(new_name) > 100:
        await message.answer("Имя от 1 до 100 символов:")
        return
    data = await state.get_data()
    async for session in get_session():
        result = await session.execute(select(Person).where(Person.id == data["person_id"]))
        person = result.scalar_one()
        person.name = new_name
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Имя изменено на «{new_name}».")

@router.callback_query(EditPersonStates.choosing_field, F.data == "edit_field:days")
async def edit_field_days(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditPersonStates.writing_new_days)
    await callback.message.edit_text(
        "Введи новую частоту в днях (одно число для всех языков, например: 14):"
    )
    await callback.answer()

@router.message(EditPersonStates.writing_new_days)
async def edit_got_days(message: Message, state: FSMContext) -> None:
    try:
        days = float(message.text.strip())
        if days <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введи положительное число:")
        return
    data = await state.get_data()
    async for session in get_session():
        result = await session.execute(
            select(NotificationSettings)
            .join(PersonLoveLanguage)
            .where(PersonLoveLanguage.person_id == data["person_id"])
        )
        for ns in result.scalars():
            ns.frequency_days = days
            ns.smart_mode = False
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Частота обновлена: каждые {days} дней.")

@router.callback_query(EditPersonStates.choosing_field, F.data == "edit_field:delete")
async def edit_field_delete(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    async for session in get_session():
        await delete_person(session, data["person_id"])
    await callback.message.edit_text(f"🗑 {data['person_name']} удалён(а).")
    await callback.answer()
