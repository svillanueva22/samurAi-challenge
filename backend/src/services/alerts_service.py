from collections.abc import Callable
from datetime import datetime

from src.domain.models.alerts import Alert, AlertFilters, AlertType, StockShortage
from src.domain.ports.alerts_port import AlertsPort
from src.shared.pagination import Page


class AlertsService:
    """Alertas que requieren atención del vendedor."""

    def __init__(self, alerts: AlertsPort, clock: Callable[[], datetime]) -> None:
        self._alerts = alerts
        self._clock = clock

    async def raise_insufficient_stock(self, order_id: int, shortages: list[StockShortage]) -> Alert:
        """Abre la alerta de stock insuficiente de la orden.

        Si ya había una (abierta o resuelta), la devuelve sin cambios.
        """
        return await self._alerts.create(
            order_id, AlertType.INSUFFICIENT_STOCK, shortages, self._clock()
        )

    async def resolve_for_order(self, order_id: int) -> Alert | None:
        """Resuelve la alerta de stock insuficiente de la orden. None si no había una abierta."""
        return await self._alerts.resolve(order_id, AlertType.INSUFFICIENT_STOCK, self._clock())

    async def list_alerts(self, filters: AlertFilters, page: int, page_size: int) -> Page[Alert]:
        return await self._alerts.list_alerts(filters, page, page_size)
