from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from src.domain.models.notifications import MarketplaceNotification, QueuedNotification


class NotificationsPort(ABC):
    """Cola persistente de notificaciones del marketplace. `now` siempre llega por parámetro."""

    @abstractmethod
    async def enqueue(self, notification: MarketplaceNotification, now: datetime) -> bool:
        """Encola la notificación como pending. Devuelve False si su `id` ya estaba."""

    @abstractmethod
    async def claim_next(self, now: datetime, lease: timedelta) -> QueuedNotification | None:
        """Toma la próxima lista para procesar y la pasa a processing hasta `now + lease`.

        Lista: pending con `next_attempt_at <= now`, o processing con el lease vencido.
        """

    @abstractmethod
    async def mark_done(self, notification_id: str, now: datetime) -> None: ...

    @abstractmethod
    async def mark_discarded(self, notification_id: str, now: datetime, reason: str) -> None: ...

    @abstractmethod
    async def schedule_retry(
        self, notification_id: str, next_attempt_at: datetime, error: str
    ) -> None: ...

    @abstractmethod
    async def mark_failed(self, notification_id: str, now: datetime, error: str) -> None: ...
