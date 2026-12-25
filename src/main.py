import asyncio
from contextlib import asynccontextmanager, suppress

import uvicorn
from fastapi import FastAPI
from loguru import logger
from redis.asyncio import Redis

from src.api.webhooks.telegram import router as telegram_webhook
from src.api.webhooks.yookassa import router as yookassa_webhook
from src.bot.factory import create_bot, create_dispatcher
from src.core.config import settings
from src.core.logger import setup_logging
from src.database.connection import engine, session_factory
from src.scheduler.scheduler import Scheduler
from src.services.cache import warm_up_banned_users_cache
from src.services.payment.providers import get_payment_providers
from src.services.vpn.client import RemnawaveClient


def _on_polling_task_done(task: asyncio.Task) -> None:
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.opt(exception=exc).critical("Фоновая задача Long Polling упала с ошибкой")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()

    vpn_client = RemnawaveClient()
    redis_client = Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        password=settings.REDIS_PASSWORD,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        health_check_interval=30,
        retry_on_timeout=True,
    )
    bot = create_bot()
    scheduler: Scheduler | None = None
    polling_task: asyncio.Task | None = None

    try:
        await vpn_client.open()

        dp = create_dispatcher(redis_client, session_factory)
        dp["vpn_client"] = vpn_client

        await warm_up_banned_users_cache(redis_client, session_factory)

        app.state.vpn_client = vpn_client
        app.state.bot = bot
        app.state.dp = dp
        app.state.providers = get_payment_providers()

        scheduler = Scheduler(session_factory=session_factory, dp=dp, bot=bot)
        scheduler.start()

        if settings.USE_WEBHOOK:
            if not settings.telegram_web_hook_url:
                raise ValueError("Забыли указать TELEGRAM_WH_BASE_URL в .env!")
            if not settings.TELEGRAM_SECRET_TOKEN:
                raise ValueError("Забыли указать TELEGRAM_SECRET_TOKEN в .env!")
            await bot.set_webhook(
                url=settings.telegram_web_hook_url,
                secret_token=settings.TELEGRAM_SECRET_TOKEN,
                drop_pending_updates=True,
            )
            logger.info(
                "Вебхук для Telegram успешно установлен на {}",
                settings.telegram_web_hook_url,
            )
        else:
            await bot.delete_webhook(drop_pending_updates=True)
            polling_task = asyncio.create_task(
                dp.start_polling(bot, handle_signals=False)
            )
            polling_task.add_done_callback(_on_polling_task_done)
            logger.info("Бот запущен в режиме Long Polling")

        yield
    finally:
        logger.info("Остановка приложения...")

        if scheduler is not None:
            scheduler.shutdown()

        if polling_task is not None and not polling_task.done():
            polling_task.cancel()
            with suppress(asyncio.CancelledError):
                await polling_task
            logger.info("Long Polling остановлен")

        await bot.session.close()
        logger.info("Сессия бота закрыта")

        await vpn_client.close()
        logger.info("Сессия VPN клиента закрыта")

        await redis_client.aclose()
        logger.info("Сессия redis закрыта")

        await engine.dispose()
        logger.info("Пул соединений БД закрыт")


app = FastAPI(lifespan=lifespan)
app.include_router(yookassa_webhook)

if settings.USE_WEBHOOK:
    app.include_router(telegram_webhook)


def main():
    uvicorn.run(
        "src.main:app",
        host=settings.UVICORN_HOST,
        port=settings.UVICORN_PORT,
        reload=settings.DEBUG,
    )


if __name__ == "__main__":
    main()
