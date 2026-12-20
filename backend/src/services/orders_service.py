from src.domain.models.orders import Order, OrderFilters, UpsertResult
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.shared.pagination import Page


class OrdersService:
    def __init__(self, marketplace_orders: MarketplaceOrdersPort, orders: OrdersPort) -> None:
        self._marketplace_orders = marketplace_orders
        self._orders = orders

    async def sync_order(self, order_id: int) -> UpsertResult:
        """Trae la orden del marketplace y la guarda con sus ítems.

        Si la versión guardada es igual o más nueva, no la pisa (`SKIPPED`).
        Propaga los errores del marketplace (NotFoundError, ExternalAPIError,
        InvalidExternalResponseError): qué hacer con ellos lo decide quien llama.
        """
        order = await self._marketplace_orders.get_order(order_id)
        return await self._orders.upsert(order)

    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]:
        return await self._orders.list_orders(filters, page, page_size)
