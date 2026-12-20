from abc import ABC, abstractmethod

from src.domain.models.orders import Order, OrderFilters, UpsertResult
from src.shared.pagination import Page


class OrdersPort(ABC):
    """Órdenes guardadas por nosotros."""

    @abstractmethod
    async def upsert(self, order: Order) -> UpsertResult:
        """Guarda la orden con sus ítems.

        Solo pisa una orden existente si `order.last_updated` es posterior al guardado.
        """

    @abstractmethod
    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]:
        """Órdenes por `date_created` descendente. Una `page` fuera de rango se ajusta a la última."""
