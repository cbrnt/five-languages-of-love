from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
)
from bot.database import get_session
from bot.models import LoveLanguage, LANGUAGE_NAMES
from bot.services.person_service import create_person, add_love_language
from bot.services.quiz_service import QUIZ_QUESTIONS

router = Router()

class AddPersonStates(StatesGroup):
    waiting_for_name = State()
    choosing_method = State()
    selecting_languages = State()
    ranking_languages = State()
    choosing_schedule_mode = State()
    waiting_for_manual_days = State()

def method_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Указать вручную", callback_data="method:manual")],
        [InlineKeyboardButton(text="🧩 Пройти тест", callback_data="method:quiz")],
    ])

def languages_keyboard(selected: list[str]) -> InlineKeyboardMarkup:
    buttons = []
    for lang in LoveLanguage:
        mark = "✅" if lang.value in selected else "◻️"
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {LANGUAGE_NAMES[lang]}",
            callback_data=f"lang_toggle:{lang.value}"
        )])
    buttons.append([InlineKeyboardButton(text="➡️ Продолжить", callback_data="lang_done")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def schedule_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧠 Умное расписание", callback_data="sched:smart")],
        [InlineKeyboardButton(text="⚙️ Указать дни вручную", callback_data="sched:manual")],
    ])

@router.message(Command("add"))
async def cmd_add(message: Message, state: FSMContext) -> None:
    await state.set_state(AddPersonStates.waiting_for_name)
    await message.answer("Как зовут этого человека?")

@router.message(AddPersonStates.waiting_for_name)
async def got_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not name or len(name) > 100:
        await message.answer("Имя должно быть от 1 до 100 символов. Попробуй ещё раз:")
        return
    await state.update_data(name=name)
    await state.set_state(AddPersonStates.choosing_method)
    await message.answer(
        f"Как определим языки любви для {name}?",
        reply_markup=method_keyboard()
    )

@router.callback_query(AddPersonStates.choosing_method, F.data == "method:manual")
async def choose_manual(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(selected_langs=[])
    await state.set_state(AddPersonStates.selecting_languages)
    await callback.message.edit_text(
        "Выбери языки любви, которые откликаются для этого человека.\n"
        "Можно выбрать несколько:",
        reply_markup=languages_keyboard([])
    )
    await callback.answer()

@router.callback_query(AddPersonStates.choosing_method, F.data == "method:quiz")
async def choose_quiz(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.update_data(quiz_step=0, quiz_answers={})
    await state.set_state("QuizStates:answering")
    q = QUIZ_QUESTIONS[0]
    name = data["name"]
    text = q["text"].replace("{name}", name)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=q["a"][0], callback_data="quiz:a")],
        [InlineKeyboardButton(text=q["b"][0], callback_data="quiz:b")],
    ])
    await callback.message.edit_text(f"Вопрос 1/10\n\n{text}", reply_markup=kb)
    await callback.answer()

@router.callback_query(AddPersonStates.selecting_languages, F.data.startswith("lang_toggle:"))
async def toggle_language(callback: CallbackQuery, state: FSMContext) -> None:
    lang = callback.data.split(":")[1]
    data = await state.get_data()
    selected = list(data.get("selected_langs", []))
    if lang in selected:
        selected.remove(lang)
    else:
        selected.append(lang)
    await state.update_data(selected_langs=selected)
    await callback.message.edit_reply_markup(reply_markup=languages_keyboard(selected))
    await callback.answer()

@router.callback_query(AddPersonStates.selecting_languages, F.data == "lang_done")
async def languages_done(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    selected = data.get("selected_langs", [])
    if not selected:
        await callback.answer("Выбери хотя бы один язык любви", show_alert=True)
        return
    await state.update_data(ranking_queue=list(selected), ranked=[])
    await state.set_state(AddPersonStates.ranking_languages)
    name = data["name"]
    lang_name = LANGUAGE_NAMES[LoveLanguage(selected[0])]
    await callback.message.edit_text(
        f"Расставим приоритеты для {name}.\n\n"
        f"Насколько важен язык «{lang_name}»?",
        reply_markup=_priority_keyboard(LoveLanguage(selected[0]))
    )
    await callback.answer()

def _priority_keyboard(lang: LoveLanguage) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=f"{'⭐' * i} Приоритет {i}", callback_data=f"prio:{lang.value}:{i}")]
        for i in range(1, 6)
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@router.callback_query(AddPersonStates.ranking_languages, F.data.startswith("prio:"))
async def set_priority(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split(":")
    lang_value = parts[1]
    priority = int(parts[2])
    data = await state.get_data()
    ranked = list(data.get("ranked", []))
    ranked.append((lang_value, priority))
    queue = list(data["ranking_queue"])[1:]
    await state.update_data(ranked=ranked, ranking_queue=queue)
    if queue:
        next_lang = LoveLanguage(queue[0])
        lang_name = LANGUAGE_NAMES[next_lang]
        await callback.message.edit_text(
            f"Насколько важен язык «{lang_name}»?",
            reply_markup=_priority_keyboard(next_lang)
        )
    else:
        await state.set_state(AddPersonStates.choosing_schedule_mode)
        await callback.message.edit_text(
            "Как настроить расписание уведомлений?",
            reply_markup=schedule_keyboard()
        )
    await callback.answer()

@router.callback_query(AddPersonStates.choosing_schedule_mode, F.data == "sched:smart")
async def sched_smart(callback: CallbackQuery, state: FSMContext) -> None:
    await _save_person(callback, state, smart_mode=True, manual_days=None)

@router.callback_query(AddPersonStates.choosing_schedule_mode, F.data == "sched:manual")
async def sched_manual_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddPersonStates.waiting_for_manual_days)
    await callback.message.edit_text(
        "Через сколько дней напоминать?\n"
        "Введи одно число для всех языков (например: 7)"
    )
    await callback.answer()

@router.message(AddPersonStates.waiting_for_manual_days)
async def got_manual_days(message: Message, state: FSMContext) -> None:
    try:
        days = float(message.text.strip())
        if days <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введи положительное число (например: 7)")
        return
    await _save_person_msg(message, state, smart_mode=False, manual_days=days)

async def _save_person(callback: CallbackQuery, state: FSMContext, smart_mode: bool, manual_days: float | None) -> None:
    data = await state.get_data()
    async for session in get_session():
        person = await create_person(session, user_id=callback.from_user.id, name=data["name"])
        for lang_value, priority in data["ranked"]:
            await add_love_language(
                session, person.id, LoveLanguage(lang_value), priority,
                smart_mode=smart_mode, manual_days=manual_days
            )
    await state.clear()
    lines = [f"  {LANGUAGE_NAMES[LoveLanguage(lv)]} — приоритет {p}" for lv, p in data["ranked"]]
    await callback.message.edit_text(
        f"✅ {data['name']} добавлен(а)!\n\n" + "\n".join(lines) +
        "\n\nУведомления настроены. Посмотреть список: /list"
    )
    await callback.answer()

async def _save_person_msg(message: Message, state: FSMContext, smart_mode: bool, manual_days: float | None) -> None:
    data = await state.get_data()
    async for session in get_session():
        person = await create_person(session, user_id=message.from_user.id, name=data["name"])
        for lang_value, priority in data["ranked"]:
            await add_love_language(
                session, person.id, LoveLanguage(lang_value), priority,
                smart_mode=smart_mode, manual_days=manual_days
            )
    await state.clear()
    await message.answer(f"✅ {data['name']} добавлен(а)! Посмотреть список: /list")
