from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from src.adapters.sqlite.orders_adapter import SqliteOrdersAdapter
from src.domain.models.orders import (
    LogisticType,
    Order,
    OrderFilters,
    OrderItem,
    OrderStatus,
    OrderStockStatus,
    UpsertResult,
)
from src.shared.exceptions import ConflictError, NotFoundError
from src.shared.pagination import Page
from tests.adapters.sqlite.conftest import count_rows_where

ORDERS_TABLE = "orders"
ORDER_ITEMS_TABLE = "order_items"
PAGE_SIZE = 2


def _utc(hour: int, minute: int) -> datetime:
    return datetime(2026, 10, 20, hour, minute, tzinfo=UTC)


def _order(
    id: int,
    status: OrderStatus,
    created: datetime,
    closed: datetime | None,
    updated: datetime,
    total: str,
    shipping_id: int | None,
    logistic_type: LogisticType | None,
    items: list[OrderItem],
    stock_status: OrderStockStatus = OrderStockStatus.NONE,
    required_dispatch_date: date | None = None,
    dispatched_at: datetime | None = None,
    dispatch_removed_at: datetime | None = None,
) -> Order:
    return Order(
        id=id,
        status=status,
        date_created=created,
        date_closed=closed,
        last_updated=updated,
        total_amount=Decimal(total),
        currency_id="ARS",
        shipping_id=shipping_id,
        logistic_type=logistic_type,
        items=items,
        stock_status=stock_status,
        required_dispatch_date=required_dispatch_date,
        dispatched_at=dispatched_at,
        dispatch_removed_at=dispatch_removed_at,
    )


def _item(
    item_id: str, variation_id: int | None, sku: str | None, title: str, quantity: int, price: str
) -> OrderItem:
    return OrderItem(
        item_id=item_id,
        variation_id=variation_id,
        sku=sku,
        title=title,
        quantity=quantity,
        unit_price=Decimal(price),
    )


# Mirror of initial-test-data.sql.
DATASET = {
    101: _order(
        101,
        OrderStatus.PAID,
        _utc(10, 0),
        _utc(10, 5),
        _utc(10, 5),
        "37000",
        5001,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 2, "18500")],
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 22),
    ),
    102: _order(
        102,
        OrderStatus.PAID,
        _utc(11, 0),
        _utc(11, 2),
        _utc(11, 2),
        "40400",
        5002,
        LogisticType.CROSS_DOCKING,
        [
            _item("MLA1100000002", None, "REM-NEG-M", "[REMERA_ENVIO_GRATIS]", 1, "21900"),
            _item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 1, "18500"),
        ],
        stock_status=OrderStockStatus.INSUFFICIENT,
    ),
    103: _order(
        103,
        OrderStatus.CANCELLED,
        _utc(12, 0),
        _utc(12, 1),
        _utc(12, 40),
        "19600",
        5003,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 2, "9800")],
        stock_status=OrderStockStatus.RETURNED,
        required_dispatch_date=date(2026, 10, 19),
    ),
    104: _order(
        104,
        OrderStatus.PAID,
        _utc(13, 0),
        _utc(13, 1),
        _utc(13, 1),
        "3000",
        5004,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000008", None, None, "[LLAVERO]", 2, "1500")],
        stock_status=OrderStockStatus.UNTRACKED,
        required_dispatch_date=date(2026, 10, 22),
    ),
    105: _order(
        105,
        OrderStatus.CONFIRMED,
        _utc(14, 0),
        None,
        _utc(14, 0),
        "29400",
        5005,
        LogisticType.DROP_OFF,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 3, "9800")],
    ),
    106: _order(
        106,
        OrderStatus.PAID,
        _utc(15, 0),
        _utc(15, 1),
        _utc(15, 1),
        "129800",
        5006,
        LogisticType.FULFILLMENT,
        [_item("MLA1100000005", 555001, "ZAP-42", "[ZAPATILLA]", 2, "64900")],
        stock_status=OrderStockStatus.FULFILLMENT,
    ),
    107: _order(
        107,
        OrderStatus.PAID,
        _utc(16, 0),
        _utc(16, 1),
        _utc(16, 1),
        "18500.50",
        5007,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000001", 111002, "REM-NEG-L", "[REMERA]", 1, "18500.50")],
    ),
    108: _order(
        108,
        OrderStatus.PAID,
        _utc(17, 0),
        _utc(17, 1),
        _utc(17, 1),
        "9800",
        None,
        None,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
    ),
    109: _order(
        109,
        OrderStatus.PAID,
        _utc(18, 0),
        _utc(21, 30),
        _utc(21, 30),
        "9800",
        5009,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 21),
    ),
    110: _order(
        110,
        OrderStatus.PAID,
        _utc(19, 0),
        _utc(20, 1),
        _utc(20, 1),
        "9800",
        5010,
        LogisticType.CROSS_DOCKING,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 21),
    ),
    111: _order(
        111,
        OrderStatus.PAID,
        _utc(20, 0),
        _utc(20, 1),
        _utc(20, 1),
        "9800",
        5011,
        LogisticType.DROP_OFF,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 21),
    ),
    112: _order(
        112,
        OrderStatus.PAID,
        _utc(21, 0),
        _utc(21, 1),
        _utc(21, 1),
        "9800",
        5012,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 19),
        dispatched_at=datetime(2026, 10, 21, 9, 0, tzinfo=UTC),
    ),
    113: _order(
        113,
        OrderStatus.PAID,
        _utc(22, 0),
        _utc(22, 1),
        _utc(22, 1),
        "9800",
        5013,
        LogisticType.CROSS_DOCKING,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 19),
        dispatch_removed_at=datetime(2026, 10, 21, 9, 30, tzinfo=UTC),
    ),
}


def _page(ids: list[int], total: int, page: int) -> Page[Order]:
    return Page[Order](
        items=[DATASET[id] for id in ids], total=total, page=page, page_size=PAGE_SIZE
    )


@pytest.fixture
def adapter(connection) -> SqliteOrdersAdapter:
    return SqliteOrdersAdapter(connection)


# --- upsert ---------------------------------------------------------------


async def test_upsert_when_order_is_new_returns_created(adapter, db):
    # 1. Arrange
    NEW_ORDER_ID = 999
    ORDER = _order(
        NEW_ORDER_ID,
        OrderStatus.PAID,
        _utc(18, 0),
        _utc(18, 5),
        _utc(18, 5),
        "40400.25",
        5999,
        LogisticType.DROP_OFF,
        [
            _item("MLA1100000002", None, "REM-NEG-M", "[REMERA_ENVIO_GRATIS]", 1, "21900.25"),
            _item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 1, "18500"),
        ],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.CREATED
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND status = ? AND date_created = ? AND date_closed = ? AND last_updated = ?"
            " AND total_amount = ? AND currency_id = ? AND shipping_id = ? AND logistic_type = ?"
            " AND stock_status = ?",
            (
                NEW_ORDER_ID,
                "paid",
                "2026-10-20T18:00:00.000000Z",
                "2026-10-20T18:05:00.000000Z",
                "2026-10-20T18:05:00.000000Z",
                "40400.25",
                "ARS",
                5999,
                "drop_off",
                "none",
            ),
        )
        == 1
    )
    assert count_rows_where(db, ORDER_ITEMS_TABLE, "order_id = ?", (NEW_ORDER_ID,)) == 2
    assert (
        count_rows_where(
            db,
            ORDER_ITEMS_TABLE,
            "order_id = ? AND position = 0 AND item_id = ? AND variation_id IS NULL AND sku = ?"
            " AND title = ? AND quantity = 1 AND unit_price = ?",
            (NEW_ORDER_ID, "MLA1100000002", "REM-NEG-M", "[REMERA_ENVIO_GRATIS]", "21900.25"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            ORDER_ITEMS_TABLE,
            "order_id = ? AND position = 1 AND item_id = ? AND variation_id = ? AND sku = ?"
            " AND title = ? AND quantity = 1 AND unit_price = ?",
            (NEW_ORDER_ID, "MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", "18500"),
        )
        == 1
    )


async def test_upsert_when_last_updated_is_newer_returns_updated(adapter, db):
    # 1. Arrange
    CONFIRMED_ORDER_ID = 105
    ORDER = _order(
        CONFIRMED_ORDER_ID,
        OrderStatus.PAID,
        _utc(14, 0),
        _utc(14, 30),
        _utc(14, 30),
        "9800",
        5005,
        LogisticType.DROP_OFF,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.UPDATED
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND status = ? AND date_created = ? AND date_closed = ? AND last_updated = ?"
            " AND total_amount = ? AND currency_id = ? AND shipping_id = ? AND logistic_type = ?"
            " AND stock_status = ?",
            (
                CONFIRMED_ORDER_ID,
                "paid",
                "2026-10-20T14:00:00.000000Z",
                "2026-10-20T14:30:00.000000Z",
                "2026-10-20T14:30:00.000000Z",
                "9800",
                "ARS",
                5005,
                "drop_off",
                "none",
            ),
        )
        == 1
    )
    # Items are replaced: the old one (quantity 3) is gone and only the new one remains.
    assert count_rows_where(db, ORDER_ITEMS_TABLE, "order_id = ?", (CONFIRMED_ORDER_ID,)) == 1
    assert (
        count_rows_where(
            db,
            ORDER_ITEMS_TABLE,
            "order_id = ? AND position = 0 AND item_id = ? AND variation_id IS NULL AND sku = ?"
            " AND title = ? AND quantity = 1 AND unit_price = ?",
            (CONFIRMED_ORDER_ID, "MLA1100000004", "GOR-001", "[GORRA]", "9800"),
        )
        == 1
    )


async def test_upsert_when_order_has_stock_status_returns_updated_and_keeps_it(adapter, db):
    # 1. Arrange
    DEDUCTED_ORDER_ID = 101
    ORDER = _order(
        DEDUCTED_ORDER_ID,
        OrderStatus.PAID,
        _utc(10, 0),
        _utc(10, 5),
        _utc(10, 45),
        "37000",
        5001,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 2, "18500")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.UPDATED
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND last_updated = ? AND stock_status = ?",
            (DEDUCTED_ORDER_ID, "2026-10-20T10:45:00.000000Z", "deducted"),
        )
        == 1
    )


async def test_upsert_when_last_updated_is_older_returns_skipped(adapter, db):
    # 1. Arrange
    CANCELLED_ORDER_ID = 103
    # The paid version (12:10) arrives after the cancelled one (12:40) was stored.
    ORDER = _order(
        CANCELLED_ORDER_ID,
        OrderStatus.PAID,
        _utc(12, 0),
        _utc(12, 1),
        _utc(12, 10),
        "19600",
        5003,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 5, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.SKIPPED
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND status = ? AND last_updated = ?",
            (CANCELLED_ORDER_ID, "cancelled", "2026-10-20T12:40:00.000000Z"),
        )
        == 1
    )
    assert count_rows_where(db, ORDER_ITEMS_TABLE, "order_id = ?", (CANCELLED_ORDER_ID,)) == 1
    assert (
        count_rows_where(
            db, ORDER_ITEMS_TABLE, "order_id = ? AND quantity = 2", (CANCELLED_ORDER_ID,)
        )
        == 1
    )


async def test_upsert_when_last_updated_is_equal_returns_skipped(adapter, db):
    # 1. Arrange
    CANCELLED_ORDER_ID = 103
    ORDER = _order(
        CANCELLED_ORDER_ID,
        OrderStatus.PAID,
        _utc(12, 0),
        _utc(12, 1),
        _utc(12, 40),
        "19600",
        5003,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 5, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.SKIPPED
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND status = ? AND last_updated = ?",
            (CANCELLED_ORDER_ID, "cancelled", "2026-10-20T12:40:00.000000Z"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db, ORDER_ITEMS_TABLE, "order_id = ? AND quantity = 2", (CANCELLED_ORDER_ID,)
        )
        == 1
    )


async def test_upsert_when_order_was_dispatched_returns_updated_and_keeps_dispatch_fields(
    adapter, db
):
    # 1. Arrange
    DISPATCHED_ORDER_ID = 112
    ORDER = _order(
        DISPATCHED_ORDER_ID,
        OrderStatus.PAID,
        _utc(21, 0),
        _utc(21, 1),
        _utc(21, 45),
        "9800",
        5012,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.UPDATED
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND last_updated = ? AND required_dispatch_date = ? AND dispatched_at = ?"
            " AND dispatch_removed_at IS NULL",
            (
                DISPATCHED_ORDER_ID,
                "2026-10-20T21:45:00.000000Z",
                "2026-10-19",
                "2026-10-21T09:00:00.000000Z",
            ),
        )
        == 1
    )


async def test_upsert_when_order_was_removed_from_dispatch_returns_updated_and_keeps_dispatch_fields(
    adapter, db
):
    # 1. Arrange
    REMOVED_ORDER_ID = 113
    ORDER = _order(
        REMOVED_ORDER_ID,
        OrderStatus.PAID,
        _utc(22, 0),
        _utc(22, 1),
        _utc(22, 45),
        "9800",
        5013,
        LogisticType.CROSS_DOCKING,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.UPDATED
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND last_updated = ? AND required_dispatch_date = ? AND dispatched_at IS NULL"
            " AND dispatch_removed_at = ?",
            (
                REMOVED_ORDER_ID,
                "2026-10-20T22:45:00.000000Z",
                "2026-10-19",
                "2026-10-21T09:30:00.000000Z",
            ),
        )
        == 1
    )


# --- list_orders: the 8 pagination scenarios --------------------------------


async def test_list_orders_when_there_are_no_orders_returns_empty_page(empty_connection):
    # 1. Arrange
    adapter = SqliteOrdersAdapter(empty_connection)
    FILTERS = OrderFilters()
    EXPECTED = Page[Order](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_first_page_without_filters_returns_newest_orders(adapter):
    # 1. Arrange
    FILTERS = OrderFilters()
    EXPECTED = _page([113, 112], total=13, page=1)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_second_page_without_filters_returns_next_orders(adapter):
    # 1. Arrange
    FILTERS = OrderFilters()
    EXPECTED = _page([111, 110], total=13, page=2)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_page_is_out_of_range_without_filters_returns_last_page(adapter):
    # 1. Arrange
    FILTERS = OrderFilters()
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page([101], total=13, page=7)

    # 2. Act
    result = await adapter.list_orders(FILTERS, OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_filter_matches_nothing_returns_empty_page(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PENDING_CANCEL)
    EXPECTED = Page[Order](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_first_page_filtered_by_status_returns_matching_orders(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PAID)
    EXPECTED = _page([113, 112], total=11, page=1)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_second_page_filtered_by_status_returns_next_matching_orders(
    adapter,
):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PAID)
    EXPECTED = _page([111, 110], total=11, page=2)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_page_is_out_of_range_filtered_by_status_returns_last_page(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PAID)
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page([101], total=11, page=6)

    # 2. Act
    result = await adapter.list_orders(FILTERS, OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


# --- list_orders: other filters -----------------------------------------------


async def test_list_orders_when_filtered_by_logistic_type_returns_matching_orders(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(logistic_type=LogisticType.SELF_SERVICE)
    EXPECTED = _page([112, 109], total=6, page=1)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_filtered_by_status_and_logistic_type_returns_orders_matching_both(
    adapter,
):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PAID, logistic_type=LogisticType.SELF_SERVICE)
    EXPECTED = _page([107, 104], total=5, page=2)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


# --- get_order -------------------------------------------------------------


async def test_get_order_when_order_exists_returns_it_with_items_and_dispatch_fields(adapter):
    # 1. Arrange
    DISPATCHED_ORDER_ID = 112
    EXPECTED = DATASET[DISPATCHED_ORDER_ID]

    # 2. Act
    result = await adapter.get_order(DISPATCHED_ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_order_when_order_has_several_items_returns_them_in_position_order(adapter):
    # 1. Arrange
    TWO_ITEMS_ORDER_ID = 102
    EXPECTED = DATASET[TWO_ITEMS_ORDER_ID]

    # 2. Act
    result = await adapter.get_order(TWO_ITEMS_ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_order_when_order_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    MISSING_ORDER_ID = 999999

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.get_order(MISSING_ORDER_ID)


# --- set_sync_effects --------------------------------------------------------


async def test_set_sync_effects_when_order_has_no_date_writes_stock_status_and_date(adapter, db):
    # 1. Arrange
    INSUFFICIENT_ORDER_ID = 102
    STOCK_STATUS = OrderStockStatus.DEDUCTED
    REQUIRED_DISPATCH_DATE = date(2026, 10, 21)

    # 2. Act
    await adapter.set_sync_effects(INSUFFICIENT_ORDER_ID, STOCK_STATUS, REQUIRED_DISPATCH_DATE)

    # 3. Assert
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND stock_status = ? AND required_dispatch_date = ?",
            (INSUFFICIENT_ORDER_ID, "deducted", "2026-10-21"),
        )
        == 1
    )
    # The other orders keep their stock_status: 101, 109, 110, 111, 112 and 113 were already deducted.
    assert count_rows_where(db, ORDERS_TABLE, "stock_status = ?", ("deducted",)) == 7


async def test_set_sync_effects_when_order_has_no_date_and_none_is_given_keeps_it_null(adapter, db):
    # 1. Arrange
    INSUFFICIENT_ORDER_ID = 102
    STOCK_STATUS = OrderStockStatus.INSUFFICIENT
    NO_DATE = None

    # 2. Act
    await adapter.set_sync_effects(INSUFFICIENT_ORDER_ID, STOCK_STATUS, NO_DATE)

    # 3. Assert
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND stock_status = ? AND required_dispatch_date IS NULL",
            (INSUFFICIENT_ORDER_ID, "insufficient"),
        )
        == 1
    )


async def test_set_sync_effects_when_order_already_has_a_date_writes_stock_status_and_keeps_the_date(
    adapter, db
):
    # 1. Arrange
    QUEUED_ORDER_ID = 101
    STOCK_STATUS = OrderStockStatus.RETURNED
    NEW_DATE = date(2026, 11, 30)

    # 2. Act
    await adapter.set_sync_effects(QUEUED_ORDER_ID, STOCK_STATUS, NEW_DATE)

    # 3. Assert
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND stock_status = ? AND required_dispatch_date = ?",
            (QUEUED_ORDER_ID, "returned", "2026-10-22"),
        )
        == 1
    )


async def test_set_sync_effects_when_order_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    MISSING_ORDER_ID = 999999
    STOCK_STATUS = OrderStockStatus.DEDUCTED
    REQUIRED_DISPATCH_DATE = date(2026, 10, 21)

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.set_sync_effects(MISSING_ORDER_ID, STOCK_STATUS, REQUIRED_DISPATCH_DATE)


# --- next_dispatch ---------------------------------------------------------------


async def test_next_dispatch_when_queue_has_orders_returns_first_by_date_then_closed_then_id(
    adapter,
):
    # 1. Arrange
    # 110 shares the earliest date with 109 and 111. 109 has a lower id but was paid later;
    # 111 was paid at the same time but has a higher id. 101 and 104 were paid before 110 but
    # have a later date. 112, 113 and 103 (date 2026-10-19) would come first if the queue
    # condition let them in.
    EXPECTED = DATASET[110]

    # 2. Act
    result = await adapter.next_dispatch()

    # 3. Assert
    assert result == EXPECTED


async def test_next_dispatch_when_queue_is_empty_returns_none(empty_connection):
    # 1. Arrange
    adapter = SqliteOrdersAdapter(empty_connection)

    # 2. Act
    result = await adapter.next_dispatch()

    # 3. Assert
    assert result is None


# --- list_dispatch_queue ---------------------------------------------------------
# The queue has no filters: the four unfiltered pagination scenarios apply.
# Queue order (see initial-test-data.sql): 110, 111, 109, 101, 104.

QUEUE_TOTAL = 5


async def test_list_dispatch_queue_when_queue_is_empty_returns_empty_page(empty_connection):
    # 1. Arrange
    adapter = SqliteOrdersAdapter(empty_connection)
    EXPECTED = Page[Order](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_dispatch_queue(1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_dispatch_queue_when_first_page_returns_first_by_date_then_closed_then_id(
    adapter,
):
    # 1. Arrange
    # Same tie-breaks as next_dispatch; 112, 113 and 103 have an earlier date but are not in
    # the queue.
    EXPECTED = _page([110, 111], total=QUEUE_TOTAL, page=1)

    # 2. Act
    result = await adapter.list_dispatch_queue(1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_dispatch_queue_when_second_page_returns_next_orders(adapter):
    # 1. Arrange
    EXPECTED = _page([109, 101], total=QUEUE_TOTAL, page=2)

    # 2. Act
    result = await adapter.list_dispatch_queue(2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_dispatch_queue_when_last_page_returns_remaining_orders(adapter):
    # 1. Arrange
    EXPECTED = _page([104], total=QUEUE_TOTAL, page=3)

    # 2. Act
    result = await adapter.list_dispatch_queue(3, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_dispatch_queue_when_page_is_out_of_range_returns_last_page(adapter):
    # 1. Arrange
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page([104], total=QUEUE_TOTAL, page=3)

    # 2. Act
    result = await adapter.list_dispatch_queue(OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


# --- find_orders -----------------------------------------------------------------


async def test_find_orders_when_orders_exist_returns_them_with_items_by_id(adapter):
    # 1. Arrange
    ORDER_IDS = [102, 106]
    EXPECTED = {102: DATASET[102], 106: DATASET[106]}

    # 2. Act
    result = await adapter.find_orders(ORDER_IDS)

    # 3. Assert
    assert result == EXPECTED


async def test_find_orders_when_an_order_does_not_exist_leaves_it_out(adapter):
    # 1. Arrange
    MISSING_ORDER_ID = 999
    ORDER_IDS = [101, MISSING_ORDER_ID]
    EXPECTED = {101: DATASET[101]}

    # 2. Act
    result = await adapter.find_orders(ORDER_IDS)

    # 3. Assert
    assert result == EXPECTED


async def test_find_orders_when_no_ids_are_given_returns_empty_dict(adapter):
    # 1. Arrange
    ORDER_IDS: list[int] = []

    # 2. Act
    result = await adapter.find_orders(ORDER_IDS)

    # 3. Assert
    assert result == {}


# --- mark_dispatched / remove_from_dispatch -------------------------------------------


NOW = datetime(2026, 10, 22, 12, 30, 15, tzinfo=UTC)
NOW_DB = "2026-10-22T12:30:15.000000Z"
QUEUED_ORDER_ID = 109
DISPATCHED_ORDER_ID = 112
REMOVED_ORDER_ID = 113
CANCELLED_WITH_DATE_ORDER_ID = 103
WITHOUT_DATE_ORDER_ID = 102


async def test_mark_dispatched_when_order_is_in_the_queue_writes_dispatched_at(adapter, db):
    # 1. Arrange
    ORDER_ID = QUEUED_ORDER_ID

    # 2. Act
    await adapter.mark_dispatched(ORDER_ID, NOW)

    # 3. Assert
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND dispatched_at = ? AND dispatch_removed_at IS NULL AND required_dispatch_date = ?"
            " AND status = ?",
            (ORDER_ID, NOW_DB, "2026-10-21", "paid"),
        )
        == 1
    )
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at IS NOT NULL") == 2


async def test_mark_dispatched_when_order_was_already_dispatched_raises_conflict_error(adapter, db):
    # 1. Arrange
    ORDER_ID = DISPATCHED_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.mark_dispatched(ORDER_ID, NOW)
    # Nothing was written: only the already dispatched order (112) has dispatched_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at = ?", (NOW_DB,)) == 0


async def test_mark_dispatched_when_order_was_removed_raises_conflict_error(adapter, db):
    # 1. Arrange
    ORDER_ID = REMOVED_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.mark_dispatched(ORDER_ID, NOW)
    # Nothing was written: only the already dispatched order (112) has dispatched_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at = ?", (NOW_DB,)) == 0


async def test_mark_dispatched_when_order_is_cancelled_raises_conflict_error(adapter, db):
    # 1. Arrange
    ORDER_ID = CANCELLED_WITH_DATE_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.mark_dispatched(ORDER_ID, NOW)
    # Nothing was written: only the already dispatched order (112) has dispatched_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at = ?", (NOW_DB,)) == 0


async def test_mark_dispatched_when_order_has_no_dispatch_date_raises_conflict_error(adapter, db):
    # 1. Arrange
    ORDER_ID = WITHOUT_DATE_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.mark_dispatched(ORDER_ID, NOW)
    # Nothing was written: only the already dispatched order (112) has dispatched_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatched_at = ?", (NOW_DB,)) == 0


async def test_mark_dispatched_when_order_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    MISSING_ORDER_ID = 999999

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.mark_dispatched(MISSING_ORDER_ID, NOW)


async def test_remove_from_dispatch_when_order_is_in_the_queue_writes_dispatch_removed_at(
    adapter, db
):
    # 1. Arrange
    ORDER_ID = QUEUED_ORDER_ID

    # 2. Act
    await adapter.remove_from_dispatch(ORDER_ID, NOW)

    # 3. Assert
    assert (
        count_rows_where(
            db,
            ORDERS_TABLE,
            "id = ? AND dispatch_removed_at = ? AND dispatched_at IS NULL AND required_dispatch_date = ?"
            " AND status = ?",
            (ORDER_ID, NOW_DB, "2026-10-21", "paid"),
        )
        == 1
    )
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at IS NOT NULL") == 2


async def test_remove_from_dispatch_when_order_was_already_dispatched_raises_conflict_error(
    adapter, db
):
    # 1. Arrange
    ORDER_ID = DISPATCHED_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.remove_from_dispatch(ORDER_ID, NOW)
    # Nothing was written: only the already removed order (113) has dispatch_removed_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at = ?", (NOW_DB,)) == 0


async def test_remove_from_dispatch_when_order_was_removed_raises_conflict_error(adapter, db):
    # 1. Arrange
    ORDER_ID = REMOVED_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.remove_from_dispatch(ORDER_ID, NOW)
    # Nothing was written: only the already removed order (113) has dispatch_removed_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at = ?", (NOW_DB,)) == 0


async def test_remove_from_dispatch_when_order_is_cancelled_raises_conflict_error(adapter, db):
    # 1. Arrange
    ORDER_ID = CANCELLED_WITH_DATE_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.remove_from_dispatch(ORDER_ID, NOW)
    # Nothing was written: only the already removed order (113) has dispatch_removed_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at = ?", (NOW_DB,)) == 0


async def test_remove_from_dispatch_when_order_has_no_dispatch_date_raises_conflict_error(
    adapter, db
):
    # 1. Arrange
    ORDER_ID = WITHOUT_DATE_ORDER_ID

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.remove_from_dispatch(ORDER_ID, NOW)
    # Nothing was written: only the already removed order (113) has dispatch_removed_at.
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at IS NOT NULL") == 1
    assert count_rows_where(db, ORDERS_TABLE, "dispatch_removed_at = ?", (NOW_DB,)) == 0


async def test_remove_from_dispatch_when_order_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    MISSING_ORDER_ID = 999999

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.remove_from_dispatch(MISSING_ORDER_ID, NOW)
