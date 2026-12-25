from decimal import Decimal

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.repositories.invoice import InvoiceRepository
from src.services.bonus import BonusResult, BonusService
from src.services.notification import NotificationService
from src.services.subscription import SubscriptionService


class ProcessPaymentUseCase:
    def __init__(
        self,
        session: AsyncSession,
        invoice_repo: InvoiceRepository,
        subscription_service: SubscriptionService,
        notifier: NotificationService,
        bonus_service: BonusService,
    ) -> None:
        self.session: AsyncSession = session
        self.invoice_repo: InvoiceRepository = invoice_repo
        self.subscriprion_service: SubscriptionService = subscription_service
        self.notifier: NotificationService = notifier
        self.bonus_service: BonusService = bonus_service

    async def execute(
        self,
        provider_payment_id: str,
        verified_amount: Decimal | None = None,
    ) -> bool:
        async with self.session.begin():
            updated_invoice = await self.invoice_repo.mark_as_paid_if_pending(
                provider_payment_id=provider_payment_id
            )
            if not updated_invoice:
                return False

            invoice = await self.invoice_repo.get_with_relations(
                invoice_id=updated_invoice.id
            )
            if verified_amount is not None and Decimal(str(invoice.amount)) != verified_amount:
                logger.error(
                    "Несовпадение суммы платежа {}: ожидалось {}, получено {}",
                    provider_payment_id,
                    invoice.amount,
                    verified_amount,
                )
                raise ValueError(
                    f"Несовпадение суммы платежа {provider_payment_id}: "
                    f"{verified_amount} != {invoice.amount}"
                )

            result = await self.subscriprion_service.grant_subscription_for_invoice(
                invoice=invoice
            )
            invoice.subscription_id = result.subscription.id
            invoice.converted_days = result.converted_days
            user_sub = result.subscription
            telegram_id = invoice.user.telegram_id
            operation = invoice.operation
            user_tariff = invoice.tariff

            bonus_result: (
                BonusResult | None
            ) = await self.bonus_service.process_referral_bonus(invoice=invoice)

        try:
            if bonus_result:
                await self.notifier.notify_referrer_bonus(
                    telegram_id=bonus_result.referrer_tg_id,
                    bonus_amount=bonus_result.amount,
                )

            await self.notifier.notify_payment_success(
                telegram_id=telegram_id,
                operation=operation,
                user_sub=user_sub,
                user_tariff=user_tariff,
            )

        except Exception as e:
            logger.exception(e)
        return True
