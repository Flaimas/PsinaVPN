from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup, InputMediaPhoto
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger

from src.bot.keyboards.callbacks import ManagmentSubCallback, ReferralMenuCallback
from src.common.bot_photos import DEFAULT_PHOTO
from src.core.enums import InvoiceOperation
from src.database.models.subscription import Subscription
from src.database.models.tariff import Tariff

try:
    DISPLAY_TZ = ZoneInfo("Europe/Moscow")
except ZoneInfoNotFoundError:
    DISPLAY_TZ = timezone(timedelta(hours=3))


class NotificationService:
    BUY_TEXT: str = (
        "🎉 <b>Оплата прошла успешно!</b>\n\n"
        "Ваша подписка успешно активирована и готова к работе.\n\n"
        "<b>Ссылка для подключения (нажмите что бы скопировать):</b>\n"
        "<blockquote><code>{sub_url}</code></blockquote>"
    )

    EXTEND_TEXT: str = (
        "🎉 <b>Оплата прошла успешно!</b>\n\n"
        "Подписка <b>{sub_name}</b> была успешно продлена до <b>{expired_at}</b>.\n\n"
        "Удачного пользования! Спасибо, что воспользовались нашим сервисом снова!"
    )

    def __init__(self, bot: Bot, dp: Dispatcher) -> None:
        self.bot = bot
        self.dp: Dispatcher = dp

    async def notify_payment_success(
        self,
        telegram_id: int,
        operation: InvoiceOperation,
        user_sub: Subscription,
        user_tariff: Tariff | None,
    ) -> None:
        state = self.dp.fsm.get_context(
            self.bot, chat_id=telegram_id, user_id=telegram_id
        )
        state_data = await state.get_data()
        payment_msg_id = state_data.get("payment_msg_id")
        await state.clear()

        builder = InlineKeyboardBuilder()
        if operation == InvoiceOperation.BUY or operation == InvoiceOperation.CHANGE:
            text = self.BUY_TEXT.format(sub_url=user_sub.sub_url)
            builder.button(text="Как подключиться?", callback_data="instructions")
        elif operation == InvoiceOperation.EXTEND:
            text = self.EXTEND_TEXT.format(
                sub_name=user_tariff.name if user_tariff else "NONE",
                expired_at=user_sub.expired_at.strftime("%d.%m.%Y"),
            )
            builder.button(text="Хорошо", callback_data="start")
        else:
            logger.error(f"Неизвестный тип операции платежа: {operation}.")
            return

        try:
            if payment_msg_id:
                try:
                    await self._edit_message_media(
                        message_id=payment_msg_id,
                        caption=text,
                        chat_id=telegram_id,
                        media=DEFAULT_PHOTO,
                        reply_markup=builder.as_markup(),
                    )
                    return
                except TelegramAPIError as e:
                    logger.warning(
                        f"Ошибка при попытке отредактировать сообщение, отправляем новое: {e}"
                    )

            await self.bot.send_photo(
                chat_id=telegram_id,
                photo=DEFAULT_PHOTO,
                caption=text,
                reply_markup=builder.as_markup(),
            )
            return

        except TelegramAPIError as e:
            logger.error(f"Не удалось отправить уведомление юзеру {telegram_id}: {e}")
            return

        except (ValueError, KeyError, AttributeError) as e:
            logger.exception(
                f"Ошибка в данных или форматировании для {telegram_id}: {e}"
            )
            return

    async def notify_referrer_bonus(
        self, telegram_id: int, bonus_amount: Decimal
    ) -> None:
        text = (
            "🎉 <b>Новый реферал принёс вам бонус!</b>\n\n"
            "Один из приглашённых вами пользователей оплатил подписку.\n"
            f"💰 Баланс пополнен на <b>+{int(bonus_amount)} ₽</b>\n\n"
            "Приглашайте больше друзей и получайте бонусы за каждую оплату 👇"
        )
        builder = InlineKeyboardBuilder()
        builder.button(
            text="Пригласить друга",
            callback_data=ReferralMenuCallback(),
            style="success",
        )
        builder.button(text="Главное меню", callback_data="start")
        builder.adjust(1, 1)
        try:
            await self.bot.send_message(
                chat_id=telegram_id, text=text, reply_markup=builder.as_markup()
            )
        except TelegramAPIError as e:
            logger.error(f"Не удалось отправить уведомление юзеру {telegram_id}: {e}")

    async def notify_subscription_expire(self, telegram_id: int, expire_at: datetime):
        now = datetime.now(UTC)

        if expire_at <= now:
            return
        else:
            days_left = (
                expire_at.astimezone(DISPLAY_TZ).date()
                - now.astimezone(DISPLAY_TZ).date()
            ).days

        if days_left == 0:
            when = "сегодня"
        elif days_left == 1:
            when = "завтра"
        else:
            when = f"через {days_left} дн."

        text = (
            f"<b>⚠️ Ваша подписка закончится {when}!</b>\n"
            "Продлите её, чтобы не потерять доступ к интернету без ограничений!"
        )
        builder = InlineKeyboardBuilder()
        builder.button(text="Продлить", callback_data=ManagmentSubCallback())
        await self.bot.send_photo(
            chat_id=telegram_id,
            photo=DEFAULT_PHOTO,
            caption=text,
            reply_markup=builder.as_markup(),
        )

    async def _edit_message_media(
        self,
        chat_id: int,
        message_id: int,
        media: str,
        caption: str,
        reply_markup: InlineKeyboardMarkup | None = None,
    ) -> None:
        await self.bot.edit_message_media(
            InputMediaPhoto(media=media, caption=caption),
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
        )

    async def _get_state_data(self, telegram_id) -> dict[str, Any]:
        state = self.dp.fsm.get_context(
            self.bot, chat_id=telegram_id, user_id=telegram_id
        )
        return await state.get_data()
