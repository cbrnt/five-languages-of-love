from aiogram import Router
from bot.handlers import start, add_person, quiz, notifications, add_idea, management

router = Router()
router.include_router(start.router)
router.include_router(add_person.router)
router.include_router(quiz.router)
router.include_router(notifications.router)
router.include_router(add_idea.router)
router.include_router(management.router)
