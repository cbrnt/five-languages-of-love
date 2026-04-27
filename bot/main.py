import logging
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from bot.config import config
from bot.handlers import router

logging.basicConfig(level=logging.INFO)

async def on_startup(bot: Bot) -> None:
    await bot.set_webhook(
        url=config.webhook_url,
        secret_token=config.webhook_secret,
        drop_pending_updates=True,
    )

async def on_shutdown(bot: Bot) -> None:
    await bot.delete_webhook()

def main() -> None:
    storage = RedisStorage.from_url(config.redis_url)
    bot = Bot(token=config.bot_token)
    dp = Dispatcher(storage=storage)
    dp.include_router(router)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    app = web.Application()
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=config.webhook_secret).register(
        app, path="/webhook"
    )
    setup_application(app, dp, bot=bot)
    web.run_app(app, host="0.0.0.0", port=8080)

if __name__ == "__main__":
    main()
