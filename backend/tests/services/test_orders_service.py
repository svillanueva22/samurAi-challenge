from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

from src.domain.models.orders import (
    LogisticType,
    Order,
    OrderItem,
    OrderStatus,
    OrderStockStatus,
    SyncResult,
    UpsertResult,
)
from src.domain.models.stock import StockOutcome
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.services.orders_service import OrdersService, required_dispatch_date
from src.services.stock_service import StockService
from src.shared.exceptions import ConflictError, ExternalAPIError, NotFoundError

ORDER_ID = 2000006523481
NOW = datetime(2026, 10, 20, 12, 15, tzinfo=UTC)  # 09:15 in Argentina
EARLIER = datetime(2026, 10, 20, 11, 40, tzinfo=UTC)  # a write made before NOW
DISPATCH_TIMEZONE = ZoneInfo("America/Argentina/Buenos_Aires")
FLEX_CUTOFF = time(14, 0)
MELI_OFFSET = timezone(timedelta(hours=-4))  # the offset the marketplace sends, not Argentina's
DISPATCH_DATE = date(2026, 10, 20)


def make_order(
    *,
    status: OrderStatus = OrderStatus.PAID,
    date_closed: datetime | None = NOW,
    logistic_type: LogisticType | None = LogisticType.SELF_SERVICE,
    dispatch_date: date | None = None,
    dispatched_at: datetime | None = None,
    dispatch_removed_at: datetime | None = None,
) -> Order:
    return Order(
        id=ORDER_ID,
        status=status,
        date_created=NOW,
        date_closed=date_closed,
        last_updated=NOW,
        total_amount=Decimal("37000"),
        currency_id="ARS",
        shipping_id=44001,
        logistic_type=logistic_type,
        items=[
            OrderItem(
                item_id="MLA1100000001",
                variation_id=111001,
                sku="REM-NEG-M",
                title="[REMERA]",
                quantity=2,
                unit_price=Decimal("18500"),
            )
        ],
        required_dispatch_date=dispatch_date,
        dispatched_at=dispatched_at,
        dispatch_removed_at=dispatch_removed_at,
    )


def make_outcome(stock_status: OrderStockStatus) -> StockOutcome:
    return StockOutcome(
        stock_status=stock_status, movements=[], paused_skus=[], reactivated_skus=[], alert=None
    )


@pytest.fixture
def marketplace_orders_port() -> AsyncMock:
    return AsyncMock(spec=MarketplaceOrdersPort)


@pytest.fixture
def orders_port() -> AsyncMock:
    port = AsyncMock(spec=OrdersPort)
    # The real port's write methods return None.
    port.set_sync_effects.return_value = None
    port.mark_dispatched.return_value = None
    port.remove_from_dispatch.return_value = None
    return port


@pytest.fixture
def stock_service() -> AsyncMock:
    return AsyncMock(spec=StockService)


@pytest.fixture
def service(marketplace_orders_port, orders_port, stock_service) -> OrdersService:
    return OrdersService(
        marketplace_orders_port,
        orders_port,
        stock_service,
        dispatch_timezone=DISPATCH_TIMEZONE,
        flex_cutoff=FLEX_CUTOFF,
        clock=lambda: NOW,
    )


# --- sync_order ------------------------------------------------------------------------------


async def test_sync_order_when_order_is_new_paid_and_deducted_returns_created_with_dispatch_date(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    # Order 489: 13:05-04:00 is 14:05 in Argentina, after the cutoff. Read as -04:00 it would
    # be the same day.
    DATE_CLOSED = datetime(2026, 10, 20, 13, 5, tzinfo=MELI_OFFSET)
    marketplace_orders_port.get_order.return_value = make_order(date_closed=DATE_CLOSED)
    orders_port.upsert.return_value = UpsertResult.CREATED
    stock_service.apply_order.return_value = make_outcome(OrderStockStatus.DEDUCTED)
    EXPECTED = SyncResult(
        upsert=UpsertResult.CREATED,
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 21),
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_paid_order_is_untracked_returns_dispatch_date(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.CREATED
    stock_service.apply_order.return_value = make_outcome(OrderStockStatus.UNTRACKED)
    EXPECTED = SyncResult(
        upsert=UpsertResult.CREATED,
        stock_status=OrderStockStatus.UNTRACKED,
        required_dispatch_date=DISPATCH_DATE,
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_paid_order_is_counted_in_snapshot_returns_dispatch_date(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.CREATED
    stock_service.apply_order.return_value = make_outcome(OrderStockStatus.COUNTED_IN_SNAPSHOT)
    EXPECTED = SyncResult(
        upsert=UpsertResult.CREATED,
        stock_status=OrderStockStatus.COUNTED_IN_SNAPSHOT,
        required_dispatch_date=DISPATCH_DATE,
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_paid_order_has_insufficient_stock_returns_no_dispatch_date(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.CREATED
    stock_service.apply_order.return_value = make_outcome(OrderStockStatus.INSUFFICIENT)
    EXPECTED = SyncResult(
        upsert=UpsertResult.CREATED,
        stock_status=OrderStockStatus.INSUFFICIENT,
        required_dispatch_date=None,
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_order_is_cancelled_returns_no_dispatch_date(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order(status=OrderStatus.CANCELLED)
    orders_port.upsert.return_value = UpsertResult.UPDATED
    stock_service.apply_order.return_value = make_outcome(OrderStockStatus.RETURNED)
    EXPECTED = SyncResult(
        upsert=UpsertResult.UPDATED,
        stock_status=OrderStockStatus.RETURNED,
        required_dispatch_date=None,
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_paid_order_is_fulfillment_returns_no_dispatch_date(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order(
        logistic_type=LogisticType.FULFILLMENT
    )
    orders_port.upsert.return_value = UpsertResult.CREATED
    stock_service.apply_order.return_value = make_outcome(OrderStockStatus.FULFILLMENT)
    EXPECTED = SyncResult(
        upsert=UpsertResult.CREATED,
        stock_status=OrderStockStatus.FULFILLMENT,
        required_dispatch_date=None,
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_paid_order_has_no_date_closed_returns_no_dispatch_date(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order(date_closed=None)
    orders_port.upsert.return_value = UpsertResult.CREATED
    stock_service.apply_order.return_value = make_outcome(OrderStockStatus.DEDUCTED)
    EXPECTED = SyncResult(
        upsert=UpsertResult.CREATED,
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=None,
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_stored_version_is_newer_returns_skipped_without_stock_status_or_dispatch_date(
    service, marketplace_orders_port, orders_port
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.SKIPPED
    EXPECTED = SyncResult(
        upsert=UpsertResult.SKIPPED, stock_status=None, required_dispatch_date=None
    )

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_order_does_not_exist_raises_not_found_error(
    service, marketplace_orders_port
):
    # 1. Arrange
    marketplace_orders_port.get_order.side_effect = NotFoundError("[NOT_FOUND]")

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await service.sync_order(ORDER_ID)


async def test_sync_order_when_marketplace_is_unavailable_raises_external_api_error(
    service, marketplace_orders_port
):
    # 1. Arrange
    marketplace_orders_port.get_order.side_effect = ExternalAPIError("[TIMEOUT]")

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await service.sync_order(ORDER_ID)


async def test_sync_order_when_stock_changes_on_every_attempt_raises_conflict_error(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.UPDATED
    stock_service.apply_order.side_effect = ConflictError("[STOCK_CHANGED]")

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.sync_order(ORDER_ID)


# --- mark_dispatched -------------------------------------------------------------------------


async def test_mark_dispatched_when_order_is_in_queue_returns_order_dispatched_now(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.return_value = make_order(dispatch_date=DISPATCH_DATE)
    EXPECTED = make_order(dispatch_date=DISPATCH_DATE, dispatched_at=NOW)

    # 2. Act
    result = await service.mark_dispatched(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_mark_dispatched_when_order_is_already_dispatched_returns_it_unchanged(
    service, orders_port
):
    # 1. Arrange
    DISPATCHED = make_order(dispatch_date=DISPATCH_DATE, dispatched_at=EARLIER)
    orders_port.get_order.return_value = DISPATCHED

    # 2. Act
    result = await service.mark_dispatched(ORDER_ID)

    # 3. Assert
    assert result == DISPATCHED


async def test_mark_dispatched_when_order_was_removed_from_queue_raises_conflict_error(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.return_value = make_order(
        dispatch_date=DISPATCH_DATE, dispatch_removed_at=EARLIER
    )

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.mark_dispatched(ORDER_ID)


async def test_mark_dispatched_when_order_is_cancelled_raises_conflict_error(service, orders_port):
    # 1. Arrange
    orders_port.get_order.return_value = make_order(
        status=OrderStatus.CANCELLED, dispatch_date=DISPATCH_DATE
    )

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.mark_dispatched(ORDER_ID)


async def test_mark_dispatched_when_order_never_entered_queue_raises_not_found_error(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.return_value = make_order(dispatch_date=None)

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await service.mark_dispatched(ORDER_ID)


async def test_mark_dispatched_when_order_does_not_exist_raises_not_found_error(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.side_effect = NotFoundError("[NOT_FOUND]")

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await service.mark_dispatched(ORDER_ID)


async def test_mark_dispatched_when_order_is_dispatched_concurrently_returns_dispatched_order(
    service, orders_port
):
    # 1. Arrange
    DISPATCHED = make_order(dispatch_date=DISPATCH_DATE, dispatched_at=EARLIER)
    orders_port.get_order.side_effect = [make_order(dispatch_date=DISPATCH_DATE), DISPATCHED]
    orders_port.mark_dispatched.side_effect = ConflictError("[LEFT_QUEUE]")

    # 2. Act
    result = await service.mark_dispatched(ORDER_ID)

    # 3. Assert
    assert result == DISPATCHED


async def test_mark_dispatched_when_write_conflicts_twice_raises_conflict_error(
    service, orders_port
):
    # 1. Arrange
    IN_QUEUE = make_order(dispatch_date=DISPATCH_DATE)
    orders_port.get_order.side_effect = [IN_QUEUE, IN_QUEUE]
    orders_port.mark_dispatched.side_effect = [
        ConflictError("[LEFT_QUEUE]"),
        ConflictError("[LEFT_QUEUE]"),
    ]

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.mark_dispatched(ORDER_ID)


# --- remove_from_dispatch --------------------------------------------------------------------


async def test_remove_from_dispatch_when_order_is_in_queue_returns_order_removed_now(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.return_value = make_order(dispatch_date=DISPATCH_DATE)
    EXPECTED = make_order(dispatch_date=DISPATCH_DATE, dispatch_removed_at=NOW)

    # 2. Act
    result = await service.remove_from_dispatch(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_remove_from_dispatch_when_order_was_already_removed_returns_it_unchanged(
    service, orders_port
):
    # 1. Arrange
    REMOVED = make_order(dispatch_date=DISPATCH_DATE, dispatch_removed_at=EARLIER)
    orders_port.get_order.return_value = REMOVED

    # 2. Act
    result = await service.remove_from_dispatch(ORDER_ID)

    # 3. Assert
    assert result == REMOVED


async def test_remove_from_dispatch_when_order_is_cancelled_returns_it_unchanged(
    service, orders_port
):
    # 1. Arrange
    CANCELLED = make_order(status=OrderStatus.CANCELLED, dispatch_date=DISPATCH_DATE)
    orders_port.get_order.return_value = CANCELLED

    # 2. Act
    result = await service.remove_from_dispatch(ORDER_ID)

    # 3. Assert
    assert result == CANCELLED


async def test_remove_from_dispatch_when_order_is_dispatched_raises_conflict_error(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.return_value = make_order(
        dispatch_date=DISPATCH_DATE, dispatched_at=EARLIER
    )

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.remove_from_dispatch(ORDER_ID)


async def test_remove_from_dispatch_when_order_never_entered_queue_raises_not_found_error(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.return_value = make_order(dispatch_date=None)

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await service.remove_from_dispatch(ORDER_ID)


async def test_remove_from_dispatch_when_order_does_not_exist_raises_not_found_error(
    service, orders_port
):
    # 1. Arrange
    orders_port.get_order.side_effect = NotFoundError("[NOT_FOUND]")

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await service.remove_from_dispatch(ORDER_ID)


async def test_remove_from_dispatch_when_order_is_cancelled_concurrently_returns_cancelled_order(
    service, orders_port
):
    # 1. Arrange
    CANCELLED = make_order(status=OrderStatus.CANCELLED, dispatch_date=DISPATCH_DATE)
    orders_port.get_order.side_effect = [make_order(dispatch_date=DISPATCH_DATE), CANCELLED]
    orders_port.remove_from_dispatch.side_effect = ConflictError("[LEFT_QUEUE]")

    # 2. Act
    result = await service.remove_from_dispatch(ORDER_ID)

    # 3. Assert
    assert result == CANCELLED


# --- required_dispatch_date ------------------------------------------------------------------


def test_required_dispatch_date_when_self_service_before_cutoff_returns_same_day():
    # 1. Arrange
    DATE_CLOSED = datetime(2026, 10, 20, 13, 59, 59, tzinfo=DISPATCH_TIMEZONE)
    EXPECTED = date(2026, 10, 20)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.SELF_SERVICE, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result == EXPECTED


def test_required_dispatch_date_when_self_service_at_cutoff_returns_next_day():
    # 1. Arrange
    DATE_CLOSED = datetime(2026, 10, 20, 14, 0, 0, tzinfo=DISPATCH_TIMEZONE)
    EXPECTED = date(2026, 10, 21)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.SELF_SERVICE, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result == EXPECTED


def test_required_dispatch_date_when_self_service_is_after_cutoff_in_argentina_returns_next_day():
    # 1. Arrange
    # Order 489: 13:05-04:00 is 14:05 in Argentina.
    DATE_CLOSED = datetime(2026, 10, 20, 13, 5, tzinfo=MELI_OFFSET)
    EXPECTED = date(2026, 10, 21)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.SELF_SERVICE, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result == EXPECTED


def test_required_dispatch_date_when_self_service_is_before_cutoff_in_argentina_returns_same_day():
    # 1. Arrange
    # Order 488: 12:50-04:00 is 16:50Z, which is 13:50 in Argentina.
    DATE_CLOSED = datetime(2026, 10, 20, 12, 50, tzinfo=MELI_OFFSET)
    EXPECTED = date(2026, 10, 20)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.SELF_SERVICE, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result == EXPECTED


def test_required_dispatch_date_when_cross_docking_returns_next_day():
    # 1. Arrange
    DATE_CLOSED = datetime(2026, 10, 20, 9, 0, tzinfo=DISPATCH_TIMEZONE)
    EXPECTED = date(2026, 10, 21)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.CROSS_DOCKING, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result == EXPECTED


def test_required_dispatch_date_when_drop_off_returns_next_day():
    # 1. Arrange
    DATE_CLOSED = datetime(2026, 10, 20, 9, 0, tzinfo=DISPATCH_TIMEZONE)
    EXPECTED = date(2026, 10, 21)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.DROP_OFF, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result == EXPECTED


def test_required_dispatch_date_when_cross_docking_closed_after_midnight_in_argentina_returns_day_after_local_date():
    # 1. Arrange
    # 23:30-04:00 on the 19th is 00:30 in Argentina on the 20th.
    DATE_CLOSED = datetime(2026, 10, 19, 23, 30, tzinfo=MELI_OFFSET)
    EXPECTED = date(2026, 10, 21)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.CROSS_DOCKING, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result == EXPECTED


def test_required_dispatch_date_when_fulfillment_returns_none():
    # 1. Arrange
    DATE_CLOSED = datetime(2026, 10, 20, 9, 0, tzinfo=DISPATCH_TIMEZONE)

    # 2. Act
    result = required_dispatch_date(
        LogisticType.FULFILLMENT, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
    )

    # 3. Assert
    assert result is None


def test_required_dispatch_date_when_logistic_type_is_none_returns_none():
    # 1. Arrange
    DATE_CLOSED = datetime(2026, 10, 20, 9, 0, tzinfo=DISPATCH_TIMEZONE)

    # 2. Act
    result = required_dispatch_date(None, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF)

    # 3. Assert
    assert result is None


def test_required_dispatch_date_when_date_closed_is_naive_raises_value_error():
    # 1. Arrange
    DATE_CLOSED = datetime(2026, 10, 20, 9, 0)

    # 2. Act / 3. Assert
    with pytest.raises(ValueError, match="zona horaria"):
        required_dispatch_date(
            LogisticType.SELF_SERVICE, DATE_CLOSED, DISPATCH_TIMEZONE, FLEX_CUTOFF
        )
