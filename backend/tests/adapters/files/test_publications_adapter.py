import pytest

from src.adapters.files.publications_adapter import MeliPublicationsFileAdapter
from src.domain.models.publications import (
    Publication,
    PublicationStatus,
    Variation,
    VariationStatus,
)
from src.shared.exceptions import InvalidExternalResponseError, NotFoundError
from tests.adapters.files.conftest import FIXTURES_DIR


def make_variation(
    sku: str | None, marketplace_variation_id: int | None = None, label: str | None = None
) -> Variation:
    return Variation(
        marketplace_variation_id=marketplace_variation_id,
        sku=sku,
        label=label,
        status=VariationStatus.ACTIVE,
        paused_reason=None,
    )


def make_publication(publication_id: str, title: str, variations: list[Variation]) -> Publication:
    return Publication(
        id=publication_id,
        title=title,
        status=PublicationStatus.ACTIVE,
        paused_reason=None,
        variations=variations,
    )


CATALOG = [
    make_publication(
        "MLA1100000001",
        "Remera lisa algodón",
        [
            make_variation("REM-NEG-M", 111001, "Negro / M"),
            make_variation("REM-NEG-L", 111002, "Negro / L"),
        ],
    ),
    make_publication(
        "MLA1100000002", "Remera negra talle M - Envío gratis", [make_variation("REM-NEG-M")]
    ),
    make_publication(
        "MLA1100000003",
        "Remera negra premium",
        [
            make_variation("REM-NEG-M", 333001, "Negro / M"),
            make_variation("REM-NEG-L", 333002, "Negro / L"),
        ],
    ),
    make_publication("MLA1100000004", "Gorra trucker negra", [make_variation("GOR-001")]),
    make_publication(
        "MLA1100000005",
        "Zapatillas urbanas",
        [
            make_variation("ZAP-42", 555001, "Blanco / 42"),
            make_variation("ZAP-43", 555002, "Blanco / 43"),
        ],
    ),
    make_publication(
        "MLA1100000006",
        "Zapatillas urbanas - 6 cuotas sin interés",
        [make_variation("ZAP-42", 666001, "Blanco / 42")],
    ),
    make_publication("MLA1100000007", "Botella térmica 500ml acero", [make_variation("BOT-500")]),
    make_publication("MLA1100000008", "Llavero de regalo", [make_variation(None)]),
]


async def test_list_publications_when_file_is_valid_returns_full_catalog():
    # 1. Arrange
    adapter = MeliPublicationsFileAdapter(FIXTURES_DIR / "items.json")

    # 2. Act
    result = await adapter.list_publications()

    # 3. Assert
    assert result == CATALOG


async def test_list_publications_when_file_does_not_exist_raises_invalid_external_response_error():
    # 1. Arrange
    adapter = MeliPublicationsFileAdapter(FIXTURES_DIR / "missing.json")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.list_publications()


async def test_list_publications_when_file_is_not_json_raises_invalid_external_response_error():
    # 1. Arrange
    adapter = MeliPublicationsFileAdapter(FIXTURES_DIR / "items_not_json.json")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.list_publications()


async def test_list_publications_when_item_misses_required_field_raises_invalid_external_response_error():
    # 1. Arrange
    adapter = MeliPublicationsFileAdapter(FIXTURES_DIR / "items_invalid.json")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.list_publications()


async def test_get_publication_when_publication_exists_returns_publication():
    # 1. Arrange
    PUBLICATION_ID = "MLA1100000004"
    adapter = MeliPublicationsFileAdapter(FIXTURES_DIR / "items.json")
    EXPECTED = make_publication(PUBLICATION_ID, "Gorra trucker negra", [make_variation("GOR-001")])

    # 2. Act
    result = await adapter.get_publication(PUBLICATION_ID)

    # 3. Assert
    assert result == EXPECTED


async def test_get_publication_when_publication_does_not_exist_raises_not_found_error():
    # 1. Arrange
    MISSING_PUBLICATION_ID = "MLA9999999999"
    adapter = MeliPublicationsFileAdapter(FIXTURES_DIR / "items.json")

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.get_publication(MISSING_PUBLICATION_ID)


async def test_get_publication_when_file_does_not_exist_raises_invalid_external_response_error():
    # 1. Arrange
    PUBLICATION_ID = "MLA1100000004"
    adapter = MeliPublicationsFileAdapter(FIXTURES_DIR / "missing.json")

    # 2. Act / 3. Assert
    with pytest.raises(InvalidExternalResponseError):
        await adapter.get_publication(PUBLICATION_ID)
