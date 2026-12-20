from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
import respx

from src.adapters.meli.orders_adapter import MeliOrdersAdapter
from src.domain.models.orders import LogisticType, Order, OrderItem, OrderStatus
from src.shared.exceptions import ExternalAPIError, InvalidExternalResponseError, NotFoundError
from tests.adapters.meli.conftest import load_fixture

# Meli returns dates with a -04:00 offset.
MELI_TZ = timezone(timedelta(hours=-4))
ORDER_ID = 2000006523481


@pytest.fixture
def adapter(http_client: httpx.AsyncClient) -> MeliOrdersAdapter:
    return MeliOrdersAdapter(http_client)


async def test_get_order_when_order_exists_returns_order(adapter, meli_api: respx.MockRouter):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").respond(200, json=load_fixture("order_single_item.json"))
    EXPECTED = Order(
        id=ORDER_ID,
        status=OrderStatus.PAID,
        date_created=datetime(2026, 10, 20, 8, 11, tzinfo=MELI_TZ),
        date_closed=datetime(2026, 10, 20, 8, 15, tzinfo=MELI_TZ),
        last_updated=datetime(2026, 10, 20, 8, 15, tzinfo=MELI_TZ),
        total_amount=Decimal("37000"),
        currency_id="ARS",
        shipping_id=44001,
        logistic_type=LogisticType.SELF_SERVICE,
        items=[
            OrderItem(
                item_id="MLA1100000001",
                variation_id=111001,
                sku="REM-NEG-M",
                title="Remera lisa algodón",
                quantity=2,
                unit_price=Decimal("18500"),
            )
        ],
    )

    # 2. Act
    result = await adapter.get_order(ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_order_when_order_has_two_items_with_same_sku_returns_all_items(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    TWO_ITEMS_ORDER_ID = 2000006523483
    meli_api.get(f"/orders/{TWO_ITEMS_ORDER_ID}").respond(
        200, json=load_fixture("order_same_sku_two_items.json")
    )
    EXPECTED = Order(
        id=TWO_ITEMS_ORDER_ID,
        status=OrderStatus.PAID,
        date_created=datetime(2026, 10, 20, 9, 1, tzinfo=MELI_TZ),
        date_closed=datetime(2026, 10, 20, 9, 5, tzinfo=MELI_TZ),
        last_updated=datetime(2026, 10, 20, 9, 5, tzinfo=MELI_TZ),
        total_amount=Decimal("40400"),
        currency_id="ARS",
        shipping_id=44003,
        logistic_type=LogisticType.DROP_OFF,
        items=[
            OrderItem(
                item_id="MLA1100000002",
                variation_id=None,
                sku="REM-NEG-M",
                title="Remera negra talle M - Envío gratis",
                quantity=1,
                unit_price=Decimal("21900"),
            ),
            OrderItem(
                item_id="MLA1100000001",
                variation_id=111001,
                sku="REM-NEG-M",
                title="Remera lisa algodón",
                quantity=1,
                unit_price=Decimal("18500"),
            ),
        ],
    )

    # 2. Act
    result = await adapter.get_order(TWO_ITEMS_ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_order_when_item_has_no_sku_returns_item_with_null_sku(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    NO_SKU_ORDER_ID = 2000006523492
    meli_api.get(f"/orders/{NO_SKU_ORDER_ID}").respond(
        200, json=load_fixture("order_without_sku.json")
    )
    EXPECTED = Order(
        id=NO_SKU_ORDER_ID,
        status=OrderStatus.PAID,
        date_created=datetime(2026, 10, 20, 12, 29, tzinfo=MELI_TZ),
        date_closed=datetime(2026, 10, 20, 12, 30, tzinfo=MELI_TZ),
        last_updated=datetime(2026, 10, 20, 12, 30, tzinfo=MELI_TZ),
        total_amount=Decimal("3000"),
        currency_id="ARS",
        shipping_id=44012,
        logistic_type=LogisticType.DROP_OFF,
        items=[
            OrderItem(
                item_id="MLA1100000008",
                variation_id=None,
                sku=None,
                title="Llavero de regalo",
                quantity=2,
                unit_price=Decimal("1500"),
            )
        ],
    )

    # 2. Act
    result = await adapter.get_order(NO_SKU_ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_order_when_order_is_not_paid_returns_null_date_closed(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    NOT_PAID_ORDER_ID = 2000006523484
    meli_api.get(f"/orders/{NOT_PAID_ORDER_ID}").respond(
        200, json=load_fixture("order_not_paid.json")
    )
    EXPECTED = Order(
        id=NOT_PAID_ORDER_ID,
        status=OrderStatus.CONFIRMED,
        date_created=datetime(2026, 10, 20, 9, 30, tzinfo=MELI_TZ),
        date_closed=None,
        last_updated=datetime(2026, 10, 20, 9, 30, tzinfo=MELI_TZ),
        total_amount=Decimal("29400"),
        currency_id="ARS",
        shipping_id=44004,
        logistic_type=LogisticType.SELF_SERVICE,
        items=[
            OrderItem(
                item_id="MLA1100000004",
                variation_id=None,
                sku="GOR-001",
                title="Gorra trucker negra",
                quantity=3,
                unit_price=Decimal("9800"),
            )
        ],
    )

    # 2. Act
    result = await adapter.get_order(NOT_PAID_ORDER_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_order_when_api_returns_404_raises_not_found_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    MISSING_ORDER_ID = 2000006599999
    meli_api.get(f"/orders/{MISSING_ORDER_ID}").respond(404, json={"message": "not_found"})

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.get_order(MISSING_ORDER_ID)


async def test_get_order_when_api_returns_500_raises_external_api_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").respond(500)

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await adapter.get_order(ORDER_ID)


async def test_get_order_when_api_returns_429_raises_external_api_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").respond(429)

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await adapter.get_order(ORDER_ID)


async def test_get_order_when_request_times_out_raises_external_api_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").mock(side_effect=httpx.ReadTimeout("timeout"))

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await adapter.get_order(ORDER_ID)


async def test_get_order_when_connection_fails_raises_external_api_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").mock(side_effect=httpx.ConnectError("connection refused"))

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await adapter.get_order(ORDER_ID)


async def test_get_order_when_api_returns_401_raises_invalid_external_response_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").respond(401)

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_order(ORDER_ID)


async def test_get_order_when_body_is_not_json_raises_invalid_external_response_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").respond(200, text="<html>error</html>")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_order(ORDER_ID)


async def test_get_order_when_payload_misses_a_field_raises_invalid_external_response_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").respond(200, json=load_fixture("order_missing_status.json"))

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_order(ORDER_ID)


async def test_get_order_when_status_is_unknown_raises_invalid_external_response_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get(f"/orders/{ORDER_ID}").respond(200, json=load_fixture("order_unknown_status.json"))

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_order(ORDER_ID)
