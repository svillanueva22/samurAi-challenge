import logging
from collections.abc import Awaitable, Callable
from datetime import date, datetime, time, timedelta, tzinfo

from src.domain.models.alerts import Alert, AlertFilters
from src.domain.models.orders import (
    DueStatus,
    FulfillmentStatus,
    ListedOrder,
    LogisticType,
    Order,
    OrderFilters,
    OrderStatus,
    OrderStockStatus,
    QueuedOrder,
    SyncResult,
    UnfulfillableLine,
    UnfulfillableOrder,
    UpsertResult,
)
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.services.alerts_service import AlertsService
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

# Marketplace statuses of an order that hasn't been paid yet.
_AWAITING_PAYMENT_STATUSES = frozenset(
    {
        OrderStatus.CONFIRMED,
        OrderStatus.PAYMENT_REQUIRED,
        OrderStatus.PAYMENT_IN_PROCESS,
        OrderStatus.PARTIALLY_PAID,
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


def due_status(required_dispatch_date: date, today: date) -> DueStatus:
    """Qué tan cerca está la fecha límite respecto de `today` (el día actual en Argentina).

    `later` solo aparece si la fecha es posterior a mañana, por ejemplo si el pago llegó con
    una fecha futura: la regla de despacho nunca da más de un día después del pago.
    """
    if required_dispatch_date < today:
        return DueStatus.OVERDUE
    if required_dispatch_date == today:
        return DueStatus.TODAY
    if required_dispatch_date == today + timedelta(days=1):
        return DueStatus.TOMORROW
    return DueStatus.LATER


def fulfillment_status(order: Order) -> FulfillmentStatus:
    """La situación de despacho de la orden, con esta precedencia:

    1. Despachada o sacada de la cola por el vendedor: es lo último que hizo con ella, aunque
       después el marketplace la haya cancelado.
    2. Cancelada: `stock_returned` si había descontado stock y se devolvió.
    3. Paga: en la cola si entró (`required_dispatch_date`), sin stock si no alcanzó, o Full.
    4. Pendiente de pago.
    5. Cualquier otro caso: `none`.
    """
    if order.dispatched_at is not None:
        return FulfillmentStatus.DISPATCHED
    if order.dispatch_removed_at is not None:
        return FulfillmentStatus.REMOVED
    if order.status == OrderStatus.CANCELLED:
        if order.stock_status == OrderStockStatus.RETURNED:
            return FulfillmentStatus.STOCK_RETURNED
        return FulfillmentStatus.CANCELLED
    if order.status == OrderStatus.PAID:
        if order.required_dispatch_date is not None:
            return FulfillmentStatus.QUEUED
        if order.stock_status == OrderStockStatus.INSUFFICIENT:
            return FulfillmentStatus.INSUFFICIENT_STOCK
        if order.stock_status == OrderStockStatus.FULFILLMENT:
            return FulfillmentStatus.FULFILLMENT
        return FulfillmentStatus.NONE
    if order.status in _AWAITING_PAYMENT_STATUSES:
        return FulfillmentStatus.AWAITING_PAYMENT
    return FulfillmentStatus.NONE


class OrdersService:
    """Órdenes: sincronización con el marketplace, listado y cola de despacho."""

    def __init__(
        self,
        marketplace_orders: MarketplaceOrdersPort,
        orders: OrdersPort,
        stock_service: StockService,
        alerts_service: AlertsService,
        *,
        dispatch_timezone: tzinfo,
        flex_cutoff: time,
        clock: Callable[[], datetime],
    ) -> None:
        self._marketplace_orders = marketplace_orders
        self._orders = orders
        self._stock_service = stock_service
        self._alerts_service = alerts_service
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

    async def list_orders(
        self, filters: OrderFilters, page: int, page_size: int
    ) -> Page[ListedOrder]:
        """Órdenes por fecha de creación descendente, cada una con su situación de despacho."""
        orders = await self._orders.list_orders(filters, page, page_size)
        return Page[ListedOrder](
            items=[
                ListedOrder(**dict(order), fulfillment_status=fulfillment_status(order))
                for order in orders.items
            ],
            total=orders.total,
            page=orders.page,
            page_size=orders.page_size,
        )

    async def list_dispatch_queue(self, page: int, page_size: int) -> Page[QueuedOrder]:
        """La cola de despacho en orden de preparación, con qué tan cerca está cada fecha límite."""
        queue = await self._orders.list_dispatch_queue(page, page_size)
        today = self._today()
        return Page[QueuedOrder](
            items=[
                QueuedOrder(
                    **dict(order),
                    # Every order in the queue has a date: it's part of the queue condition.
                    due_status=due_status(order.required_dispatch_date, today),
                )
                for order in queue.items
            ],
            total=queue.total,
            page=queue.page,
            page_size=queue.page_size,
        )

    async def list_unfulfillable(self, page: int, page_size: int) -> Page[UnfulfillableOrder]:
        """Órdenes con una alerta abierta de stock insuficiente, por alerta más reciente.

        No entran a la cola, así que la fecha límite se calcula acá con la regla de la cola,
        sin guardarla.
        """
        alerts = await self._alerts_service.list_alerts(
            AlertFilters(resolved=False), page, page_size
        )
        orders = await self._orders.find_orders([alert.order_id for alert in alerts.items])
        today = self._today()
        items = []
        for alert in alerts.items:
            order = orders.get(alert.order_id)
            if order is None:
                # alerts.order_id references orders: only a broken database gets here.
                logger.error("Alerta %s de la orden %s inexistente", alert.id, alert.order_id)
                continue
            items.append(self._unfulfillable(alert, order, today))
        return Page[UnfulfillableOrder](
            items=items, total=alerts.total, page=alerts.page, page_size=alerts.page_size
        )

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

    def _today(self) -> date:
        return self._clock().astimezone(self._dispatch_timezone).date()

    def _unfulfillable(self, alert: Alert, order: Order, today: date) -> UnfulfillableOrder:
        dispatch_date = (
            required_dispatch_date(
                order.logistic_type, order.date_closed, self._dispatch_timezone, self._flex_cutoff
            )
            if order.date_closed is not None
            else None
        )
        titles: dict[str, str] = {}
        for item in order.items:
            if item.sku is not None:
                titles.setdefault(item.sku, item.title)
        return UnfulfillableOrder(
            order_id=order.id,
            alert_id=alert.id,
            alerted_at=alert.created_at,
            logistic_type=order.logistic_type,
            date_closed=order.date_closed,
            required_dispatch_date=dispatch_date,
            due_status=due_status(dispatch_date, today) if dispatch_date is not None else None,
            lines=[
                UnfulfillableLine(
                    sku=shortage.sku,
                    title=titles.get(shortage.sku),
                    requested=shortage.requested,
                    available=shortage.available,
                    missing=shortage.requested - shortage.available,
                )
                for shortage in alert.info
            ],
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
