from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.enums import PaymentProvider
from src.database.models.invoice import Invoice
from src.database.repositories.user import UserRepository


@dataclass(frozen=True)
class BonusResult:
    referrer_tg_id: int
    amount: Decimal


class BonusService:
    def __init__(self, session: AsyncSession, user_repo: UserRepository) -> None:
        self.session: AsyncSession = session
        self.user_repo: UserRepository = user_repo

    async def process_referral_bonus(self, invoice: Invoice) -> BonusResult | None:
        if invoice.provider == PaymentProvider.BALANCE:
            return None

        referrer_id = invoice.user.referrer_id
        if referrer_id is None:
            return None

        bonus_amount = (Decimal(str(invoice.amount)) * Decimal("0.20")).quantize(
            Decimal("0.01")
        )
        referrer = await self.user_repo.increment_balance(
            user_id=referrer_id, amount=bonus_amount
        )
        if referrer is None:
            return None
        return BonusResult(referrer_tg_id=referrer.telegram_id, amount=bonus_amount)
