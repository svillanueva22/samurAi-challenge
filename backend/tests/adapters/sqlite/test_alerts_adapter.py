import json
from datetime import UTC, datetime

import pytest

from src.adapters.sqlite.alerts_adapter import SqliteAlertsAdapter
from src.domain.models.alerts import Alert, AlertFilters, AlertType, StockShortage
from src.shared.pagination import Page
from tests.adapters.sqlite.conftest import count_rows, count_rows_where

ALERTS_TABLE = "alerts"
PAGE_SIZE = 2

TYPE = AlertType.INSUFFICIENT_STOCK


def _utc(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 10, 20, hour, minute, tzinfo=UTC)


def _shortage(sku: str, requested: int, available: int) -> StockShortage:
    return StockShortage(sku=sku, requested=requested, available=available)


def _alert(
    id: int,
    order_id: int,
    info: list[StockShortage],
    created_at: datetime,
    resolved_at: datetime | None,
) -> Alert:
    return Alert(
        id=id,
        order_id=order_id,
        type=TYPE,
        info=info,
        created_at=created_at,
        resolved_at=resolved_at,
    )


# Mirror of initial-test-data.sql.
DATASET = {
    1: _alert(1, 101, [_shortage("REM-NEG-M", 2, 1)], _utc(10), _utc(10, 30)),
    2: _alert(2, 102, [_shortage("REM-NEG-M", 2, 1), _shortage("BOT-500", 1, 0)], _utc(11), None),
    3: _alert(3, 103, [_shortage("GOR-001", 2, 0)], _utc(12), _utc(12, 40)),
    4: _alert(4, 104, [_shortage("ZAP-42", 1, 0)], _utc(13), None),
    5: _alert(5, 105, [_shortage("GOR-001", 30, 24)], _utc(14), None),
    6: _alert(6, 106, [_shortage("ZAP-42", 2, 0)], _utc(14), _utc(15)),
    7: _alert(7, 107, [_shortage("REM-NEG-L", 5, 4)], _utc(15), None),
}


def _page(ids: list[int], total: int, page: int) -> Page[Alert]:
    return Page[Alert](
        items=[DATASET[id] for id in ids], total=total, page=page, page_size=PAGE_SIZE
    )


@pytest.fixture
def adapter(connection) -> SqliteAlertsAdapter:
    return SqliteAlertsAdapter(connection)


# --- create ------------------------------------------------------------------


async def test_create_when_order_has_no_alert_returns_new_alert(adapter, db):
    # 1. Arrange
    ORDER_ID_WITHOUT_ALERT = 108
    INFO = [_shortage("ZAP-42", 3, 0), _shortage("GOR-001", 30, 24)]
    NOW = _utc(18, 0)
    EXPECTED = _alert(8, ORDER_ID_WITHOUT_ALERT, INFO, NOW, None)
    EXPECTED_INFO_JSON = json.dumps(
        [
            {"sku": "ZAP-42", "requested": 3, "available": 0},
            {"sku": "GOR-001", "requested": 30, "available": 24},
        ]
    )

    # 2. Act
    result = await adapter.create(ORDER_ID_WITHOUT_ALERT, TYPE, INFO, NOW)

    # 3. Assert
    assert result == EXPECTED
    assert count_rows(db, ALERTS_TABLE) == 8
    assert (
        count_rows_where(
            db,
            ALERTS_TABLE,
            "id = ? AND order_id = ? AND type = ? AND info = ? AND created_at = ? AND resolved_at IS NULL",
            (
                8,
                ORDER_ID_WITHOUT_ALERT,
                "insufficient_stock",
                EXPECTED_INFO_JSON,
                "2026-10-20T18:00:00.000000Z",
            ),
        )
        == 1
    )


async def test_create_when_alert_already_exists_returns_the_existing_alert_untouched(adapter, db):
    # 1. Arrange
    ORDER_ID_WITH_OPEN_ALERT = 102
    NEW_INFO = [_shortage("ZAP-43", 9, 2)]
    NOW = _utc(18, 0)
    EXPECTED = DATASET[2]

    # 2. Act
    result = await adapter.create(ORDER_ID_WITH_OPEN_ALERT, TYPE, NEW_INFO, NOW)

    # 3. Assert
    assert result == EXPECTED
    assert count_rows_where(db, ALERTS_TABLE, "order_id = ?", (ORDER_ID_WITH_OPEN_ALERT,)) == 1
    assert (
        count_rows_where(
            db,
            ALERTS_TABLE,
            "id = ? AND order_id = ? AND type = ? AND created_at = ? AND resolved_at IS NULL"
            " AND info LIKE ? AND info LIKE ?",
            (
                2,
                ORDER_ID_WITH_OPEN_ALERT,
                "insufficient_stock",
                "2026-10-20T11:00:00.000000Z",
                '%"REM-NEG-M"%',
                '%"BOT-500"%',
            ),
        )
        == 1
    )


# --- resolve -----------------------------------------------------------------


async def test_resolve_when_alert_is_open_returns_resolved_alert(adapter, db):
    # 1. Arrange
    ORDER_ID_WITH_OPEN_ALERT = 102
    NOW = _utc(18, 0)
    EXPECTED = _alert(2, 102, DATASET[2].info, _utc(11), NOW)

    # 2. Act
    result = await adapter.resolve(ORDER_ID_WITH_OPEN_ALERT, TYPE, NOW)

    # 3. Assert
    assert result == EXPECTED
    assert (
        count_rows_where(
            db,
            ALERTS_TABLE,
            "id = ? AND order_id = ? AND type = ? AND created_at = ? AND resolved_at = ?",
            (
                2,
                ORDER_ID_WITH_OPEN_ALERT,
                "insufficient_stock",
                "2026-10-20T11:00:00.000000Z",
                "2026-10-20T18:00:00.000000Z",
            ),
        )
        == 1
    )


async def test_resolve_when_alert_is_already_resolved_returns_none(adapter, db):
    # 1. Arrange
    ORDER_ID_WITH_RESOLVED_ALERT = 101
    NOW = _utc(18, 0)

    # 2. Act
    result = await adapter.resolve(ORDER_ID_WITH_RESOLVED_ALERT, TYPE, NOW)

    # 3. Assert
    assert result is None
    # The original resolution date is kept.
    assert (
        count_rows_where(
            db,
            ALERTS_TABLE,
            "id = ? AND order_id = ? AND resolved_at = ?",
            (1, ORDER_ID_WITH_RESOLVED_ALERT, "2026-10-20T10:30:00.000000Z"),
        )
        == 1
    )


async def test_resolve_when_order_has_no_alert_returns_none(adapter, db):
    # 1. Arrange
    ORDER_ID_WITHOUT_ALERT = 108
    NOW = _utc(18, 0)

    # 2. Act
    result = await adapter.resolve(ORDER_ID_WITHOUT_ALERT, TYPE, NOW)

    # 3. Assert
    assert result is None
    assert count_rows_where(db, ALERTS_TABLE, "order_id = ?", (ORDER_ID_WITHOUT_ALERT,)) == 0


# --- list_alerts: the 8 pagination scenarios (filter = resolved) ---------------------------


async def test_list_alerts_when_there_are_no_alerts_returns_empty_page(empty_connection):
    # 1. Arrange
    adapter = SqliteAlertsAdapter(empty_connection)
    FILTERS = AlertFilters()
    EXPECTED = Page[Alert](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_alerts_when_first_page_without_filters_returns_newest_alerts(adapter):
    # 1. Arrange
    FILTERS = AlertFilters()
    EXPECTED = _page([7, 6], total=7, page=1)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_alerts_when_second_page_without_filters_returns_next_alerts_breaking_ties_by_id(
    adapter,
):
    # 1. Arrange
    FILTERS = AlertFilters()
    # 5 and 6 share created_at: the higher id goes first, so 6 closes page 1 and 5 opens page 2.
    EXPECTED = _page([5, 4], total=7, page=2)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_alerts_when_page_is_out_of_range_without_filters_returns_last_page(adapter):
    # 1. Arrange
    FILTERS = AlertFilters()
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page([1], total=7, page=4)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_alerts_when_filter_matches_nothing_returns_empty_page(empty_connection):
    # 1. Arrange
    adapter = SqliteAlertsAdapter(empty_connection)
    FILTERS = AlertFilters(resolved=True)
    EXPECTED = Page[Alert](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_alerts_when_first_page_filtered_by_open_returns_open_alerts(adapter):
    # 1. Arrange
    FILTERS = AlertFilters(resolved=False)
    EXPECTED = _page([7, 5], total=4, page=1)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_alerts_when_second_page_filtered_by_open_returns_next_open_alerts(adapter):
    # 1. Arrange
    FILTERS = AlertFilters(resolved=False)
    EXPECTED = _page([4, 2], total=4, page=2)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, 2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_alerts_when_page_is_out_of_range_filtered_by_resolved_returns_last_page(
    adapter,
):
    # 1. Arrange
    FILTERS = AlertFilters(resolved=True)
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page([1], total=3, page=2)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


# --- list_alerts: other filters -------------------------------------------------------------


async def test_list_alerts_when_first_page_filtered_by_resolved_returns_resolved_alerts(adapter):
    # 1. Arrange
    FILTERS = AlertFilters(resolved=True)
    EXPECTED = _page([6, 3], total=3, page=1)

    # 2. Act
    result = await adapter.list_alerts(FILTERS, 1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED
