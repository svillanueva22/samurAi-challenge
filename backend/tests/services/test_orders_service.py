from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from src.domain.models.orders import LogisticType, Order, OrderItem, OrderStatus, UpsertResult
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.domain.ports.orders_port import OrdersPort
from src.services.orders_service import OrdersService
from src.shared.exceptions import ExternalAPIError, NotFoundError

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
    return AsyncMock(spec=OrdersPort)


@pytest.fixture
def service(marketplace_orders_port, orders_port) -> OrdersService:
    return OrdersService(marketplace_orders_port, orders_port)


async def test_sync_order_when_order_is_new_returns_created(
    service, marketplace_orders_port, orders_port
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.CREATED

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == UpsertResult.CREATED


async def test_sync_order_when_stored_version_is_newer_returns_skipped(
    service, marketplace_orders_port, orders_port
):
    # 1. Arrange
    marketplace_orders_port.get_order.return_value = make_order()
    orders_port.upsert.return_value = UpsertResult.SKIPPED

    # 2. Act
    result = await service.sync_order(ORDER_ID)

    # 3. Assert
    assert result == UpsertResult.SKIPPED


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
