from abc import ABC, abstractmethod
from datetime import datetime

from src.domain.models.alerts import Alert, AlertFilters, AlertType, StockShortage
from src.shared.pagination import Page


class AlertsPort(ABC):
    """Alertas que requieren atención del vendedor."""

    @abstractmethod
    async def create(
        self, order_id: int, alert_type: AlertType, info: list[StockShortage], now: datetime
    ) -> Alert:
        """Crea la alerta.

        Si ya existe una para `(order_id, alert_type)`, la deja como está y la devuelve.
        """

    @abstractmethod
    async def resolve(self, order_id: int, alert_type: AlertType, now: datetime) -> Alert | None:
        """Resuelve la alerta abierta. Devuelve `None` si no había una abierta."""

    @abstractmethod
    async def list_alerts(self, filters: AlertFilters, page: int, page_size: int) -> Page[Alert]:
        """Alertas por `created_at` descendente. Una `page` fuera de rango se ajusta a la última."""
