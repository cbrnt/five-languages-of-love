from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from bot.database import get_session
from bot.models import Person, PersonLoveLanguage, LoveLanguage, LANGUAGE_NAMES, CustomIdea

router = Router()

class AddIdeaStates(StatesGroup):
    choosing_person = State()
    choosing_language = State()
    writing_text = State()
    choosing_timing = State()
    writing_date = State()

@router.message(Command("add_idea"))
async def cmd_add_idea(message: Message, state: FSMContext) -> None:
    async for session in get_session():
        result = await session.execute(
            select(Person)
            .where(Person.user_id == message.from_user.id)
            .options(selectinload(Person.love_languages))
        )
        people = list(result.scalars())
    if not people:
        await message.answer("Сначала добавь человека командой /add")
        return
    buttons = [[InlineKeyboardButton(text=p.name, callback_data=f"idea_person:{p.id}")] for p in people]
    await state.set_state(AddIdeaStates.choosing_person)
    await message.answer("Для кого добавить идею?", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))

@router.callback_query(AddIdeaStates.choosing_person, F.data.startswith("idea_person:"))
async def idea_choose_person(callback: CallbackQuery, state: FSMContext) -> None:
    person_id = callback.data.split(":")[1]
    async for session in get_session():
        result = await session.execute(
            select(Person).where(Person.id == person_id).options(selectinload(Person.love_languages))
        )
        person = result.scalar_one()
    await state.update_data(person_id=person_id, person_name=person.name)
    active = [pll for pll in person.love_languages if pll.is_active]
    buttons = [
        [InlineKeyboardButton(
            text=LANGUAGE_NAMES[LoveLanguage(pll.love_language)],
            callback_data=f"idea_lang:{pll.id}"
        )]
        for pll in active
    ]
    await state.set_state(AddIdeaStates.choosing_language)
    await callback.message.edit_text(
        f"Какой язык любви для {person.name}?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()

@router.callback_query(AddIdeaStates.choosing_language, F.data.startswith("idea_lang:"))
async def idea_choose_language(callback: CallbackQuery, state: FSMContext) -> None:
    pll_id = callback.data.split(":")[1]
    await state.update_data(pll_id=pll_id)
    await state.set_state(AddIdeaStates.writing_text)
    await callback.message.edit_text("Напиши идею — что нужно сделать для этого человека:")
    await callback.answer()

@router.message(AddIdeaStates.writing_text)
async def idea_got_text(message: Message, state: FSMContext) -> None:
    await state.update_data(idea_text=message.text.strip())
    await state.set_state(AddIdeaStates.choosing_timing)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 На конкретную дату", callback_data="idea_timing:date")],
        [InlineKeyboardButton(text="♾ Без срока (всегда в топе)", callback_data="idea_timing:always")],
    ])
    await message.answer("Когда напомнить?", reply_markup=kb)

@router.callback_query(AddIdeaStates.choosing_timing, F.data == "idea_timing:always")
async def idea_timing_always(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    async for session in get_session():
        ci = CustomIdea(
            person_love_language_id=data["pll_id"],
            text=data["idea_text"],
            scheduled_for=None,
        )
        session.add(ci)
        await session.commit()
    await state.clear()
    await callback.message.edit_text(
        f"✅ Идея добавлена! Она будет появляться первой в следующих уведомлениях для {data['person_name']}."
    )
    await callback.answer()

@router.callback_query(AddIdeaStates.choosing_timing, F.data == "idea_timing:date")
async def idea_timing_date_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddIdeaStates.writing_date)
    await callback.message.edit_text("Введи дату в формате ДД.ММ.ГГГГ (например: 15.05.2026):")
    await callback.answer()

@router.message(AddIdeaStates.writing_date)
async def idea_got_date(message: Message, state: FSMContext) -> None:
    try:
        dt = datetime.strptime(message.text.strip(), "%d.%m.%Y").replace(tzinfo=timezone.utc)
    except ValueError:
        await message.answer("Неверный формат. Введи дату как ДД.ММ.ГГГГ (например: 15.05.2026):")
        return
    data = await state.get_data()
    async for session in get_session():
        ci = CustomIdea(
            person_love_language_id=data["pll_id"],
            text=data["idea_text"],
            scheduled_for=dt,
        )
        session.add(ci)
        await session.commit()
    await state.clear()
    await message.answer(
        f"✅ Идея сохранена! Напомню {message.text.strip()} для {data['person_name']}."
    )
