import sqlite3
from datetime import UTC, datetime

import pytest

from src.adapters.sqlite.stock_adapter import SqliteStockAdapter
from src.domain.models.stock import MovementKind, Product, StockMovement
from src.shared.exceptions import ConflictError, NotFoundError
from src.shared.pagination import Page
from tests.adapters.sqlite.conftest import count_rows, count_rows_where

PRODUCTS_TABLE = "products"
STOCK_MOVEMENTS_TABLE = "stock_movements"

COUNTED_AT = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)
ZAP_43_COUNTED_AT = datetime(2026, 10, 20, 9, 30, tzinfo=UTC)

# Mirror of the products in initial-test-data.sql.
REM_NEG_M = Product(sku="REM-NEG-M", stock=5, counted_at=COUNTED_AT)
REM_NEG_L = Product(sku="REM-NEG-L", stock=4, counted_at=COUNTED_AT)
GOR_001 = Product(sku="GOR-001", stock=24, counted_at=COUNTED_AT)
ZAP_42 = Product(sku="ZAP-42", stock=0, counted_at=COUNTED_AT)
ZAP_43 = Product(sku="ZAP-43", stock=2, counted_at=ZAP_43_COUNTED_AT)
BOT_500 = Product(sku="BOT-500", stock=3, counted_at=COUNTED_AT)
ACC_001 = Product(sku="ACC-001", stock=0, counted_at=COUNTED_AT)
PRODUCTS_TOTAL = 7
PAGE_SIZE = 2

# Product ids in initial-test-data.sql (stock_movements references products by id).
REM_NEG_M_ID = 4
REM_NEG_L_ID = 3
GOR_001_ID = 2
ZAP_43_ID = 6


def _utc(hour: int, minute: int) -> datetime:
    return datetime(2026, 10, 20, hour, minute, tzinfo=UTC)


def _movement(
    order_id: int, sku: str, kind: MovementKind, quantity: int, created_at: datetime
) -> StockMovement:
    return StockMovement(
        order_id=order_id, sku=sku, kind=kind, quantity=quantity, created_at=created_at
    )


@pytest.fixture
def adapter(connection) -> SqliteStockAdapter:
    return SqliteStockAdapter(connection)


# --- create_products ---------------------------------------------------------


async def test_create_products_when_skus_are_new_stores_them(adapter, db):
    # 1. Arrange
    PRODUCTS = [
        Product(sku="[NEW_SKU_A]", stock=7, counted_at=_utc(8, 0)),
        Product(sku="[NEW_SKU_B]", stock=0, counted_at=_utc(8, 30)),
    ]
    PRODUCTS_BEFORE = PRODUCTS_TOTAL

    # 2. Act
    await adapter.create_products(PRODUCTS)

    # 3. Assert
    assert count_rows(db, PRODUCTS_TABLE) == PRODUCTS_BEFORE + len(PRODUCTS)
    assert (
        count_rows_where(
            db,
            PRODUCTS_TABLE,
            "sku = ? AND stock = ? AND counted_at = ?",
            ("[NEW_SKU_A]", 7, "2026-10-20T08:00:00.000000Z"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            PRODUCTS_TABLE,
            "sku = ? AND stock = ? AND counted_at = ?",
            ("[NEW_SKU_B]", 0, "2026-10-20T08:30:00.000000Z"),
        )
        == 1
    )


# --- find_products -----------------------------------------------------------


async def test_find_products_when_some_skus_exist_returns_only_existing_ones(adapter):
    # 1. Arrange
    SKUS = ["ZAP-43", "[MISSING_SKU]", "REM-NEG-M"]
    EXPECTED = {"ZAP-43": ZAP_43, "REM-NEG-M": REM_NEG_M}

    # 2. Act
    result = await adapter.find_products(SKUS)

    # 3. Assert
    assert result == EXPECTED


async def test_find_products_when_no_skus_are_given_returns_empty_dict(adapter):
    # 1. Arrange
    SKUS: list[str] = []

    # 2. Act
    result = await adapter.find_products(SKUS)

    # 3. Assert
    assert result == {}


# --- list_products -----------------------------------------------------------
# No filters: the four unfiltered pagination scenarios apply.
# Order: ACC-001, ZAP-42, ZAP-43, BOT-500, REM-NEG-L, REM-NEG-M, GOR-001.


async def test_list_products_when_there_are_no_products_returns_empty_page(empty_connection):
    # 1. Arrange
    adapter = SqliteStockAdapter(empty_connection)
    EXPECTED = Page[Product](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_products(1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_products_when_first_page_returns_out_of_stock_first_then_by_sku(adapter):
    # 1. Arrange
    # ACC-001 and ZAP-42 tie at 0: the SKU breaks the tie although ACC-001 has the higher id.
    EXPECTED = Page[Product](
        items=[ACC_001, ZAP_42], total=PRODUCTS_TOTAL, page=1, page_size=PAGE_SIZE
    )

    # 2. Act
    result = await adapter.list_products(1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_products_when_second_page_returns_next_products_by_stock(adapter):
    # 1. Arrange
    EXPECTED = Page[Product](
        items=[ZAP_43, BOT_500], total=PRODUCTS_TOTAL, page=2, page_size=PAGE_SIZE
    )

    # 2. Act
    result = await adapter.list_products(2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_products_when_page_is_out_of_range_returns_last_page(adapter):
    # 1. Arrange
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = Page[Product](items=[GOR_001], total=PRODUCTS_TOTAL, page=4, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_products(OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


# --- get_product -------------------------------------------------------------


async def test_get_product_when_sku_exists_returns_product(adapter):
    # 1. Arrange
    SKU = "ZAP-42"

    # 2. Act
    result = await adapter.get_product(SKU)

    # 3. Assert
    assert result == ZAP_42


async def test_get_product_when_sku_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    MISSING_SKU = "[MISSING_SKU]"

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.get_product(MISSING_SKU)


# --- find_movements ----------------------------------------------------------


async def test_find_movements_when_order_has_movements_returns_them_in_insertion_order(adapter):
    # 1. Arrange
    ORDER_ID_WITH_SALE_AND_RETURN = 103
    EXPECTED = [
        _movement(103, "GOR-001", MovementKind.SALE, 2, _utc(12, 1)),
        _movement(103, "GOR-001", MovementKind.RETURN, 2, _utc(12, 40)),
    ]

    # 2. Act
    result = await adapter.find_movements(ORDER_ID_WITH_SALE_AND_RETURN)

    # 3. Assert
    assert result == EXPECTED


async def test_find_movements_when_order_has_no_movements_returns_empty_list(adapter):
    # 1. Arrange
    ORDER_ID_WITHOUT_MOVEMENTS = 107

    # 2. Act
    result = await adapter.find_movements(ORDER_ID_WITHOUT_MOVEMENTS)

    # 3. Assert
    assert result == []


# --- record_movements --------------------------------------------------------


async def test_record_movements_when_stock_matches_updates_stock_and_inserts_movements(adapter, db):
    # 1. Arrange
    ORDER_ID = 107
    MOVEMENTS = [
        _movement(ORDER_ID, "REM-NEG-L", MovementKind.SALE, 1, _utc(18, 0)),
        _movement(ORDER_ID, "ZAP-43", MovementKind.SALE, 2, _utc(18, 0)),
    ]
    EXPECTED_STOCK = {"REM-NEG-L": 4, "ZAP-43": 2}
    EXPECTED = [
        Product(sku="REM-NEG-L", stock=3, counted_at=COUNTED_AT),
        Product(sku="ZAP-43", stock=0, counted_at=ZAP_43_COUNTED_AT),
    ]

    # 2. Act
    result = await adapter.record_movements(MOVEMENTS, EXPECTED_STOCK)

    # 3. Assert
    assert result == EXPECTED
    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("REM-NEG-L", 3)) == 1
    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("ZAP-43", 0)) == 1
    assert count_rows_where(db, STOCK_MOVEMENTS_TABLE, "order_id = ?", (ORDER_ID,)) == 2
    assert (
        count_rows_where(
            db,
            STOCK_MOVEMENTS_TABLE,
            "order_id = ? AND product_id = ? AND kind = ? AND quantity = ? AND created_at = ?",
            (ORDER_ID, REM_NEG_L_ID, "sale", 1, "2026-10-20T18:00:00.000000Z"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            STOCK_MOVEMENTS_TABLE,
            "order_id = ? AND product_id = ? AND kind = ? AND quantity = ? AND created_at = ?",
            (ORDER_ID, ZAP_43_ID, "sale", 2, "2026-10-20T18:00:00.000000Z"),
        )
        == 1
    )


async def test_record_movements_when_sale_and_return_share_a_sku_applies_the_net_delta(adapter, db):
    # 1. Arrange
    ORDER_ID = 108
    MOVEMENTS = [
        _movement(ORDER_ID, "GOR-001", MovementKind.SALE, 3, _utc(18, 0)),
        _movement(ORDER_ID, "GOR-001", MovementKind.RETURN, 1, _utc(18, 5)),
    ]
    EXPECTED_STOCK = {"GOR-001": 24}
    EXPECTED = [Product(sku="GOR-001", stock=22, counted_at=COUNTED_AT)]

    # 2. Act
    result = await adapter.record_movements(MOVEMENTS, EXPECTED_STOCK)

    # 3. Assert
    assert result == EXPECTED
    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("GOR-001", 22)) == 1
    assert count_rows_where(db, STOCK_MOVEMENTS_TABLE, "order_id = ?", (ORDER_ID,)) == 2
    assert (
        count_rows_where(
            db,
            STOCK_MOVEMENTS_TABLE,
            "order_id = ? AND product_id = ? AND kind = ? AND quantity = ? AND created_at = ?",
            (ORDER_ID, GOR_001_ID, "sale", 3, "2026-10-20T18:00:00.000000Z"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            STOCK_MOVEMENTS_TABLE,
            "order_id = ? AND product_id = ? AND kind = ? AND quantity = ? AND created_at = ?",
            (ORDER_ID, GOR_001_ID, "return", 1, "2026-10-20T18:05:00.000000Z"),
        )
        == 1
    )


async def test_record_movements_when_a_stock_changed_raises_conflict_error_and_writes_nothing(
    adapter, db
):
    # 1. Arrange
    ORDER_ID = 107
    MOVEMENTS = [
        _movement(ORDER_ID, "REM-NEG-L", MovementKind.SALE, 1, _utc(18, 0)),
        _movement(ORDER_ID, "ZAP-43", MovementKind.SALE, 1, _utc(18, 0)),
    ]
    # REM-NEG-L matches (and is updated first); ZAP-43 is stale: the whole write must roll back.
    STALE_EXPECTED_STOCK = {"REM-NEG-L": 4, "ZAP-43": 99}

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.record_movements(MOVEMENTS, STALE_EXPECTED_STOCK)

    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("REM-NEG-L", 4)) == 1
    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("ZAP-43", 2)) == 1
    assert count_rows_where(db, STOCK_MOVEMENTS_TABLE, "order_id = ?", (ORDER_ID,)) == 0


async def test_record_movements_when_sale_exceeds_stock_raises_integrity_error_and_writes_nothing(
    adapter, db
):
    # 1. Arrange
    # The service checks stock before writing; this is the backstop that keeps it from ever
    # going negative. BOT-500 (3) is updated first and must roll back with ZAP-42 (0).
    ORDER_ID = 107
    MOVEMENTS = [
        _movement(ORDER_ID, "BOT-500", MovementKind.SALE, 1, _utc(18, 0)),
        _movement(ORDER_ID, "ZAP-42", MovementKind.SALE, 1, _utc(18, 0)),
    ]
    EXPECTED_STOCK = {"BOT-500": 3, "ZAP-42": 0}

    # 2. Act / 3. Assert
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        await adapter.record_movements(MOVEMENTS, EXPECTED_STOCK)

    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("BOT-500", 3)) == 1
    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("ZAP-42", 0)) == 1
    assert count_rows_where(db, STOCK_MOVEMENTS_TABLE, "order_id = ?", (ORDER_ID,)) == 0


async def test_record_movements_when_movement_already_exists_raises_conflict_error_and_writes_nothing(
    adapter, db
):
    # 1. Arrange
    ORDER_ID_WITH_SALE = 101
    MOVEMENTS = [_movement(ORDER_ID_WITH_SALE, "REM-NEG-M", MovementKind.SALE, 1, _utc(18, 0))]
    EXPECTED_STOCK = {"REM-NEG-M": 5}

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await adapter.record_movements(MOVEMENTS, EXPECTED_STOCK)

    # The stock update that preceded the failed insert was rolled back.
    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("REM-NEG-M", 5)) == 1
    assert count_rows_where(db, STOCK_MOVEMENTS_TABLE, "order_id = ?", (ORDER_ID_WITH_SALE,)) == 1
    assert (
        count_rows_where(
            db,
            STOCK_MOVEMENTS_TABLE,
            "order_id = ? AND product_id = ? AND kind = ? AND quantity = ? AND created_at = ?",
            (ORDER_ID_WITH_SALE, REM_NEG_M_ID, "sale", 2, "2026-10-20T10:05:00.000000Z"),
        )
        == 1
    )


async def test_record_movements_when_sku_does_not_exist_raises_not_found_error_and_writes_nothing(
    adapter, db
):
    # 1. Arrange
    ORDER_ID = 107
    MOVEMENTS = [
        _movement(ORDER_ID, "REM-NEG-L", MovementKind.SALE, 1, _utc(18, 0)),
        _movement(ORDER_ID, "[MISSING_SKU]", MovementKind.SALE, 1, _utc(18, 0)),
    ]
    EXPECTED_STOCK = {"REM-NEG-L": 4, "[MISSING_SKU]": 1}

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.record_movements(MOVEMENTS, EXPECTED_STOCK)

    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("REM-NEG-L", 4)) == 1
    assert count_rows_where(db, STOCK_MOVEMENTS_TABLE, "order_id = ?", (ORDER_ID,)) == 0


async def test_record_movements_when_sku_is_missing_from_expected_stock_raises_value_error(
    adapter, db
):
    # 1. Arrange
    ORDER_ID = 107
    MOVEMENTS = [_movement(ORDER_ID, "REM-NEG-L", MovementKind.SALE, 1, _utc(18, 0))]
    EXPECTED_STOCK: dict[str, int] = {}

    # 2. Act / 3. Assert
    with pytest.raises(ValueError, match="Falta el stock esperado del SKU REM-NEG-L"):
        await adapter.record_movements(MOVEMENTS, EXPECTED_STOCK)

    assert count_rows_where(db, PRODUCTS_TABLE, "sku = ? AND stock = ?", ("REM-NEG-L", 4)) == 1
    assert count_rows_where(db, STOCK_MOVEMENTS_TABLE, "order_id = ?", (ORDER_ID,)) == 0
