from src.domain.models.orders import Order, OrderFilters, SyncResult, UpsertResult
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.services.stock_service import StockService
from src.shared.pagination import Page


class OrdersService:
    def __init__(
        self,
        marketplace_orders: MarketplaceOrdersPort,
        orders: OrdersPort,
        stock_service: StockService,
    ) -> None:
        self._marketplace_orders = marketplace_orders
        self._orders = orders
        self._stock_service = stock_service

    async def sync_order(self, order_id: int) -> SyncResult:
        """Trae la orden del marketplace, la guarda con sus ítems y aplica su efecto al stock.

        Si la versión guardada es igual o más nueva, no la pisa ni toca el stock (`SKIPPED`).
        Propaga los errores del marketplace (NotFoundError, ExternalAPIError,
        InvalidExternalResponseError) y el `ConflictError` del stock (si siguió cambiando
        después de los reintentos de StockService): qué hacer con ellos lo decide quien llama.
        """
        order = await self._marketplace_orders.get_order(order_id)
        upsert = await self._orders.upsert(order)
        if upsert == UpsertResult.SKIPPED:
            return SyncResult(upsert=upsert, stock_status=None)

        outcome = await self._stock_service.apply_order(order)
        await self._orders.set_stock_status(order.id, outcome.stock_status)
        return SyncResult(upsert=upsert, stock_status=outcome.stock_status)

    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]:
        return await self._orders.list_orders(filters, page, page_size)
