from datetime import datetime, timedelta, timezone

import pytest

from src.adapters.files.warehouse_stock_adapter import JsonWarehouseStockAdapter
from src.domain.models.stock import StockSnapshot
from src.shared.exceptions import InvalidExternalResponseError
from tests.adapters.files.conftest import FIXTURES_DIR


async def test_get_snapshot_when_file_is_valid_returns_full_snapshot():
    # 1. Arrange
    adapter = JsonWarehouseStockAdapter(FIXTURES_DIR / "stock.json")
    EXPECTED = StockSnapshot(
        seller_id=468424240,
        as_of=datetime(2026, 10, 20, 6, 0, tzinfo=timezone(timedelta(hours=-3))),
        quantities={
            "REM-NEG-M": 10,
            "REM-NEG-L": 6,
            "GOR-001": 25,
            "ZAP-42": 3,
            "ZAP-43": 2,
            "BOT-500": 1,
        },
    )

    # 2. Act
    result = await adapter.get_snapshot()

    # 3. Assert
    assert result == EXPECTED


async def test_get_snapshot_when_quantity_is_negative_raises_invalid_external_response_error():
    # 1. Arrange
    adapter = JsonWarehouseStockAdapter(FIXTURES_DIR / "stock_negative_quantity.json")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_snapshot()


async def test_get_snapshot_when_as_of_has_no_timezone_raises_invalid_external_response_error():
    # 1. Arrange
    adapter = JsonWarehouseStockAdapter(FIXTURES_DIR / "stock_naive_as_of.json")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_snapshot()


async def test_get_snapshot_when_file_does_not_exist_raises_invalid_external_response_error():
    # 1. Arrange
    adapter = JsonWarehouseStockAdapter(FIXTURES_DIR / "missing.json")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_snapshot()
