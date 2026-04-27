from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from bot.database import get_session
from bot.models import LoveLanguage, LANGUAGE_NAMES
from bot.services.quiz_service import QUIZ_QUESTIONS, score_answers, rank_languages
from bot.services.person_service import create_person, add_love_language

router = Router()

class QuizStates(StatesGroup):
    answering = State()
    confirming_results = State()
    choosing_schedule_mode = State()

def _quiz_keyboard(question: dict) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=question["a"][0], callback_data="quiz:a")],
        [InlineKeyboardButton(text=question["b"][0], callback_data="quiz:b")],
    ])

def _results_keyboard(ranked: list, active: list[str]) -> InlineKeyboardMarkup:
    buttons = []
    for lang_value, score in ranked:
        if score == 0:
            continue
        mark = "✅" if lang_value in active else "◻️"
        lang_label = LANGUAGE_NAMES[LoveLanguage(lang_value)]
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {lang_label} ({score} бал.)",
            callback_data=f"quiz_toggle:{lang_value}"
        )])
    buttons.append([InlineKeyboardButton(text="➡️ Подтвердить", callback_data="quiz_confirm")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def _schedule_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧠 Умное расписание", callback_data="qsched:smart")],
        [InlineKeyboardButton(text="⚙️ Указать дни вручную", callback_data="qsched:manual")],
    ])

@router.callback_query(QuizStates.answering, F.data.startswith("quiz:"))
async def quiz_answer(callback: CallbackQuery, state: FSMContext) -> None:
    choice = callback.data.split(":")[1]
    data = await state.get_data()
    step = data.get("quiz_step", 0)
    answers = {int(k): v for k, v in data.get("quiz_answers", {}).items()}
    answers[step] = choice
    step += 1
    await state.update_data(quiz_step=step, quiz_answers=answers)

    if step < len(QUIZ_QUESTIONS):
        q = QUIZ_QUESTIONS[step]
        name = data["name"]
        text = q["text"].replace("{name}", name)
        await callback.message.edit_text(f"Вопрос {step+1}/10\n\n{text}", reply_markup=_quiz_keyboard(q))
    else:
        scores = score_answers(answers)
        ranked = rank_languages(scores)
        active = [lang for lang, score in ranked if score > 0]
        await state.update_data(ranked=ranked, active_langs=active)
        await state.set_state(QuizStates.confirming_results)
        name = data["name"]
        lines = []
        for lang_value, score in ranked:
            emoji = "✅" if score > 0 else "⬜"
            lines.append(f"{emoji} {LANGUAGE_NAMES[LoveLanguage(lang_value)]} — {score} бал.")
        result_text = "\n".join(lines)
        await callback.message.edit_text(
            f"Результат теста для {name}:\n\n{result_text}\n\n"
            "Отметь галочками языки, которые действительно откликаются:",
            reply_markup=_results_keyboard(ranked, active)
        )
    await callback.answer()

@router.callback_query(QuizStates.confirming_results, F.data.startswith("quiz_toggle:"))
async def quiz_toggle(callback: CallbackQuery, state: FSMContext) -> None:
    lang = callback.data.split(":")[1]
    data = await state.get_data()
    active = list(data.get("active_langs", []))
    if lang in active:
        active.remove(lang)
    else:
        active.append(lang)
    await state.update_data(active_langs=active)
    await callback.message.edit_reply_markup(
        reply_markup=_results_keyboard(data["ranked"], active)
    )
    await callback.answer()

@router.callback_query(QuizStates.confirming_results, F.data == "quiz_confirm")
async def quiz_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if not data.get("active_langs"):
        await callback.answer("Выбери хотя бы один язык", show_alert=True)
        return
    await state.set_state(QuizStates.choosing_schedule_mode)
    await callback.message.edit_text(
        "Как настроить расписание уведомлений?",
        reply_markup=_schedule_keyboard()
    )
    await callback.answer()

@router.callback_query(QuizStates.choosing_schedule_mode, F.data.startswith("qsched:"))
async def quiz_schedule(callback: CallbackQuery, state: FSMContext) -> None:
    smart = callback.data.endswith("smart")
    data = await state.get_data()
    ranked = data["ranked"]
    active_langs = set(data["active_langs"])

    async for session in get_session():
        person = await create_person(session, user_id=callback.from_user.id, name=data["name"])
        priority = 1
        for lang_value, score in ranked:
            if lang_value in active_langs:
                await add_love_language(
                    session, person.id, LoveLanguage(lang_value),
                    priority=priority, smart_mode=smart
                )
                priority += 1

    await state.clear()
    await callback.message.edit_text(
        f"✅ {data['name']} добавлен(а) по результатам теста!\n\n"
        "Посмотреть список: /list"
    )
    await callback.answer()
