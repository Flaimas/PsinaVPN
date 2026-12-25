import asyncio
import uuid
from decimal import Decimal, InvalidOperation

from loguru import logger
from yookassa import Configuration, Payment
from yookassa.domain.exceptions import ApiError
from yookassa.domain.response import PaymentResponse as YooKassaResponse

from src.core.config import settings
from src.services.payment.exceptions import PaymentServiceError

from .base import BasePaymentProvider, PaymentInvoiceResult


class YooKassaProvider(BasePaymentProvider):
    def __init__(
        self, shop_id: str, secret_key: str, return_url: str | None = None
    ) -> None:
        Configuration.configure(shop_id, secret_key)
        self.return_url = (
            return_url or settings.YOOKASSA_RETURN_URL or settings.SUPPORT_URL
        )

    async def create_payment(
        self, amount: Decimal | float, description: str, user_id: int, **kwargs
    ):
        payload = {
            "amount": {"value": f"{amount:.2f}", "currency": "RUB"},
            "confirmation": {"type": "redirect", "return_url": self.return_url},
            "capture": True,
            "description": f"{description}",
            "metadata": {"user_id": f"{user_id}"},
        }

        try:
            payment: YooKassaResponse = await asyncio.to_thread(
                Payment.create, payload, uuid.uuid4()
            )
        except ApiError as e:
            logger.error(
                "[YooKassa] Ошибка API при создании платежа для user_id:{}: {}",
                user_id,
                e,
            )
            raise PaymentServiceError(
                "Ошибка на стороне платежной системы YooKassa"
            ) from e
        except (OSError, TimeoutError) as e:
            logger.error("[YooKass] Непредвиденная ошибка сети/сервера:{}", e)
            raise PaymentServiceError("Сервис оплаты веременно недоступен") from e

        return PaymentInvoiceResult(
            invoice_id=payment.id,  # type: ignore
            pay_url=payment.confirmation.confirmation_url,  # type: ignore
        )

    async def check_payment(self, payment_id: str) -> Decimal | None:
        try:
            payment_info = await asyncio.to_thread(Payment.find_one, payment_id)
        except ApiError as e:
            logger.warning(
                "[YooKassa] Не удалось подтвердить платёж {}: {}", payment_id, e
            )
            return None
        except (OSError, TimeoutError) as e:
            logger.error(
                "[YooKassa] Сетевая ошибка при проверке платежа {}: {}", payment_id, e
            )
            raise PaymentServiceError("Ошибка связи с YooKassa") from e

        if payment_info.status != "succeeded":
            return None

        amount_obj = payment_info.amount
        if not amount_obj or getattr(amount_obj, "currency", None) != "RUB":
            logger.warning(
                "[YooKassa] Некорректная валюта/сумма платежа {}: {}",
                payment_id,
                amount_obj,
            )
            return None

        try:
            return Decimal(str(amount_obj.value))
        except (InvalidOperation, TypeError, ValueError):
            logger.warning(
                "[YooKassa] Не удалось распарсить сумму платежа {}: {}",
                payment_id,
                amount_obj.value,
            )
            return None
