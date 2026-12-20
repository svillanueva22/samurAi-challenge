import logging
import re
from collections.abc import Callable
from datetime import datetime, timedelta

from src.domain.models.notifications import (
    MarketplaceNotification,
    NotificationStatus,
    ProcessOutcome,
    QueuedNotification,
    ReceiveResult,
)
from src.domain.ports.notifications_port import NotificationsPort
from src.services.orders_service import OrdersService
from src.shared.exceptions import ExternalAPIError, NotFoundError

logger = logging.getLogger(__name__)

# Meli sends several topics (orders_v2, items, questions...); only orders matter.
ORDERS_TOPIC = "orders_v2"
_ORDER_RESOURCE = re.compile(r"^/orders/(\d+)$")


class NotificationsService:
    """Ingesta de órdenes: recibe notificaciones del marketplace y las procesa desde la cola.

    Solo usa el port de su entidad (la cola). Las órdenes las sincroniza a través de
    OrdersService, que es el dueño de los ports de órdenes.
    """

    def __init__(
        self,
        notifications: NotificationsPort,
        orders_service: OrdersService,
        *,
        seller_id: int,
        max_attempts: int,
        retry_base: timedelta,
        lease: timedelta,
        clock: Callable[[], datetime],
        wake_worker: Callable[[], None],
    ) -> None:
        self._notifications = notifications
        self._orders_service = orders_service
        self._seller_id = seller_id
        self._max_attempts = max_attempts
        self._retry_base = retry_base
        self._lease = lease
        self._clock = clock
        self._wake_worker = wake_worker

    async def receive(self, notification: MarketplaceNotification) -> ReceiveResult:
        """Filtra la notificación y, si es una orden de nuestro vendedor, la encola."""
        if notification.topic != ORDERS_TOPIC:
            logger.info("Notificación %s ignorada: topic %s", notification.id, notification.topic)
            return ReceiveResult.IGNORED
        if notification.user_id != self._seller_id:
            logger.warning(
                "Notificación %s ignorada: es del vendedor %s, no del configurado",
                notification.id,
                notification.user_id,
            )
            return ReceiveResult.IGNORED

        if not await self._notifications.enqueue(notification, self._clock()):
            logger.info("Notificación %s duplicada", notification.id)
            return ReceiveResult.DUPLICATE

        self._wake_worker()
        return ReceiveResult.ENQUEUED

    async def process_next(self) -> ProcessOutcome | None:
        """Procesa la próxima notificación lista de la cola. Devuelve None si no hay ninguna."""
        queued = await self._notifications.claim_next(self._clock(), self._lease)
        if queued is None:
            return None

        notification_id = queued.notification.id
        match = _ORDER_RESOURCE.match(queued.notification.resource)
        if match is None:
            return await self._discard(
                notification_id, f"resource inválido: {queued.notification.resource}"
            )

        order_id = int(match.group(1))
        # How each error is handled is notification state, so it's decided here.
        try:
            sync = await self._orders_service.sync_order(order_id)
        except NotFoundError as exc:
            return await self._discard(notification_id, _describe(exc))
        except ExternalAPIError as exc:
            return await self._retry_or_fail(queued, _describe(exc))
        except Exception as exc:
            # InvalidExternalResponseError, a ConflictError that outlived StockService's own
            # retries, or an unexpected error. Not retried: the order is already saved, so a
            # retry would be SKIPPED and the stock never applied. FAILED keeps it visible.
            logger.exception("Falló el procesamiento de la notificación %s", notification_id)
            return await self._fail(notification_id, _describe(exc))

        await self._notifications.mark_done(notification_id, self._clock())
        logger.info(
            "Notificación %s procesada: orden %s %s, stock %s",
            notification_id,
            order_id,
            sync.upsert,
            sync.stock_status,
        )
        return ProcessOutcome(
            notification_id=notification_id, status=NotificationStatus.DONE, sync=sync
        )

    async def _discard(self, notification_id: str, reason: str) -> ProcessOutcome:
        await self._notifications.mark_discarded(notification_id, self._clock(), reason)
        logger.info("Notificación %s descartada: %s", notification_id, reason)
        return ProcessOutcome(
            notification_id=notification_id, status=NotificationStatus.DISCARDED, error=reason
        )

    async def _retry_or_fail(self, queued: QueuedNotification, error: str) -> ProcessOutcome:
        notification_id = queued.notification.id
        if queued.attempts >= self._max_attempts:
            return await self._fail(notification_id, error)

        # Exponential backoff: base, 2·base, 4·base... depending on the attempt that failed.
        next_attempt_at = self._clock() + self._retry_base * 2 ** (queued.attempts - 1)
        await self._notifications.schedule_retry(notification_id, next_attempt_at, error)
        logger.warning(
            "Notificación %s: intento %s falló (%s); reintento a las %s",
            notification_id,
            queued.attempts,
            error,
            next_attempt_at.isoformat(),
        )
        return ProcessOutcome(
            notification_id=notification_id,
            status=NotificationStatus.PENDING,
            next_attempt_at=next_attempt_at,
            error=error,
        )

    async def _fail(self, notification_id: str, error: str) -> ProcessOutcome:
        await self._notifications.mark_failed(notification_id, self._clock(), error)
        logger.error("Notificación %s falló: %s", notification_id, error)
        return ProcessOutcome(
            notification_id=notification_id, status=NotificationStatus.FAILED, error=error
        )


def _describe(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"
