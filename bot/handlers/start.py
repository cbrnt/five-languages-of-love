from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from bot.database import get_session
from bot.services.user_service import get_or_create_user, update_timezone

router = Router()

TIMEZONES = [
    ("🇷🇺 Москва (UTC+3)", "Europe/Moscow"),
    ("🇷🇺 Екатеринбург (UTC+5)", "Asia/Yekaterinburg"),
    ("🇷🇺 Новосибирск (UTC+7)", "Asia/Novosibirsk"),
    ("🇷🇺 Владивосток (UTC+10)", "Asia/Vladivostok"),
    ("🇺🇦 Киев (UTC+2/3)", "Europe/Kiev"),
    ("🇰🇿 Алматы (UTC+5)", "Asia/Almaty"),
    ("🇩🇪 Берлин (UTC+1/2)", "Europe/Berlin"),
    ("🌍 UTC", "UTC"),
]

class StartStates(StatesGroup):
    choosing_timezone = State()

def timezone_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=label, callback_data=f"tz:{tz}")]
        for label, tz in TIMEZONES
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.set_state(StartStates.choosing_timezone)
    await message.answer(
        "Привет! 👋 Я помогу тебе не забывать заботиться о близких "
        "на их языке любви.\n\n"
        "Сначала выбери свой часовой пояс — это нужно для правильного "
        "времени уведомлений:",
        reply_markup=timezone_keyboard(),
    )

@router.callback_query(lambda c: c.data and c.data.startswith("tz:"))
async def choose_timezone(callback: CallbackQuery, state: FSMContext) -> None:
    tz = callback.data.split(":", 1)[1]
    async for session in get_session():
        await get_or_create_user(session, telegram_id=callback.from_user.id, timezone=tz)
    await state.clear()
    await callback.answer()
    await callback.message.edit_text(
        "✅ Часовой пояс сохранён.\n\n"
        "Теперь добавь первого человека командой /add\n"
        "Или посмотри свой список: /list"
    )
