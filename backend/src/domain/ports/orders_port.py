from abc import ABC, abstractmethod
from datetime import date, datetime

from src.domain.models.orders import Order, OrderFilters, OrderStockStatus, UpsertResult
from src.shared.pagination import Page


class OrdersPort(ABC):
    """Órdenes guardadas por nosotros."""

    @abstractmethod
    async def upsert(self, order: Order) -> UpsertResult:
        """Guarda la orden con sus ítems.

        Solo pisa una orden existente si `order.last_updated` es posterior al guardado.
        No escribe los campos nuestros (`stock_status` y los de despacho).
        """

    @abstractmethod
    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]:
        """Órdenes por `date_created` descendente.

        Una `page` fuera de rango se ajusta a la última.
        """

    @abstractmethod
    async def find_orders(self, order_ids: list[int]) -> dict[int, Order]:
        """Las órdenes que existen, con sus ítems, por id. Los ids inexistentes no aparecen."""

    @abstractmethod
    async def get_order(self, order_id: int) -> Order:
        """La orden con sus ítems y sus campos de despacho. Lanza `NotFoundError` si no existe."""

    @abstractmethod
    async def set_sync_effects(
        self, order_id: int, stock_status: OrderStockStatus, required_dispatch_date: date | None
    ) -> None:
        """Guarda en una sola transacción los efectos de sincronizar la orden.

        Siempre escribe `stock_status`. Escribe `required_dispatch_date` solo si la orden
        todavía no tiene una: la fecha nunca se recalcula.
        Lanza `NotFoundError` si la orden no existe.
        """

    @abstractmethod
    async def next_dispatch(self) -> Order | None:
        """La primera orden de la cola de despacho, con sus ítems, sin sacarla de la cola.

        Orden: `required_dispatch_date`, `date_closed` y `id`. `None` si la cola está vacía.
        """

    @abstractmethod
    async def list_dispatch_queue(self, page: int, page_size: int) -> Page[Order]:
        """La cola de despacho completa, con sus ítems, en el mismo orden que `next_dispatch`.

        Una `page` fuera de rango se ajusta a la última.
        """

    @abstractmethod
    async def mark_dispatched(self, order_id: int, now: datetime) -> None:
        """Marca la orden como despachada en `now`, solo si sigue en la cola.

        Lanza `NotFoundError` si la orden no existe y `ConflictError` si existe pero
        ya no está en la cola.
        """

    @abstractmethod
    async def remove_from_dispatch(self, order_id: int, now: datetime) -> None:
        """Saca la orden de la cola en `now`, solo si sigue en ella.

        Lanza `NotFoundError` si la orden no existe y `ConflictError` si existe pero
        ya no está en la cola.
        """
