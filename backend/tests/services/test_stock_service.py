from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from src.domain.models.alerts import Alert, AlertType, StockShortage
from src.domain.models.orders import (
    LogisticType,
    Order,
    OrderItem,
    OrderStatus,
    OrderStockStatus,
)
from src.domain.models.publications import (
    Listing,
    PauseReason,
    Publication,
    PublicationStatus,
    Variation,
    VariationStatus,
)
from src.domain.models.stock import (
    InitialStockLoad,
    MovementKind,
    Product,
    SkuStock,
    StockEntry,
    StockMovement,
    StockOutcome,
    StockSnapshot,
)
from src.domain.ports.stock_port import StockPort
from src.domain.ports.warehouse_stock_port import WarehouseStockPort
from src.services.alerts_service import AlertsService
from src.services.publications_service import PublicationsService
from src.services.stock_service import StockService
from src.shared.exceptions import ConflictError, InvalidExternalResponseError, NotFoundError
from src.shared.pagination import Page

SELLER_ID = 468424240
OTHER_SELLER_ID = 111111111
MAX_CONFLICT_ATTEMPTS = 3
NOW = datetime(2026, 10, 20, 15, 0, tzinfo=UTC)
COUNTED_AT = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)
PAID_AFTER_COUNT = datetime(2026, 10, 20, 12, 0, tzinfo=UTC)
PAID_BEFORE_COUNT = datetime(2026, 10, 20, 1, 30, tzinfo=UTC)
ORDER_ID = 2000006523481
SKU = "REM-NEG-M"
OTHER_SKU = "GOR-001"
UNKNOWN_SKU = "[UNKNOWN_SKU]"


def make_line(sku: str | None, quantity: int, item_id: str = "MLA1100000001") -> OrderItem:
    return OrderItem(
        item_id=item_id,
        variation_id=None,
        sku=sku,
        title="[TITLE]",
        quantity=quantity,
        unit_price=Decimal("18500"),
    )


def make_order(
    items: list[OrderItem],
    status: OrderStatus = OrderStatus.PAID,
    logistic_type: LogisticType = LogisticType.SELF_SERVICE,
    date_closed: datetime | None = PAID_AFTER_COUNT,
) -> Order:
    return Order(
        id=ORDER_ID,
        status=status,
        date_created=PAID_BEFORE_COUNT,
        date_closed=date_closed,
        last_updated=PAID_AFTER_COUNT,
        total_amount=Decimal("37000"),
        currency_id="ARS",
        shipping_id=44001,
        logistic_type=logistic_type,
        items=items,
    )


def make_product(sku: str, stock: int) -> Product:
    return Product(sku=sku, stock=stock, counted_at=COUNTED_AT)


def make_movement(sku: str, kind: MovementKind, quantity: int) -> StockMovement:
    return StockMovement(order_id=ORDER_ID, sku=sku, kind=kind, quantity=quantity, created_at=NOW)


def make_alert(shortages: list[StockShortage], resolved_at: datetime | None = None) -> Alert:
    return Alert(
        id=1,
        order_id=ORDER_ID,
        type=AlertType.INSUFFICIENT_STOCK,
        info=shortages,
        created_at=PAID_AFTER_COUNT,
        resolved_at=resolved_at,
    )


def make_outcome(
    stock_status: OrderStockStatus,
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


def make_publication(publication_id: str, variations: list[Variation]) -> Publication:
    return Publication(
        id=publication_id,
        title="[TITLE]",
        status=PublicationStatus.ACTIVE,
        paused_reason=None,
        variations=variations,
    )


def make_variation(variation_id: int | None, sku: str | None) -> Variation:
    return Variation(
        marketplace_variation_id=variation_id,
        sku=sku,
        label=None,
        status=VariationStatus.ACTIVE,
        paused_reason=None,
    )


@pytest.fixture
def stock_port() -> AsyncMock:
    port = AsyncMock(spec=StockPort)
    # The real port's create_products returns None.
    port.create_products.return_value = None
    return port


@pytest.fixture
def warehouse_stock_port() -> AsyncMock:
    return AsyncMock(spec=WarehouseStockPort)


@pytest.fixture
def publications_service() -> AsyncMock:
    return AsyncMock(spec=PublicationsService)


@pytest.fixture
def alerts_service() -> AsyncMock:
    return AsyncMock(spec=AlertsService)


@pytest.fixture
def service(stock_port, warehouse_stock_port, publications_service, alerts_service) -> StockService:
    return StockService(
        stock_port,
        warehouse_stock_port,
        publications_service,
        alerts_service,
        seller_id=SELLER_ID,
        clock=lambda: NOW,
        max_conflict_attempts=MAX_CONFLICT_ATTEMPTS,
    )


# --- load_initial_stock ----------------------------------------------------------------------


async def test_load_initial_stock_when_catalog_sku_is_missing_from_snapshot_returns_it_with_stock_zero(
    service, stock_port, warehouse_stock_port, publications_service
):
    # 1. Arrange
    MISSING_SKU = "ZAP-44"
    ZERO_SKU = "BOT-500"
    warehouse_stock_port.get_snapshot.return_value = StockSnapshot(
        seller_id=SELLER_ID, as_of=COUNTED_AT, quantities={SKU: 5, ZERO_SKU: 0}
    )
    CATALOG = [
        make_publication(
            "MLA1100000001", [make_variation(111001, SKU), make_variation(111002, MISSING_SKU)]
        ),
        make_publication("MLA1100000008", [make_variation(None, None)]),
    ]
    publications_service.fetch_catalog.return_value = CATALOG
    SAVED_CATALOG = [
        make_publication("MLA1100000001", [make_variation(111001, SKU)]),
    ]
    publications_service.save_catalog.return_value = SAVED_CATALOG
    EXPECTED = InitialStockLoad(
        products=[
            make_product(ZERO_SKU, 0),
            make_product(SKU, 5),
            make_product(MISSING_SKU, 0),
        ],
        out_of_stock_skus=[ZERO_SKU, MISSING_SKU],
        publications=SAVED_CATALOG,
    )

    # 2. Act
    result = await service.load_initial_stock()

    # 3. Assert
    assert result == EXPECTED


async def test_load_initial_stock_when_snapshot_is_from_another_seller_raises_invalid_external_response_error(
    service, warehouse_stock_port
):
    # 1. Arrange
    warehouse_stock_port.get_snapshot.return_value = StockSnapshot(
        seller_id=OTHER_SELLER_ID, as_of=COUNTED_AT, quantities={SKU: 5}
    )

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await service.load_initial_stock()


# --- apply_order: paid -----------------------------------------------------------------------


async def test_apply_order_when_paid_with_enough_stock_returns_deducted_with_its_movement(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)])
    stock_port.find_products.return_value = {SKU: make_product(SKU, 5)}
    stock_port.find_movements.return_value = []
    stock_port.record_movements.return_value = [make_product(SKU, 3)]
    alerts_service.resolve_for_order.return_value = None
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED, movements=[make_movement(SKU, MovementKind.SALE, 2)]
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_with_two_lines_of_same_sku_returns_one_movement_with_the_sum(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order(
        [make_line(SKU, 1, item_id="MLA1100000001"), make_line(SKU, 1, item_id="MLA1100000002")]
    )
    stock_port.find_products.return_value = {SKU: make_product(SKU, 5)}
    stock_port.find_movements.return_value = []
    stock_port.record_movements.return_value = [make_product(SKU, 3)]
    alerts_service.resolve_for_order.return_value = None
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED, movements=[make_movement(SKU, MovementKind.SALE, 2)]
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_lines_fit_separately_but_not_summed_returns_insufficient(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order(
        [make_line(SKU, 1, item_id="MLA1100000001"), make_line(SKU, 1, item_id="MLA1100000002")]
    )
    stock_port.find_products.return_value = {SKU: make_product(SKU, 1)}
    stock_port.find_movements.return_value = []
    ALERT = make_alert([StockShortage(sku=SKU, requested=2, available=1)])
    alerts_service.raise_insufficient_stock.return_value = ALERT
    EXPECTED = make_outcome(OrderStockStatus.INSUFFICIENT, alert=ALERT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_and_one_sku_is_short_returns_insufficient_without_movements(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2), make_line(OTHER_SKU, 3, item_id="MLA1100000003")])
    stock_port.find_products.return_value = {
        SKU: make_product(SKU, 5),
        OTHER_SKU: make_product(OTHER_SKU, 2),
    }
    stock_port.find_movements.return_value = []
    ALERT = make_alert([StockShortage(sku=OTHER_SKU, requested=3, available=2)])
    alerts_service.raise_insufficient_stock.return_value = ALERT
    EXPECTED = make_outcome(OrderStockStatus.INSUFFICIENT, alert=ALERT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_with_unknown_sku_returns_insufficient_with_zero_available(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(UNKNOWN_SKU, 1)])
    stock_port.find_products.return_value = {}
    stock_port.find_movements.return_value = []
    ALERT = make_alert([StockShortage(sku=UNKNOWN_SKU, requested=1, available=0)])
    alerts_service.raise_insufficient_stock.return_value = ALERT
    EXPECTED = make_outcome(OrderStockStatus.INSUFFICIENT, alert=ALERT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_and_sku_reaches_zero_returns_it_in_paused_skus(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2), make_line(OTHER_SKU, 1, item_id="MLA1100000003")])
    stock_port.find_products.return_value = {
        SKU: make_product(SKU, 2),
        OTHER_SKU: make_product(OTHER_SKU, 5),
    }
    stock_port.find_movements.return_value = []
    stock_port.record_movements.return_value = [
        make_product(OTHER_SKU, 4),
        make_product(SKU, 0),
    ]
    alerts_service.resolve_for_order.return_value = None
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED,
        movements=[
            make_movement(OTHER_SKU, MovementKind.SALE, 1),
            make_movement(SKU, MovementKind.SALE, 2),
        ],
        paused_skus=[SKU],
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_and_already_deducted_returns_deducted_without_movements(
    service, stock_port
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)])
    stock_port.find_products.return_value = {SKU: make_product(SKU, 3)}
    stock_port.find_movements.return_value = [make_movement(SKU, MovementKind.SALE, 2)]
    EXPECTED = make_outcome(OrderStockStatus.DEDUCTED)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_was_insufficient_and_now_fits_returns_deducted_with_resolved_alert(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)])
    stock_port.find_products.return_value = {SKU: make_product(SKU, 4)}
    stock_port.find_movements.return_value = []
    stock_port.record_movements.return_value = [make_product(SKU, 2)]
    RESOLVED_ALERT = make_alert([StockShortage(sku=SKU, requested=2, available=1)], resolved_at=NOW)
    alerts_service.resolve_for_order.return_value = RESOLVED_ALERT
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED,
        movements=[make_movement(SKU, MovementKind.SALE, 2)],
        alert=RESOLVED_ALERT,
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_with_fulfillment_returns_fulfillment(service):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], logistic_type=LogisticType.FULFILLMENT)
    EXPECTED = make_outcome(OrderStockStatus.FULFILLMENT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_without_skus_returns_untracked(service):
    # 1. Arrange
    ORDER = make_order([make_line(None, 1, item_id="MLA1100000008")])
    EXPECTED = make_outcome(OrderStockStatus.UNTRACKED)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_with_tracked_and_untracked_lines_returns_deducted_only_tracked(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2), make_line(None, 1, item_id="MLA1100000008")])
    stock_port.find_products.return_value = {SKU: make_product(SKU, 5)}
    stock_port.find_movements.return_value = []
    stock_port.record_movements.return_value = [make_product(SKU, 3)]
    alerts_service.resolve_for_order.return_value = None
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED, movements=[make_movement(SKU, MovementKind.SALE, 2)]
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_before_the_warehouse_count_returns_counted_in_snapshot(
    service, stock_port
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], date_closed=PAID_BEFORE_COUNT)
    stock_port.find_products.return_value = {SKU: make_product(SKU, 5)}
    EXPECTED = make_outcome(OrderStockStatus.COUNTED_IN_SNAPSHOT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_at_the_warehouse_count_returns_counted_in_snapshot(
    service, stock_port
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], date_closed=COUNTED_AT)
    stock_port.find_products.return_value = {SKU: make_product(SKU, 5)}
    EXPECTED = make_outcome(OrderStockStatus.COUNTED_IN_SNAPSHOT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_after_the_warehouse_count_with_another_offset_returns_deducted(
    service, stock_port, alerts_service
):
    # 1. Arrange
    # stock.json is counted at 06:00-03:00 and orders come with -04:00. 05:30-04:00 reads as
    # earlier on the clock, but it is 09:30Z, half an hour after the count: it must deduct.
    COUNTED_AT_ARGENTINA = datetime(2026, 10, 20, 6, 0, tzinfo=timezone(timedelta(hours=-3)))
    PAID_AT_MELI_OFFSET = datetime(2026, 10, 20, 5, 30, tzinfo=timezone(timedelta(hours=-4)))
    ORDER = make_order([make_line(SKU, 2)], date_closed=PAID_AT_MELI_OFFSET)
    stock_port.find_products.return_value = {
        SKU: Product(sku=SKU, stock=5, counted_at=COUNTED_AT_ARGENTINA)
    }
    stock_port.find_movements.return_value = []
    stock_port.record_movements.return_value = [
        Product(sku=SKU, stock=3, counted_at=COUNTED_AT_ARGENTINA)
    ]
    alerts_service.resolve_for_order.return_value = None
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED, movements=[make_movement(SKU, MovementKind.SALE, 2)]
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_without_date_closed_returns_deducted(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], date_closed=None)
    stock_port.find_products.return_value = {SKU: make_product(SKU, 5)}
    stock_port.find_movements.return_value = []
    stock_port.record_movements.return_value = [make_product(SKU, 3)]
    alerts_service.resolve_for_order.return_value = None
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED, movements=[make_movement(SKU, MovementKind.SALE, 2)]
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_and_stock_changes_once_returns_deducted_with_fresh_stock(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)])
    stock_port.find_products.side_effect = [
        {SKU: make_product(SKU, 5)},
        {SKU: make_product(SKU, 2)},
    ]
    stock_port.find_movements.return_value = []
    stock_port.record_movements.side_effect = [
        ConflictError("[STOCK_CHANGED]"),
        [make_product(SKU, 0)],
    ]
    alerts_service.resolve_for_order.return_value = None
    EXPECTED = make_outcome(
        OrderStockStatus.DEDUCTED,
        movements=[make_movement(SKU, MovementKind.SALE, 2)],
        paused_skus=[SKU],
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_and_fresh_stock_no_longer_fits_returns_insufficient(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)])
    stock_port.find_products.side_effect = [
        {SKU: make_product(SKU, 5)},
        {SKU: make_product(SKU, 1)},
    ]
    stock_port.find_movements.return_value = []
    stock_port.record_movements.side_effect = ConflictError("[STOCK_CHANGED]")
    ALERT = make_alert([StockShortage(sku=SKU, requested=2, available=1)])
    alerts_service.raise_insufficient_stock.return_value = ALERT
    EXPECTED = make_outcome(OrderStockStatus.INSUFFICIENT, alert=ALERT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_and_a_concurrent_writer_deducted_it_returns_deducted_without_movements(
    service, stock_port
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)])
    stock_port.find_products.side_effect = [
        {SKU: make_product(SKU, 5)},
        {SKU: make_product(SKU, 3)},
    ]
    stock_port.find_movements.side_effect = [[], [make_movement(SKU, MovementKind.SALE, 2)]]
    stock_port.record_movements.side_effect = ConflictError("[ALREADY_RECORDED]")
    EXPECTED = make_outcome(OrderStockStatus.DEDUCTED)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_paid_and_stock_changes_on_every_attempt_raises_conflict_error(
    service, stock_port
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)])
    stock_port.find_products.side_effect = [
        {SKU: make_product(SKU, 5 + attempt)} for attempt in range(MAX_CONFLICT_ATTEMPTS)
    ]
    stock_port.find_movements.return_value = []
    stock_port.record_movements.side_effect = ConflictError("[STOCK_CHANGED]")

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.apply_order(ORDER)


# --- apply_order: cancelled ------------------------------------------------------------------


async def test_apply_order_when_cancelled_with_sales_returns_returned_and_reactivates_skus_back_from_zero(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order(
        [make_line(SKU, 2), make_line(OTHER_SKU, 1, item_id="MLA1100000003")],
        status=OrderStatus.CANCELLED,
    )
    alerts_service.resolve_for_order.return_value = None
    stock_port.find_movements.return_value = [
        make_movement(SKU, MovementKind.SALE, 2),
        make_movement(OTHER_SKU, MovementKind.SALE, 1),
    ]
    stock_port.find_products.return_value = {
        SKU: make_product(SKU, 0),
        OTHER_SKU: make_product(OTHER_SKU, 4),
    }
    stock_port.record_movements.return_value = [
        make_product(OTHER_SKU, 5),
        make_product(SKU, 2),
    ]
    EXPECTED = make_outcome(
        OrderStockStatus.RETURNED,
        movements=[
            make_movement(OTHER_SKU, MovementKind.RETURN, 1),
            make_movement(SKU, MovementKind.RETURN, 2),
        ],
        reactivated_skus=[SKU],
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_cancelled_without_sales_returns_none(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], status=OrderStatus.CANCELLED)
    alerts_service.resolve_for_order.return_value = None
    stock_port.find_movements.return_value = []
    EXPECTED = make_outcome(OrderStockStatus.NONE)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_cancelled_and_already_returned_returns_returned_without_movements(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], status=OrderStatus.CANCELLED)
    alerts_service.resolve_for_order.return_value = None
    stock_port.find_movements.return_value = [
        make_movement(SKU, MovementKind.SALE, 2),
        make_movement(SKU, MovementKind.RETURN, 2),
    ]
    EXPECTED = make_outcome(OrderStockStatus.RETURNED)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_cancelled_with_open_alert_returns_the_resolved_alert(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], status=OrderStatus.CANCELLED)
    RESOLVED_ALERT = make_alert([StockShortage(sku=SKU, requested=2, available=0)], resolved_at=NOW)
    alerts_service.resolve_for_order.return_value = RESOLVED_ALERT
    stock_port.find_movements.return_value = []
    EXPECTED = make_outcome(OrderStockStatus.NONE, alert=RESOLVED_ALERT)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_cancelled_and_stock_changes_once_returns_returned_with_fresh_stock(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], status=OrderStatus.CANCELLED)
    alerts_service.resolve_for_order.return_value = None
    stock_port.find_movements.return_value = [make_movement(SKU, MovementKind.SALE, 2)]
    stock_port.find_products.side_effect = [
        {SKU: make_product(SKU, 1)},
        {SKU: make_product(SKU, 0)},
    ]
    stock_port.record_movements.side_effect = [
        ConflictError("[STOCK_CHANGED]"),
        [make_product(SKU, 2)],
    ]
    EXPECTED = make_outcome(
        OrderStockStatus.RETURNED,
        movements=[make_movement(SKU, MovementKind.RETURN, 2)],
        reactivated_skus=[SKU],
    )

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_cancelled_and_stock_changes_on_every_attempt_raises_conflict_error(
    service, stock_port, alerts_service
):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], status=OrderStatus.CANCELLED)
    alerts_service.resolve_for_order.return_value = None
    stock_port.find_movements.return_value = [make_movement(SKU, MovementKind.SALE, 2)]
    stock_port.find_products.return_value = {SKU: make_product(SKU, 1)}
    stock_port.record_movements.side_effect = ConflictError("[STOCK_CHANGED]")

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.apply_order(ORDER)


# --- apply_order: other statuses -------------------------------------------------------------


async def test_apply_order_when_confirmed_returns_none(service):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], status=OrderStatus.CONFIRMED, date_closed=None)
    EXPECTED = make_outcome(OrderStockStatus.NONE)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


async def test_apply_order_when_pending_cancel_returns_none(service):
    # 1. Arrange
    ORDER = make_order([make_line(SKU, 2)], status=OrderStatus.PENDING_CANCEL)
    EXPECTED = make_outcome(OrderStockStatus.NONE)

    # 2. Act
    result = await service.apply_order(ORDER)

    # 3. Assert
    assert result == EXPECTED


# --- get_sku -------------------------------------------------------------------------------


async def test_get_sku_when_sku_exists_returns_its_stock_and_publications(
    service, stock_port, publications_service
):
    # 1. Arrange
    stock_port.get_product.return_value = make_product(SKU, 5)
    PUBLICATIONS = [
        Publication(
            id="MLA1100000001",
            title="[TITLE]",
            status=PublicationStatus.ACTIVE,
            paused_reason=None,
            variations=[
                make_variation(111001, SKU),
                Variation(
                    marketplace_variation_id=111002,
                    sku="REM-NEG-L",
                    label=None,
                    status=VariationStatus.PAUSED,
                    paused_reason=PauseReason.OUT_OF_STOCK,
                ),
            ],
        )
    ]
    publications_service.list_by_sku.return_value = PUBLICATIONS
    EXPECTED = SkuStock(sku=SKU, stock=5, counted_at=COUNTED_AT, publications=PUBLICATIONS)

    # 2. Act
    result = await service.get_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_get_sku_when_sku_does_not_exist_raises_not_found_error(service, stock_port):
    # 1. Arrange
    stock_port.get_product.side_effect = NotFoundError("[NOT_FOUND]")

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await service.get_sku(UNKNOWN_SKU)


# --- list_stock ----------------------------------------------------------------------------


async def test_list_stock_when_products_have_listings_returns_each_sku_with_its_listings(
    service, stock_port, publications_service
):
    # 1. Arrange
    # OTHER_SKU is sold nowhere: it comes with no listings. The page metadata is kept.
    PAGE_SIZE = 2
    stock_port.list_products.return_value = Page[Product](
        items=[make_product(OTHER_SKU, 0), make_product(SKU, 5)],
        total=7,
        page=2,
        page_size=PAGE_SIZE,
    )
    LISTING = Listing(
        publication_id="MLA1100000001",
        variation_id=111001,
        title="[TITLE]",
        variation_label="[NEGRO / M]",
        status=PublicationStatus.ACTIVE,
    )
    publications_service.find_listings.return_value = {OTHER_SKU: [], SKU: [LISTING]}
    EXPECTED = Page[StockEntry](
        items=[
            StockEntry(sku=OTHER_SKU, stock=0, counted_at=COUNTED_AT, listings=[]),
            StockEntry(sku=SKU, stock=5, counted_at=COUNTED_AT, listings=[LISTING]),
        ],
        total=7,
        page=2,
        page_size=PAGE_SIZE,
    )

    # 2. Act
    result = await service.list_stock(2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_stock_when_there_are_no_products_returns_empty_page(
    service, stock_port, publications_service
):
    # 1. Arrange
    PAGE_SIZE = 2
    stock_port.list_products.return_value = Page[Product](
        items=[], total=0, page=1, page_size=PAGE_SIZE
    )
    publications_service.find_listings.return_value = {}
    EXPECTED = Page[StockEntry](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await service.list_stock(1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED
