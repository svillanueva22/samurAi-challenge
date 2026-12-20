from fastapi import APIRouter
from pydantic import BaseModel

from src.config.dependencies import NotificationsServiceDep
from src.domain.models.notifications import MarketplaceNotification, ReceiveResult

router = APIRouter(tags=["webhooks"])


class WebhookResponse(BaseModel):
    result: ReceiveResult


@router.post("/webhooks/meli")
async def receive_meli_notification(
    notification: MarketplaceNotification, service: NotificationsServiceDep
) -> WebhookResponse:
    """Encola la notificación y responde enseguida; un worker la procesa después."""
    return WebhookResponse(result=await service.receive(notification))
