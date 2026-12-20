import logging
from collections.abc import Callable
from datetime import datetime

from src.domain.models.alerts import Alert, StockShortage
from src.domain.models.orders import LogisticType, Order, OrderStatus, OrderStockStatus
from src.domain.models.stock import (
    InitialStockLoad,
    MovementKind,
    Product,
    SkuStock,
    StockMovement,
    StockOutcome,
)
from src.domain.ports.stock_port import StockPort
from src.domain.ports.warehouse_stock_port import WarehouseStockPort
from src.services.alerts_service import AlertsService
from src.services.publications_service import PublicationsService
from src.shared.exceptions import ConflictError, InvalidExternalResponseError

logger = logging.getLogger(__name__)


class StockService:
    """Stock por SKU: la carga inicial, el efecto de cada orden y la consulta de un SKU.

    Solo usa los ports de stock. Las pausas y reactivaciones las delega en PublicationsService
    y las alertas en AlertsService.

    El stock nunca queda negativo: se lee, se valida y se descuenta con el stock leído como
    esperado. Si otra escritura lo cambió en el medio (`ConflictError`), se vuelve a leer y a
    validar, hasta `max_conflict_attempts` veces.
    """

    def __init__(
        self,
        stock: StockPort,
        warehouse_stock: WarehouseStockPort,
        publications_service: PublicationsService,
        alerts_service: AlertsService,
        *,
        seller_id: int,
        clock: Callable[[], datetime],
        max_conflict_attempts: int = 3,
    ) -> None:
        if max_conflict_attempts < 1:
            raise ValueError("max_conflict_attempts tiene que ser al menos 1")
        self._stock = stock
        self._warehouse_stock = warehouse_stock
        self._publications_service = publications_service
        self._alerts_service = alerts_service
        self._seller_id = seller_id
        self._clock = clock
        self._max_conflict_attempts = max_conflict_attempts

    async def load_initial_stock(self) -> InitialStockLoad:
        """Carga el conteo del depósito y el catálogo. Se llama una vez, al arrancar.

        Los SKUs del catálogo que no están en el conteo se crean con stock 0. Las variaciones
        de los SKUs en 0 se guardan pausadas por falta de stock.
        Lanza `InvalidExternalResponseError` si el conteo es de otro vendedor.
        """
        snapshot = await self._warehouse_stock.get_snapshot()
        if snapshot.seller_id != self._seller_id:
            raise InvalidExternalResponseError(
                f"El conteo del depósito es del vendedor {snapshot.seller_id},"
                f" no del configurado ({self._seller_id})"
            )
        catalog = await self._publications_service.fetch_catalog()

        quantities = dict(snapshot.quantities)
        catalog_skus = {v.sku for p in catalog for v in p.variations if v.sku is not None}
        for sku in sorted(catalog_skus - quantities.keys()):
            logger.warning("El SKU %s está en el catálogo pero no en el conteo: stock 0", sku)
            quantities[sku] = 0

        products = [
            Product(sku=sku, stock=quantity, counted_at=snapshot.as_of)
            for sku, quantity in sorted(quantities.items())
        ]
        await self._stock.create_products(products)

        out_of_stock_skus = [product.sku for product in products if product.stock == 0]
        publications = await self._publications_service.save_catalog(
            catalog, set(out_of_stock_skus)
        )
        return InitialStockLoad(
            products=products, out_of_stock_skus=out_of_stock_skus, publications=publications
        )

    async def apply_order(self, order: Order) -> StockOutcome:
        """Aplica al stock la versión de la orden que se acaba de guardar.

        `paid` descuenta (todo o nada) y `cancelled` devuelve lo descontado. Es idempotente:
        el ledger de movimientos dice qué ya se aplicó. Cualquier otro status no toca el stock.
        Lanza `ConflictError` si el stock cambió en cada uno de los intentos.
        """
        if order.status == OrderStatus.PAID:
            return await self._apply_paid(order)
        if order.status == OrderStatus.CANCELLED:
            return await self._apply_cancelled(order)
        return _outcome(OrderStockStatus.NONE)

    async def get_sku(self, sku: str) -> SkuStock:
        """El stock del SKU y sus publicaciones. Lanza `NotFoundError` si el SKU no existe."""
        product = await self._stock.get_product(sku)
        publications = await self._publications_service.list_by_sku(sku)
        return SkuStock(
            sku=product.sku,
            stock=product.stock,
            counted_at=product.counted_at,
            publications=publications,
        )

    # --- paid ------------------------------------------------------------------------------

    async def _apply_paid(self, order: Order) -> StockOutcome:
        if order.logistic_type == LogisticType.FULFILLMENT:
            return _outcome(OrderStockStatus.FULFILLMENT)

        tracked = [line for line in order.items if line.sku is not None]
        if not tracked:
            return _outcome(OrderStockStatus.UNTRACKED)

        skus = sorted({line.sku for line in tracked})
        for attempt in range(1, self._max_conflict_attempts + 1):
            products = await self._stock.find_products(skus)
            # A line paid at or before the warehouse count is already subtracted in it.
            pending = [
                line
                for line in tracked
                if not _counted_in_snapshot(products.get(line.sku), order.date_closed)
            ]
            if not pending:
                return _outcome(OrderStockStatus.COUNTED_IN_SNAPSHOT)

            ledger = await self._stock.find_movements(order.id)
            if any(movement.kind == MovementKind.SALE for movement in ledger):
                return _outcome(OrderStockStatus.DEDUCTED)

            requested: dict[str, int] = {}
            for line in pending:
                requested[line.sku] = requested.get(line.sku, 0) + line.quantity

            shortages = _shortages(requested, products)
            if shortages:
                alert = await self._alerts_service.raise_insufficient_stock(order.id, shortages)
                logger.info("Orden %s sin stock suficiente: %s", order.id, shortages)
                return _outcome(OrderStockStatus.INSUFFICIENT, alert=alert)

            now = self._clock()
            movements = [
                StockMovement(
                    order_id=order.id,
                    sku=sku,
                    kind=MovementKind.SALE,
                    quantity=quantity,
                    created_at=now,
                )
                for sku, quantity in sorted(requested.items())
            ]
            expected_stock = {sku: products[sku].stock for sku in requested}
            try:
                updated = await self._stock.record_movements(movements, expected_stock)
            except ConflictError:
                if attempt == self._max_conflict_attempts:
                    raise
                logger.warning(
                    "Orden %s: el stock cambió mientras se aplicaba (intento %s); se vuelve a leer",
                    order.id,
                    attempt,
                )
                continue

            paused_skus = sorted(product.sku for product in updated if product.stock == 0)
            for sku in paused_skus:
                await self._publications_service.pause_sku(sku)
            # It may have been insufficient in a previous version of the order.
            alert = await self._alerts_service.resolve_for_order(order.id)
            return _outcome(
                OrderStockStatus.DEDUCTED, movements=movements, paused_skus=paused_skus, alert=alert
            )

        raise AssertionError("unreachable: the last attempt either returns or re-raises")

    # --- cancelled -------------------------------------------------------------------------

    async def _apply_cancelled(self, order: Order) -> StockOutcome:
        # A cancelled order no longer needs attention, whether or not it deducted.
        alert = await self._alerts_service.resolve_for_order(order.id)

        for attempt in range(1, self._max_conflict_attempts + 1):
            ledger = await self._stock.find_movements(order.id)
            sold = {m.sku: m.quantity for m in ledger if m.kind == MovementKind.SALE}
            returned = {m.sku for m in ledger if m.kind == MovementKind.RETURN}
            if not sold:
                return _outcome(OrderStockStatus.NONE, alert=alert)
            to_return = {sku: quantity for sku, quantity in sold.items() if sku not in returned}
            if not to_return:
                return _outcome(OrderStockStatus.RETURNED, alert=alert)

            # A sold SKU always exists: the ledger references the product.
            products = await self._stock.find_products(sorted(to_return))
            expected_stock = {sku: products[sku].stock for sku in to_return}
            now = self._clock()
            movements = [
                StockMovement(
                    order_id=order.id,
                    sku=sku,
                    kind=MovementKind.RETURN,
                    quantity=quantity,
                    created_at=now,
                )
                for sku, quantity in sorted(to_return.items())
            ]
            try:
                updated = await self._stock.record_movements(movements, expected_stock)
            except ConflictError:
                if attempt == self._max_conflict_attempts:
                    raise
                logger.warning(
                    "Orden %s: el stock cambió mientras se aplicaba (intento %s); se vuelve a leer",
                    order.id,
                    attempt,
                )
                continue

            reactivated_skus = sorted(
                product.sku
                for product in updated
                if expected_stock[product.sku] == 0 and product.stock > 0
            )
            for sku in reactivated_skus:
                await self._publications_service.reactivate_sku(sku)
            return _outcome(
                OrderStockStatus.RETURNED,
                movements=movements,
                reactivated_skus=reactivated_skus,
                alert=alert,
            )

        raise AssertionError("unreachable: the last attempt either returns or re-raises")


def _counted_in_snapshot(product: Product | None, date_closed: datetime | None) -> bool:
    """Whether the warehouse count already includes a line paid at `date_closed`."""
    return product is not None and date_closed is not None and product.counted_at >= date_closed


def _shortages(requested: dict[str, int], products: dict[str, Product]) -> list[StockShortage]:
    shortages = []
    for sku, quantity in sorted(requested.items()):
        product = products.get(sku)
        available = product.stock if product is not None else 0
        if available < quantity:
            shortages.append(StockShortage(sku=sku, requested=quantity, available=available))
    return shortages


def _outcome(
    stock_status: OrderStockStatus,
    *,
    movements: list[StockMovement] | None = None,
    paused_skus: list[str] | None = None,
    reactivated_skus: list[str] | None = None,
    alert: Alert | None = None,
) -> StockOutcome:
    return StockOutcome(
        stock_status=stock_status,
        movements=movements or [],
        paused_skus=paused_skus or [],
        reactivated_skus=reactivated_skus or [],
        alert=alert,
    )
