import ipaddress

from fastapi import APIRouter, Depends, HTTPException, Request, status
from loguru import logger

from src.core.config import settings
from src.services.payment.exceptions import PaymentServiceError
from src.services.payment.yookassa import YooKassaProvider
from src.services.payment_processor import ProcessPaymentUseCase

from .dependencies import get_payment_process, get_yookassa_provider

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])

YOOKASSA_IP_NETWORKS = (
    ipaddress.ip_network("185.71.76.0/27"),
    ipaddress.ip_network("185.71.77.0/27"),
    ipaddress.ip_network("77.75.153.0/25"),
    ipaddress.ip_network("77.75.156.11/32"),
    ipaddress.ip_network("77.75.156.35/32"),
    ipaddress.ip_network("77.75.154.128/25"),
    ipaddress.ip_network("2a02:5180::/32"),
)


def _extract_client_ip(request: Request) -> str | None:
    peer_host = request.client.host if request.client else None
    if not peer_host:
        return None

    try:
        peer_ip = ipaddress.ip_address(peer_host)
    except ValueError:
        return None

    # Доверяем прокси-заголовкам только если запрос пришёл от локального/приватного reverse proxy
    if peer_ip.is_private or peer_ip.is_loopback:
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            parts = [part.strip() for part in forwarded_for.split(",") if part.strip()]
            if parts:
                return parts[-1]

    return peer_host


def _is_allowed_yookassa_ip(request: Request) -> bool:
    client_ip_str = _extract_client_ip(request)
    if not client_ip_str:
        return False

    try:
        client_ip = ipaddress.ip_address(client_ip_str)
    except ValueError:
        return False

    if settings.DEBUG and client_ip.is_loopback:
        return True

    return any(client_ip in network for network in YOOKASSA_IP_NETWORKS)


@router.post("/yookassa")
async def yookassa_webhook(
    request: Request,
    yookassa_provider: YooKassaProvider = Depends(get_yookassa_provider),
    payment_process: ProcessPaymentUseCase = Depends(get_payment_process),
):
    if not _is_allowed_yookassa_ip(request):
        logger.warning(
            "[YooKassa] Отклонён вебхук с неразрешённого IP: {}",
            _extract_client_ip(request),
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)

    try:
        body = await request.json()
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON"
        )

    if not isinstance(body, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid payload"
        )

    event = body.get("event")
    payment_obj = body.get("object")
    if event != "payment.succeeded" or not isinstance(payment_obj, dict):
        return {"status": "ignored"}

    payment_id = payment_obj.get("id")
    payment_status = payment_obj.get("status")

    if not isinstance(payment_id, str) or not payment_id or payment_status != "succeeded":
        return {"status": "ignored"}

    try:
        verified_amount = await yookassa_provider.check_payment(payment_id)
    except PaymentServiceError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)

    if verified_amount is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)

    await payment_process.execute(
        provider_payment_id=payment_id,
        verified_amount=verified_amount,
    )
    return {"status": "ok"}
