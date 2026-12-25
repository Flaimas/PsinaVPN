from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ErrorEvent
from loguru import logger

from src.core.exceptions import AppError

router = Router()


@router.error()
async def global_errors_handler(event: ErrorEvent):
    exception = event.exception
    update = event.update

    if isinstance(exception, AppError):
        logger.error("AppError: {}", exception)
        text = str(exception) or "Произошла ошибка"

        if update.callback_query:
            try:
                await update.callback_query.answer(text=text, show_alert=True)
            except TelegramAPIError as e:
                logger.warning("Не удалось отправить алерт об ошибке: {}", e)
            return True
        if update.message:
            try:
                await update.message.answer(text=text)
            except TelegramAPIError as e:
                logger.warning("Не удалось отправить сообщение об ошибке: {}", e)
            return True
        return True

    logger.opt(exception=exception).error("Необработанная ошибка при обработке апдейта")
    if update.callback_query:
        try:
            await update.callback_query.answer(
                text="Произошла внутренняя ошибка. Попробуйте позже.",
                show_alert=True,
            )
        except TelegramAPIError as e:
            logger.warning("Не удалось отправить алерт о внутренней ошибке: {}", e)
        return True
    return False
