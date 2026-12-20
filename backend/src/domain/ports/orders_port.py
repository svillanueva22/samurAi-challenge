from abc import ABC, abstractmethod

from src.domain.models.orders import Order, OrderFilters, OrderStockStatus, UpsertResult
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

    @abstractmethod
    async def set_stock_status(self, order_id: int, stock_status: OrderStockStatus) -> None:
        """Guarda el efecto de la orden sobre el stock. Lanza `NotFoundError` si la orden no existe."""

