from datetime import UTC, datetime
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
from src.shared.exceptions import NotFoundError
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
    )


def _item(item_id: str, variation_id: int | None, sku: str | None, title: str, quantity: int, price: str) -> OrderItem:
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
    101: _order(101, OrderStatus.PAID, _utc(10, 0), _utc(10, 5), _utc(10, 5), "37000", 5001, LogisticType.SELF_SERVICE,
                [_item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 2, "18500")],
                stock_status=OrderStockStatus.DEDUCTED),
    102: _order(102, OrderStatus.PAID, _utc(11, 0), _utc(11, 2), _utc(11, 2), "40400", 5002, LogisticType.CROSS_DOCKING,
                [_item("MLA1100000002", None, "REM-NEG-M", "[REMERA_ENVIO_GRATIS]", 1, "21900"),
                 _item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 1, "18500")],
                stock_status=OrderStockStatus.INSUFFICIENT),
    103: _order(103, OrderStatus.CANCELLED, _utc(12, 0), _utc(12, 1), _utc(12, 40), "19600", 5003, LogisticType.SELF_SERVICE,
                [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 2, "9800")],
                stock_status=OrderStockStatus.RETURNED),
    104: _order(104, OrderStatus.PAID, _utc(13, 0), _utc(13, 1), _utc(13, 1), "3000", 5004, LogisticType.SELF_SERVICE,
                [_item("MLA1100000008", None, None, "[LLAVERO]", 2, "1500")],
                stock_status=OrderStockStatus.UNTRACKED),
    105: _order(105, OrderStatus.CONFIRMED, _utc(14, 0), None, _utc(14, 0), "29400", 5005, LogisticType.DROP_OFF,
                [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 3, "9800")]),
    106: _order(106, OrderStatus.PAID, _utc(15, 0), _utc(15, 1), _utc(15, 1), "129800", 5006, LogisticType.FULFILLMENT,
                [_item("MLA1100000005", 555001, "ZAP-42", "[ZAPATILLA]", 2, "64900")],
                stock_status=OrderStockStatus.FULFILLMENT),
    107: _order(107, OrderStatus.PAID, _utc(16, 0), _utc(16, 1), _utc(16, 1), "18500.50", 5007, LogisticType.SELF_SERVICE,
                [_item("MLA1100000001", 111002, "REM-NEG-L", "[REMERA]", 1, "18500.50")]),
    108: _order(108, OrderStatus.PAID, _utc(17, 0), _utc(17, 1), _utc(17, 1), "9800", None, None,
                [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")]),
}


def _page(ids: list[int], total: int, page: int) -> Page[Order]:
    return Page[Order](items=[DATASET[id] for id in ids], total=total, page=page, page_size=PAGE_SIZE)


@pytest.fixture
def adapter(connection) -> SqliteOrdersAdapter:
    return SqliteOrdersAdapter(connection)


# --- upsert ---------------------------------------------------------------


async def test_upsert_when_order_is_new_returns_created(adapter, db):
    # 1. Arrange
    NEW_ORDER_ID = 999
    ORDER = _order(
        NEW_ORDER_ID, OrderStatus.PAID, _utc(18, 0), _utc(18, 5), _utc(18, 5), "40400.25", 5999,
        LogisticType.DROP_OFF,
        [_item("MLA1100000002", None, "REM-NEG-M", "[REMERA_ENVIO_GRATIS]", 1, "21900.25"),
         _item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 1, "18500")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.CREATED
    assert count_rows_where(
        db, ORDERS_TABLE,
        "id = ? AND status = ? AND date_created = ? AND date_closed = ? AND last_updated = ?"
        " AND total_amount = ? AND currency_id = ? AND shipping_id = ? AND logistic_type = ?"
        " AND stock_status = ?",
        (NEW_ORDER_ID, "paid", "2026-10-20T18:00:00.000000Z", "2026-10-20T18:05:00.000000Z",
         "2026-10-20T18:05:00.000000Z", "40400.25", "ARS", 5999, "drop_off", "none"),
    ) == 1
    assert count_rows_where(db, ORDER_ITEMS_TABLE, "order_id = ?", (NEW_ORDER_ID,)) == 2
    assert count_rows_where(
        db, ORDER_ITEMS_TABLE,
        "order_id = ? AND position = 0 AND item_id = ? AND variation_id IS NULL AND sku = ?"
        " AND title = ? AND quantity = 1 AND unit_price = ?",
        (NEW_ORDER_ID, "MLA1100000002", "REM-NEG-M", "[REMERA_ENVIO_GRATIS]", "21900.25"),
    ) == 1
    assert count_rows_where(
        db, ORDER_ITEMS_TABLE,
        "order_id = ? AND position = 1 AND item_id = ? AND variation_id = ? AND sku = ?"
        " AND title = ? AND quantity = 1 AND unit_price = ?",
        (NEW_ORDER_ID, "MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", "18500"),
    ) == 1


async def test_upsert_when_last_updated_is_newer_returns_updated(adapter, db):
    # 1. Arrange
    CONFIRMED_ORDER_ID = 105
    ORDER = _order(
        CONFIRMED_ORDER_ID, OrderStatus.PAID, _utc(14, 0), _utc(14, 30), _utc(14, 30), "9800", 5005,
        LogisticType.DROP_OFF,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 1, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.UPDATED
    assert count_rows_where(
        db, ORDERS_TABLE,
        "id = ? AND status = ? AND date_created = ? AND date_closed = ? AND last_updated = ?"
        " AND total_amount = ? AND currency_id = ? AND shipping_id = ? AND logistic_type = ?"
        " AND stock_status = ?",
        (CONFIRMED_ORDER_ID, "paid", "2026-10-20T14:00:00.000000Z", "2026-10-20T14:30:00.000000Z",
         "2026-10-20T14:30:00.000000Z", "9800", "ARS", 5005, "drop_off", "none"),
    ) == 1
    # Items are replaced: the old one (quantity 3) is gone and only the new one remains.
    assert count_rows_where(db, ORDER_ITEMS_TABLE, "order_id = ?", (CONFIRMED_ORDER_ID,)) == 1
    assert count_rows_where(
        db, ORDER_ITEMS_TABLE,
        "order_id = ? AND position = 0 AND item_id = ? AND variation_id IS NULL AND sku = ?"
        " AND title = ? AND quantity = 1 AND unit_price = ?",
        (CONFIRMED_ORDER_ID, "MLA1100000004", "GOR-001", "[GORRA]", "9800"),
    ) == 1


async def test_upsert_when_order_has_stock_status_returns_updated_and_keeps_it(adapter, db):
    # 1. Arrange
    DEDUCTED_ORDER_ID = 101
    ORDER = _order(
        DEDUCTED_ORDER_ID, OrderStatus.PAID, _utc(10, 0), _utc(10, 5), _utc(10, 45), "37000", 5001,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000001", 111001, "REM-NEG-M", "[REMERA]", 2, "18500")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.UPDATED
    assert count_rows_where(
        db, ORDERS_TABLE, "id = ? AND last_updated = ? AND stock_status = ?",
        (DEDUCTED_ORDER_ID, "2026-10-20T10:45:00.000000Z", "deducted"),
    ) == 1


async def test_upsert_when_last_updated_is_older_returns_skipped(adapter, db):
    # 1. Arrange
    CANCELLED_ORDER_ID = 103
    # The paid version (12:10) arrives after the cancelled one (12:40) was stored.
    ORDER = _order(
        CANCELLED_ORDER_ID, OrderStatus.PAID, _utc(12, 0), _utc(12, 1), _utc(12, 10), "19600", 5003,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 5, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.SKIPPED
    assert count_rows_where(
        db, ORDERS_TABLE, "id = ? AND status = ? AND last_updated = ?",
        (CANCELLED_ORDER_ID, "cancelled", "2026-10-20T12:40:00.000000Z"),
    ) == 1
    assert count_rows_where(db, ORDER_ITEMS_TABLE, "order_id = ?", (CANCELLED_ORDER_ID,)) == 1
    assert count_rows_where(
        db, ORDER_ITEMS_TABLE, "order_id = ? AND quantity = 2", (CANCELLED_ORDER_ID,)
    ) == 1


async def test_upsert_when_last_updated_is_equal_returns_skipped(adapter, db):
    # 1. Arrange
    CANCELLED_ORDER_ID = 103
    ORDER = _order(
        CANCELLED_ORDER_ID, OrderStatus.PAID, _utc(12, 0), _utc(12, 1), _utc(12, 40), "19600", 5003,
        LogisticType.SELF_SERVICE,
        [_item("MLA1100000004", None, "GOR-001", "[GORRA]", 5, "9800")],
    )

    # 2. Act
    result = await adapter.upsert(ORDER)

    # 3. Assert
    assert result == UpsertResult.SKIPPED
    assert count_rows_where(
        db, ORDERS_TABLE, "id = ? AND status = ? AND last_updated = ?",
        (CANCELLED_ORDER_ID, "cancelled", "2026-10-20T12:40:00.000000Z"),
    ) == 1
    assert count_rows_where(
        db, ORDER_ITEMS_TABLE, "order_id = ? AND quantity = 2", (CANCELLED_ORDER_ID,)
    ) == 1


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
    EXPECTED = _page([108, 107], total=8, page=1)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_second_page_without_filters_returns_next_orders(adapter):
    # 1. Arrange
    FILTERS = OrderFilters()
    EXPECTED = _page([106, 105], total=8, page=2)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_page_is_out_of_range_without_filters_returns_last_page(adapter):
    # 1. Arrange
    FILTERS = OrderFilters()
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page([102, 101], total=8, page=4)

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
    EXPECTED = _page([108, 107], total=6, page=1)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_second_page_filtered_by_status_returns_next_matching_orders(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PAID)
    EXPECTED = _page([106, 104], total=6, page=2)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_page_is_out_of_range_filtered_by_status_returns_last_page(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PAID)
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page([102, 101], total=6, page=3)

    # 2. Act
    result = await adapter.list_orders(FILTERS, OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


# --- list_orders: other filters -----------------------------------------------


async def test_list_orders_when_filtered_by_logistic_type_returns_matching_orders(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(logistic_type=LogisticType.SELF_SERVICE)
    EXPECTED = _page([107, 104], total=4, page=1)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_orders_when_filtered_by_status_and_logistic_type_returns_orders_matching_both(adapter):
    # 1. Arrange
    FILTERS = OrderFilters(status=OrderStatus.PAID, logistic_type=LogisticType.SELF_SERVICE)
    EXPECTED = _page([101], total=3, page=2)

    # 2. Act
    result = await adapter.list_orders(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


# --- set_stock_status -------------------------------------------------------


async def test_set_stock_status_when_order_exists_updates_it(adapter, db):
    # 1. Arrange
    INSUFFICIENT_ORDER_ID = 102
    STOCK_STATUS = OrderStockStatus.DEDUCTED

    # 2. Act
    await adapter.set_stock_status(INSUFFICIENT_ORDER_ID, STOCK_STATUS)

    # 3. Assert
    assert count_rows_where(
        db, ORDERS_TABLE, "id = ? AND stock_status = ?", (INSUFFICIENT_ORDER_ID, "deducted")
    ) == 1
    # The other orders keep theirs: only 101 stays deducted besides the updated one.
    assert count_rows_where(db, ORDERS_TABLE, "stock_status = ?", ("deducted",)) == 2


async def test_set_stock_status_when_order_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    MISSING_ORDER_ID = 999999
    STOCK_STATUS = OrderStockStatus.DEDUCTED

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.set_stock_status(MISSING_ORDER_ID, STOCK_STATUS)
