from enum import StrEnum


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    CANCELLED = "cancelled"


class PaymentProvider(StrEnum):
    YOOKASSA = "yookassa"
    BALANCE = "balance"


class TariffCategory(StrEnum):
    DEFAULT = "default"
    WHITELIST = "whitelist"


class InvoiceOperation(StrEnum):
    BUY = "buy"
    EXTEND = "extend"
    CHANGE = "change"


class SubscriptionStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    LIMITED = "limited"
    EXPIRED = "expired"


class StageNotification(StrEnum):
    EXPIRING_3D = "expiring_3d"
    EXPIRING_2D = "expiring_2d"
    EXPIRING_1D = "expiring_1d"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
