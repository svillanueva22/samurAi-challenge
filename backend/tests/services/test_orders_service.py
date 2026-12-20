from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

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
from src.domain.models.stock import MovementKind, StockMovement, StockOutcome
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.services.orders_service import OrdersService
from src.services.stock_service import StockService
from src.shared.exceptions import ConflictError, ExternalAPIError, NotFoundError

ORDER_ID = 2000006523481
NOW = datetime(2026, 10, 20, 12, 15, tzinfo=UTC)


def make_order() -> Order:
    return Order(
        id=ORDER_ID,
        status=OrderStatus.PAID,
        date_created=NOW,
        date_closed=NOW,
        last_updated=NOW,
        total_amount=Decimal("37000"),
        currency_id="ARS",
        shipping_id=44001,
        logistic_type=LogisticType.SELF_SERVICE,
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
    )


@pytest.fixture
def marketplace_orders_port() -> AsyncMock:
    return AsyncMock(spec=MarketplaceOrdersPort)


@pytest.fixture
def orders_port() -> AsyncMock:
    port = AsyncMock(spec=OrdersPort)
    # The real port's set_stock_status returns None.
    port.set_stock_status.return_value = None
    return port


@pytest.fixture
def stock_service() -> AsyncMock:
    return AsyncMock(spec=StockService)


@pytest.fixture
def service(marketplace_orders_port, orders_port, stock_service) -> OrdersService:
    return OrdersService(marketplace_orders_port, orders_port, stock_service)


async def test_sync_order_when_order_is_new_and_paid_returns_created_and_deducted(
    service, marketplace_orders_port, orders_port, stock_service
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.CREATED
    stock_service.apply_order.return_value = StockOutcome(
        stock_status=OrderStockStatus.DEDUCTED,
        movements=[
            StockMovement(
                order_id=ORDER_ID,
                sku="REM-NEG-M",
                kind=MovementKind.SALE,
                quantity=2,
                created_at=NOW,
            )
        ],
        paused_skus=[],
        reactivated_skus=[],
        alert=None,
    )
    EXPECTED = SyncResult(upsert=UpsertResult.CREATED, stock_status=OrderStockStatus.DEDUCTED)

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_sync_order_when_stored_version_is_newer_returns_skipped_without_stock_status(
    service, marketplace_orders_port, orders_port
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.SKIPPED
    EXPECTED = SyncResult(upsert=UpsertResult.SKIPPED, stock_status=None)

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
