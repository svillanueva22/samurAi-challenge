import httpx
import pytest
import respx

from src.adapters.meli.items_adapter import MeliItemsAdapter
from src.domain.models.items import Item, ItemStatus, ItemVariation
from src.shared.exceptions import ExternalAPIError, NotFoundError
from tests.adapters.meli.conftest import load_fixture


@pytest.fixture
def adapter(http_client: httpx.AsyncClient) -> MeliItemsAdapter:
    return MeliItemsAdapter(http_client)


async def test_get_item_when_item_has_variations_returns_item_with_variations(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    ITEM_ID = "MLA1100000001"
    meli_api.get(f"/items/{ITEM_ID}").respond(200, json=load_fixture("item_with_variations.json"))
    EXPECTED = Item(
        id=ITEM_ID,
        title="Remera lisa algodón",
        status=ItemStatus.ACTIVE,
        sku=None,
        available_quantity=16,
        variations=[
            ItemVariation(id=111001, sku="REM-NEG-M", available_quantity=10),
            ItemVariation(id=111002, sku="REM-NEG-L", available_quantity=6),
        ],
    )

    # 2. Act
    result = await adapter.get_item(ITEM_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_item_when_item_has_no_variations_returns_item_with_sku(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    ITEM_ID = "MLA1100000004"
    meli_api.get(f"/items/{ITEM_ID}").respond(200, json=load_fixture("item_without_variations.json"))
    EXPECTED = Item(
        id=ITEM_ID,
        title="Gorra trucker negra",
        status=ItemStatus.ACTIVE,
        sku="GOR-001",
        available_quantity=25,
        variations=[],
    )

    # 2. Act
    result = await adapter.get_item(ITEM_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_item_when_api_returns_404_raises_not_found_error(adapter, meli_api: respx.MockRouter):
    # 1. Arrange
    MISSING_ITEM_ID = "MLA9999999999"
    meli_api.get(f"/items/{MISSING_ITEM_ID}").respond(404)

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.get_item(MISSING_ITEM_ID)


async def test_get_item_when_api_returns_500_raises_external_api_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    ITEM_ID = "MLA1100000004"
    meli_api.get(f"/items/{ITEM_ID}").respond(500)

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await adapter.get_item(ITEM_ID)
