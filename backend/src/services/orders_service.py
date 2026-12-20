import logging
from collections.abc import Awaitable, Callable
from datetime import date, datetime, time, timedelta, tzinfo

from src.domain.models.orders import (
    LogisticType,
    Order,
    OrderFilters,
    OrderStatus,
    OrderStockStatus,
    SyncResult,
    UpsertResult,
)
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.services.stock_service import StockService
from src.shared.exceptions import ConflictError, NotFoundError
from src.shared.pagination import Page

logger = logging.getLogger(__name__)

# Stock outcomes of a paid order that leave it ready to prepare from the seller's warehouse.
_QUEUEABLE_STOCK_STATUSES = frozenset(
    {
        OrderStockStatus.DEDUCTED,
        OrderStockStatus.UNTRACKED,
        OrderStockStatus.COUNTED_IN_SNAPSHOT,
    }
)

# A queue transition reads the order, applies the rules and writes conditionally. If the row
# left the queue in between, it is read once more: the second read sees the final state.
_QUEUE_TRANSITION_ATTEMPTS = 2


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
    """Órdenes: sincronización con el marketplace, listado y cola de despacho."""

    def __init__(
        self,
        marketplace_orders: MarketplaceOrdersPort,
        orders: OrdersPort,
        stock_service: StockService,
        *,
        dispatch_timezone: tzinfo,
        flex_cutoff: time,
        clock: Callable[[], datetime],
    ) -> None:
        self._marketplace_orders = marketplace_orders
        self._orders = orders
        self._stock_service = stock_service
        self._dispatch_timezone = dispatch_timezone
        self._flex_cutoff = flex_cutoff
        self._clock = clock

    async def sync_order(self, order_id: int) -> SyncResult:
        """Trae la orden del marketplace, la guarda, aplica su efecto al stock y la encola."""
        order = await self._marketplace_orders.get_order(order_id)
        upsert = await self._orders.upsert(order)
        if upsert == UpsertResult.SKIPPED:
            return SyncResult(upsert=upsert, stock_status=None, required_dispatch_date=None)

        outcome = await self._stock_service.apply_order(order)
        dispatch_date = self._dispatch_date(order, outcome.stock_status)
        await self._orders.set_sync_effects(order.id, outcome.stock_status, dispatch_date)
        return SyncResult(
            upsert=upsert,
            stock_status=outcome.stock_status,
            required_dispatch_date=dispatch_date,
        )

    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]:
        return await self._orders.list_orders(filters, page, page_size)

    async def next_dispatch(self) -> Order | None:
        """La primera orden de la cola de despacho, sin sacarla. `None` si la cola está vacía."""
        return await self._orders.next_dispatch()

    async def mark_dispatched(self, order_id: int) -> Order:
        """Marca como despachada una orden de la cola y la devuelve."""
        return await self._leave_queue(
            order_id, _needs_dispatch, self._orders.mark_dispatched, "dispatched_at"
        )

    async def remove_from_dispatch(self, order_id: int) -> Order:
        """Saca a mano una orden de la cola de despacho y la devuelve."""
        return await self._leave_queue(
            order_id, _needs_removal, self._orders.remove_from_dispatch, "dispatch_removed_at"
        )

    def _dispatch_date(self, order: Order, stock_status: OrderStockStatus) -> date | None:
        if order.status != OrderStatus.PAID or stock_status not in _QUEUEABLE_STOCK_STATUSES:
            return None
        if order.date_closed is None:
            logger.warning(
                "Orden %s paga sin date_closed: no entra a la cola de despacho", order.id
            )
            return None
        return required_dispatch_date(
            order.logistic_type, order.date_closed, self._dispatch_timezone, self._flex_cutoff
        )

    async def _leave_queue(
        self,
        order_id: int,
        needs_write: Callable[[Order], bool],
        write: Callable[[int, datetime], Awaitable[None]],
        written_field: str,
    ) -> Order:
        for attempt in range(1, _QUEUE_TRANSITION_ATTEMPTS + 1):
            order = await self._orders.get_order(order_id)
            if order.required_dispatch_date is None:
                raise NotFoundError(f"La orden {order_id} nunca entró a la cola de despacho")
            if not needs_write(order):
                return order

            now = self._clock()
            try:
                await write(order_id, now)
            except ConflictError:
                if attempt == _QUEUE_TRANSITION_ATTEMPTS:
                    raise
                logger.warning(
                    "Orden %s: salió de la cola de despacho mientras se escribía; se vuelve a leer",
                    order_id,
                )
                continue
            return order.model_copy(update={written_field: now})

        raise AssertionError("unreachable: the last attempt either returns or re-raises")


def _needs_dispatch(order: Order) -> bool:
    """Reglas de `mark_dispatched` sobre una orden que entró a la cola."""
    if order.dispatched_at is not None:
        return False
    if order.dispatch_removed_at is not None:
        raise ConflictError(f"La orden {order.id} fue sacada de la cola de despacho")
    if order.status != OrderStatus.PAID:
        raise ConflictError(f"La orden {order.id} ya no está paga: su estado es {order.status}")
    return True


def _needs_removal(order: Order) -> bool:
    """Reglas de `remove_from_dispatch` sobre una orden que entró a la cola."""
    if order.dispatched_at is not None:
        raise ConflictError(f"La orden {order.id} ya fue despachada")
    return order.dispatch_removed_at is None and order.status == OrderStatus.PAID
