import httpx
import pytest
import respx

from src.adapters.meli.publications_adapter import MeliPublicationsAdapter
from src.domain.models.publications import (
    Publication,
    PublicationStatus,
    Variation,
    VariationStatus,
)
from src.shared.exceptions import ExternalAPIError, InvalidExternalResponseError, NotFoundError
from tests.adapters.meli.conftest import load_fixture


@pytest.fixture
def adapter(http_client: httpx.AsyncClient) -> MeliPublicationsAdapter:
    return MeliPublicationsAdapter(http_client)


async def test_get_publication_when_publication_has_variations_returns_publication_with_variations(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    PUBLICATION_ID = "MLA1100000001"
    meli_api.get(f"/items/{PUBLICATION_ID}").respond(
        200, json=load_fixture("item_with_variations.json")
    )
    EXPECTED = Publication(
        id=PUBLICATION_ID,
        title="Remera lisa algodón",
        status=PublicationStatus.ACTIVE,
        paused_reason=None,
        variations=[
            Variation(
                marketplace_variation_id=111001,
                sku="REM-NEG-M",
                label="Negro / M",
                status=VariationStatus.ACTIVE,
                paused_reason=None,
            ),
            Variation(
                marketplace_variation_id=111002,
                sku="REM-NEG-L",
                label="Negro / L",
                status=VariationStatus.ACTIVE,
                paused_reason=None,
            ),
        ],
    )

    # 2. Act
    result = await adapter.get_publication(PUBLICATION_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_publication_when_publication_has_no_variations_returns_publication_with_synthetic_variation(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    PUBLICATION_ID = "MLA1100000004"
    meli_api.get(f"/items/{PUBLICATION_ID}").respond(
        200, json=load_fixture("item_without_variations.json")
    )
    EXPECTED = Publication(
        id=PUBLICATION_ID,
        title="Gorra trucker negra",
        status=PublicationStatus.ACTIVE,
        paused_reason=None,
        variations=[
            Variation(
                marketplace_variation_id=None,
                sku="GOR-001",
                label=None,
                status=VariationStatus.ACTIVE,
                paused_reason=None,
            ),
        ],
    )

    # 2. Act
    result = await adapter.get_publication(PUBLICATION_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_publication_when_api_returns_404_raises_not_found_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    MISSING_PUBLICATION_ID = "MLA9999999999"
    meli_api.get(f"/items/{MISSING_PUBLICATION_ID}").respond(404)

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.get_publication(MISSING_PUBLICATION_ID)


async def test_get_publication_when_api_returns_500_raises_external_api_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    PUBLICATION_ID = "MLA1100000004"
    meli_api.get(f"/items/{PUBLICATION_ID}").respond(500)

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await adapter.get_publication(PUBLICATION_ID)


async def test_list_publications_when_catalog_has_publications_returns_all_publications(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get("/items").respond(200, json=load_fixture("items_list.json"))
    EXPECTED = [
        Publication(
            id="MLA1100000001",
            title="Remera lisa algodón",
            status=PublicationStatus.ACTIVE,
            paused_reason=None,
            variations=[
                Variation(
                    marketplace_variation_id=111001,
                    sku="REM-NEG-M",
                    label="Negro / M",
                    status=VariationStatus.ACTIVE,
                    paused_reason=None,
                ),
                Variation(
                    marketplace_variation_id=111002,
                    sku="REM-NEG-L",
                    label="Negro / L",
                    status=VariationStatus.ACTIVE,
                    paused_reason=None,
                ),
            ],
        ),
        Publication(
            id="MLA1100000004",
            title="Gorra trucker negra",
            status=PublicationStatus.ACTIVE,
            paused_reason=None,
            variations=[
                Variation(
                    marketplace_variation_id=None,
                    sku="GOR-001",
                    label=None,
                    status=VariationStatus.ACTIVE,
                    paused_reason=None,
                ),
            ],
        ),
    ]

    # 2. Act
    result = await adapter.list_publications()

    # 3. Assert
    assert result == EXPECTED


async def test_list_publications_when_api_returns_500_raises_external_api_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get("/items").respond(500)

    # 2. Act / 3. Assert
    with pytest.raises(ExternalAPIError):
        await adapter.list_publications()


async def test_list_publications_when_payload_is_not_a_list_raises_invalid_external_response_error(
    adapter, meli_api: respx.MockRouter
):
    # 1. Arrange
    meli_api.get("/items").respond(200, json=load_fixture("items_not_a_list.json"))

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.list_publications()
