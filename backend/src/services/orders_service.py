from datetime import date, datetime, time, timedelta, tzinfo

from src.domain.models.orders import LogisticType, Order, OrderFilters, SyncResult, UpsertResult
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.services.stock_service import StockService
from src.shared.pagination import Page


def required_dispatch_date(
    logistic_type: LogisticType | None,
    date_closed: datetime,
    dispatch_timezone: tzinfo,
    flex_cutoff: time,
) -> date | None:
    """Calcula la fecha límite de despacho de una orden, o `None` si no entra a la cola.

    El marketplace manda `date_closed` con un offset que no es el de Argentina (por ejemplo
    `-04:00`), así que se convierte a `dispatch_timezone` antes de decidir el día: usar la hora tal
    cual llega, o UTC, da la fecha equivocada cerca de los cortes.

    Regla (días corridos, sin fines de semana ni feriados), sobre la hora local del pago:
    - `self_service`: si es anterior a `flex_cutoff`, el mismo día; si no (el corte incluido),
      el día siguiente.
    - `cross_docking` y `drop_off`: el día siguiente.
    - `fulfillment` sale del depósito del marketplace y `None` no tiene envío: devuelve `None`.

    Lanza `ValueError` si `date_closed` no tiene zona horaria.
    """
    if date_closed.tzinfo is None:
        raise ValueError("Se esperaba una fecha con zona horaria")
    local = date_closed.astimezone(dispatch_timezone)
    if logistic_type == LogisticType.SELF_SERVICE:
        if local.time() < flex_cutoff:
            return local.date()
        return local.date() + timedelta(days=1)
    if logistic_type in (LogisticType.CROSS_DOCKING, LogisticType.DROP_OFF):
        return local.date() + timedelta(days=1)
    return None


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
        # The date is computed in a later step; until then no order enters the queue.
        await self._orders.set_sync_effects(order.id, outcome.stock_status, None)
        return SyncResult(upsert=upsert, stock_status=outcome.stock_status)

    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]:
        return await self._orders.list_orders(filters, page, page_size)
