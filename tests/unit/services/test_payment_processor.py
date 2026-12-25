from contextlib import asynccontextmanager
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from src.core.enums import PaymentProvider
from src.database.models.invoice import Invoice
from src.database.models.subscription import Subscription
from src.database.models.tariff import Tariff
from src.database.models.user import User
from src.database.repositories.invoice import InvoiceRepository
from src.database.repositories.user import UserRepository
from src.services.bonus import BonusResult, BonusService
from src.services.notification import NotificationService
from src.services.payment_processor import ProcessPaymentUseCase
from src.services.subscription import GrantResult, SubscriptionService


@pytest.fixture
def session_mock() -> AsyncMock:
    session = AsyncMock()

    @asynccontextmanager
    async def fake_begin():
        yield None

    session.begin = fake_begin
    return session


@pytest.fixture
def invoice_repo_mock():
    return AsyncMock(spec=InvoiceRepository)


@pytest.fixture
def subscription_service_mock() -> AsyncMock:
    return AsyncMock(spec=SubscriptionService)


@pytest.fixture
def notifier_mock() -> AsyncMock:
    return AsyncMock(spec=NotificationService)


@pytest.fixture
def bonus_service_mock() -> AsyncMock:
    mock = AsyncMock(spec=BonusService)
    mock.process_referral_bonus.return_value = None
    return mock


@pytest.fixture
def use_case(
    session_mock,
    invoice_repo_mock,
    subscription_service_mock,
    notifier_mock,
    bonus_service_mock,
) -> ProcessPaymentUseCase:
    return ProcessPaymentUseCase(
        session=session_mock,
        invoice_repo=invoice_repo_mock,
        subscription_service=subscription_service_mock,
        notifier=notifier_mock,
        bonus_service=bonus_service_mock,
    )


async def test_returns_false_if_payment_aleready_process(
    use_case, invoice_repo_mock, subscription_service_mock, notifier_mock
):
    invoice_repo_mock.mark_as_paid_if_pending.return_value = None
    result = await use_case.execute(provider_payment_id="pay_228")

    assert result is False
    invoice_repo_mock.get_with_relations.assert_not_called()
    subscription_service_mock.grant_subscription_for_invoice.assert_not_called()
    notifier_mock.notify_payment_success.assert_not_called()


async def test_execute_grants_subscription_and_notifies_user(
    use_case,
    invoice_repo_mock,
    subscription_service_mock,
    notifier_mock,
    bonus_service_mock,
):
    user = User(id=5, telegram_id=555)
    tariff = Tariff(id=88, name="Other")
    marked_invoice = Invoice(id=7, operation="buy", amount=Decimal("300.00"))
    full_invoice = Invoice(
        id=7, operation="extend", amount=Decimal("300.00"), user=user, tariff=tariff
    )

    sub = Subscription(id=90)
    grant_result = GrantResult(subscription=sub, converted_days=5)

    invoice_repo_mock.mark_as_paid_if_pending.return_value = marked_invoice
    invoice_repo_mock.get_with_relations.return_value = full_invoice
    subscription_service_mock.grant_subscription_for_invoice.return_value = grant_result
    bonus_service_mock.process_referral_bonus.return_value = BonusResult(
        referrer_tg_id=777, amount=Decimal("60.00")
    )

    result = await use_case.execute(
        provider_payment_id="pay_222", verified_amount=Decimal("300.00")
    )

    invoice_repo_mock.get_with_relations.assert_called_once_with(invoice_id=7)
    subscription_service_mock.grant_subscription_for_invoice.assert_called_once_with(
        invoice=full_invoice
    )

    assert full_invoice.subscription_id == 90
    assert full_invoice.converted_days == 5

    notifier_mock.notify_referrer_bonus.assert_called_once_with(
        telegram_id=777, bonus_amount=Decimal("60.00")
    )
    notifier_mock.notify_payment_success.assert_called_once_with(
        telegram_id=555, operation="extend", user_sub=sub, user_tariff=tariff
    )

    assert result is True


async def test_execute_rejects_mismatched_verified_amount(
    use_case, invoice_repo_mock, subscription_service_mock, notifier_mock
):
    user = User(id=5, telegram_id=555)
    tariff = Tariff(id=88, name="Default")
    marked_invoice = Invoice(id=7, operation="buy", amount=Decimal("300.00"))
    full_invoice = Invoice(
        id=7, operation="buy", amount=Decimal("300.00"), user=user, tariff=tariff
    )

    invoice_repo_mock.mark_as_paid_if_pending.return_value = marked_invoice
    invoice_repo_mock.get_with_relations.return_value = full_invoice

    with pytest.raises(ValueError, match="Несовпадение суммы платежа"):
        await use_case.execute(
            provider_payment_id="pay_222", verified_amount=Decimal("1.00")
        )

    subscription_service_mock.grant_subscription_for_invoice.assert_not_called()
    notifier_mock.notify_payment_success.assert_not_called()


async def test_bonus_service_skips_balance_payments(session_mock):
    user_repo = AsyncMock(spec=UserRepository)
    service = BonusService(session=session_mock, user_repo=user_repo)
    invoice = Invoice(
        id=1,
        provider=PaymentProvider.BALANCE,
        amount=Decimal("300.00"),
        user=User(id=5, telegram_id=555, referrer_id=1),
    )

    result = await service.process_referral_bonus(invoice)

    assert result is None
    user_repo.increment_balance.assert_not_called()


async def test_bonus_service_quantizes_bonus_and_handles_missing_referrer(session_mock):
    user_repo = AsyncMock(spec=UserRepository)
    user_repo.increment_balance.return_value = None
    service = BonusService(session=session_mock, user_repo=user_repo)
    invoice = Invoice(
        id=2,
        provider=PaymentProvider.YOOKASSA,
        amount=Decimal("99.99"),
        user=User(id=5, telegram_id=555, referrer_id=1),
    )

    result = await service.process_referral_bonus(invoice)

    assert result is None
    user_repo.increment_balance.assert_called_once_with(
        user_id=1, amount=Decimal("20.00")
    )
