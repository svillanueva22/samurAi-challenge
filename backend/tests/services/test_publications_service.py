from unittest.mock import AsyncMock

import pytest

from src.domain.models.publications import (
    Listing,
    PauseReason,
    Publication,
    PublicationStatus,
    Variation,
    VariationStatus,
)
from src.domain.ports.marketplace_publications_port import MarketplacePublicationsPort
from src.domain.ports.publications_port import PublicationsPort
from src.services.publications_service import PublicationsService

SKU = "ZAP-42"
OTHER_SKU = "ZAP-43"
PUBLICATION_ID = "MLA1100000006"
OTHER_PUBLICATION_ID = "MLA1100000005"

ACTIVE = (VariationStatus.ACTIVE, None)
PAUSED_BY_STOCK = (VariationStatus.PAUSED, PauseReason.OUT_OF_STOCK)
PAUSED_WITHOUT_REASON = (VariationStatus.PAUSED, None)


def make_variation(variation_id: int | None, sku: str | None, state: tuple = ACTIVE) -> Variation:
    status, reason = state
    return Variation(
        marketplace_variation_id=variation_id,
        sku=sku,
        label=None,
        status=status,
        paused_reason=reason,
    )


def make_publication(
    variations: list[Variation],
    status: PublicationStatus = PublicationStatus.ACTIVE,
    paused_reason: PauseReason | None = None,
    publication_id: str = PUBLICATION_ID,
) -> Publication:
    return Publication(
        id=publication_id,
        title="[TITLE]",
        status=status,
        paused_reason=paused_reason,
        variations=variations,
    )


@pytest.fixture
def publications_port() -> AsyncMock:
    port = AsyncMock(spec=PublicationsPort)
    # The real port's writes return None.
    port.create_publications.return_value = None
    port.update_statuses.return_value = None
    return port


@pytest.fixture
def marketplace_publications_port() -> AsyncMock:
    return AsyncMock(spec=MarketplacePublicationsPort)


@pytest.fixture
def service(publications_port, marketplace_publications_port) -> PublicationsService:
    return PublicationsService(publications_port, marketplace_publications_port)


# --- save_catalog --------------------------------------------------------------------------


async def test_save_catalog_when_sku_is_out_of_stock_returns_its_variations_and_publications_paused(
    service,
):
    # 1. Arrange
    CATALOG = [
        make_publication([make_variation(None, SKU)]),
        make_publication(
            [make_variation(555001, SKU), make_variation(555002, OTHER_SKU)],
            publication_id=OTHER_PUBLICATION_ID,
        ),
    ]
    OUT_OF_STOCK_SKUS = {SKU}
    EXPECTED = [
        make_publication(
            [make_variation(None, SKU, PAUSED_BY_STOCK)],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
        ),
        make_publication(
            [make_variation(555001, SKU, PAUSED_BY_STOCK), make_variation(555002, OTHER_SKU)],
            publication_id=OTHER_PUBLICATION_ID,
        ),
    ]

    # 2. Act
    result = await service.save_catalog(CATALOG, OUT_OF_STOCK_SKUS)

    # 3. Assert
    assert result == EXPECTED


async def test_save_catalog_when_no_sku_is_out_of_stock_returns_catalog_unchanged(service):
    # 1. Arrange
    CATALOG = [make_publication([make_variation(555001, SKU), make_variation(555002, None)])]
    OUT_OF_STOCK_SKUS: set[str] = set()

    # 2. Act
    result = await service.save_catalog(CATALOG, OUT_OF_STOCK_SKUS)

    # 3. Assert
    assert result == CATALOG


# --- pause_sku -----------------------------------------------------------------------------


async def test_pause_sku_when_publication_only_sells_that_sku_returns_publication_paused(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [make_publication([make_variation(None, SKU)])]
    EXPECTED = [
        make_publication(
            [make_variation(None, SKU, PAUSED_BY_STOCK)],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_pause_sku_when_publication_has_another_active_sku_returns_only_variation_paused(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication([make_variation(555001, SKU), make_variation(555002, OTHER_SKU)])
    ]
    EXPECTED = [
        make_publication(
            [make_variation(555001, SKU, PAUSED_BY_STOCK), make_variation(555002, OTHER_SKU)]
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_pause_sku_when_sku_is_sold_by_several_publications_returns_all_of_them_paused(
    service, publications_port
):
    # 1. Arrange
    # ZAP-42 in the fixtures: a variation of MLA1100000005 (next to ZAP-43) and the only
    # variation of MLA1100000006.
    publications_port.find_by_sku.return_value = [
        make_publication(
            [make_variation(555001, SKU), make_variation(555002, OTHER_SKU)],
            publication_id=OTHER_PUBLICATION_ID,
        ),
        make_publication([make_variation(666001, SKU)]),
    ]
    EXPECTED = [
        make_publication(
            [make_variation(555001, SKU, PAUSED_BY_STOCK), make_variation(555002, OTHER_SKU)],
            publication_id=OTHER_PUBLICATION_ID,
        ),
        make_publication(
            [make_variation(666001, SKU, PAUSED_BY_STOCK)],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
        ),
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_pause_sku_when_the_other_variation_is_already_out_of_stock_returns_publication_paused(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication(
            [make_variation(555001, SKU), make_variation(555002, OTHER_SKU, PAUSED_BY_STOCK)],
            publication_id=OTHER_PUBLICATION_ID,
        )
    ]
    EXPECTED = [
        make_publication(
            [
                make_variation(555001, SKU, PAUSED_BY_STOCK),
                make_variation(555002, OTHER_SKU, PAUSED_BY_STOCK),
            ],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
            publication_id=OTHER_PUBLICATION_ID,
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_pause_sku_when_publication_has_an_untracked_variation_returns_publication_still_active(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication([make_variation(555001, SKU), make_variation(555002, None)])
    ]
    EXPECTED = [
        make_publication(
            [make_variation(555001, SKU, PAUSED_BY_STOCK), make_variation(555002, None)]
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_pause_sku_when_publication_is_closed_returns_variation_paused_and_publication_closed(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication([make_variation(None, SKU)], status=PublicationStatus.CLOSED)
    ]
    EXPECTED = [
        make_publication(
            [make_variation(None, SKU, PAUSED_BY_STOCK)], status=PublicationStatus.CLOSED
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_pause_sku_when_publication_is_paused_without_reason_returns_reason_unchanged(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication([make_variation(None, SKU)], status=PublicationStatus.PAUSED)
    ]
    EXPECTED = [
        make_publication(
            [make_variation(None, SKU, PAUSED_BY_STOCK)], status=PublicationStatus.PAUSED
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_pause_sku_when_variation_is_already_paused_without_reason_returns_empty(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication([make_variation(None, SKU, PAUSED_WITHOUT_REASON)])
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == []


async def test_pause_sku_when_already_paused_by_stock_returns_empty(service, publications_port):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication(
            [make_variation(None, SKU, PAUSED_BY_STOCK)],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == []


async def test_pause_sku_when_only_some_publications_change_returns_only_the_changed_ones(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication([make_variation(555001, SKU), make_variation(555002, OTHER_SKU)]),
        make_publication(
            [make_variation(None, SKU, PAUSED_WITHOUT_REASON)],
            publication_id=OTHER_PUBLICATION_ID,
        ),
    ]
    EXPECTED = [
        make_publication(
            [make_variation(555001, SKU, PAUSED_BY_STOCK), make_variation(555002, OTHER_SKU)]
        )
    ]

    # 2. Act
    result = await service.pause_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


# --- reactivate_sku ------------------------------------------------------------------------


async def test_reactivate_sku_when_publication_is_paused_by_stock_returns_publication_active(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication(
            [make_variation(None, SKU, PAUSED_BY_STOCK)],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
        )
    ]
    EXPECTED = [make_publication([make_variation(None, SKU)])]

    # 2. Act
    result = await service.reactivate_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_reactivate_sku_when_another_sku_is_still_out_of_stock_returns_publication_active_with_that_variation_paused(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication(
            [
                make_variation(555001, SKU, PAUSED_BY_STOCK),
                make_variation(555002, OTHER_SKU, PAUSED_BY_STOCK),
            ],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
            publication_id=OTHER_PUBLICATION_ID,
        )
    ]
    EXPECTED = [
        make_publication(
            [make_variation(555001, SKU), make_variation(555002, OTHER_SKU, PAUSED_BY_STOCK)],
            publication_id=OTHER_PUBLICATION_ID,
        )
    ]

    # 2. Act
    result = await service.reactivate_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_reactivate_sku_when_publication_is_paused_without_reason_returns_only_variation_active(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication(
            [make_variation(None, SKU, PAUSED_BY_STOCK)], status=PublicationStatus.PAUSED
        )
    ]
    EXPECTED = [make_publication([make_variation(None, SKU)], status=PublicationStatus.PAUSED)]

    # 2. Act
    result = await service.reactivate_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_reactivate_sku_when_variation_is_paused_by_stock_in_active_publication_returns_variation_active(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication(
            [make_variation(555001, SKU, PAUSED_BY_STOCK), make_variation(555002, OTHER_SKU)]
        )
    ]
    EXPECTED = [make_publication([make_variation(555001, SKU), make_variation(555002, OTHER_SKU)])]

    # 2. Act
    result = await service.reactivate_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_reactivate_sku_when_variation_is_paused_without_reason_returns_empty(
    service, publications_port
):
    # 1. Arrange
    publications_port.find_by_sku.return_value = [
        make_publication(
            [
                make_variation(555001, SKU, PAUSED_WITHOUT_REASON),
                make_variation(555002, OTHER_SKU, PAUSED_BY_STOCK),
            ],
            status=PublicationStatus.PAUSED,
            paused_reason=PauseReason.OUT_OF_STOCK,
        )
    ]

    # 2. Act
    result = await service.reactivate_sku(SKU)

    # 3. Assert
    assert result == []


# --- find_listings -------------------------------------------------------------------------


def make_listing(
    publication_id: str,
    variation_id: int | None,
    status: PublicationStatus,
    label: str | None = None,
) -> Listing:
    return Listing(
        publication_id=publication_id,
        variation_id=variation_id,
        title="[TITLE]",
        variation_label=label,
        status=status,
    )


async def test_find_listings_when_variation_is_paused_in_an_active_publication_returns_the_variation_status(
    service, publications_port
):
    # 1. Arrange
    SKUS = [SKU, OTHER_SKU]
    publications_port.find_by_skus.return_value = [
        make_publication(
            [
                Variation(
                    marketplace_variation_id=555001,
                    sku=SKU,
                    label="[BLANCO / 42]",
                    status=VariationStatus.PAUSED,
                    paused_reason=PauseReason.OUT_OF_STOCK,
                ),
                Variation(
                    marketplace_variation_id=555002,
                    sku=OTHER_SKU,
                    label="[BLANCO / 43]",
                    status=VariationStatus.ACTIVE,
                    paused_reason=None,
                ),
            ],
            publication_id=OTHER_PUBLICATION_ID,
        )
    ]
    EXPECTED = {
        SKU: [
            make_listing(OTHER_PUBLICATION_ID, 555001, PublicationStatus.PAUSED, "[BLANCO / 42]")
        ],
        OTHER_SKU: [
            make_listing(OTHER_PUBLICATION_ID, 555002, PublicationStatus.ACTIVE, "[BLANCO / 43]")
        ],
    }

    # 2. Act
    result = await service.find_listings(SKUS)

    # 3. Assert
    assert result == EXPECTED


async def test_find_listings_when_publication_is_not_active_returns_the_publication_status(
    service, publications_port
):
    # 1. Arrange
    # 07-like: the marketplace paused the publication (no reason of ours) while its variation
    # stays active; and a closed one. Neither sells, whatever the variation says.
    SKUS = [SKU]
    publications_port.find_by_skus.return_value = [
        make_publication(
            [make_variation(None, SKU)],
            status=PublicationStatus.PAUSED,
            publication_id=OTHER_PUBLICATION_ID,
        ),
        make_publication([make_variation(None, SKU)], status=PublicationStatus.CLOSED),
    ]
    EXPECTED = {
        SKU: [
            make_listing(OTHER_PUBLICATION_ID, None, PublicationStatus.PAUSED),
            make_listing(PUBLICATION_ID, None, PublicationStatus.CLOSED),
        ]
    }

    # 2. Act
    result = await service.find_listings(SKUS)

    # 3. Assert
    assert result == EXPECTED


async def test_find_listings_when_sku_has_no_publications_returns_it_with_empty_list(
    service, publications_port
):
    # 1. Arrange
    SKUS = [SKU, OTHER_SKU]
    # The publication sells SKU and an untracked variation; OTHER_SKU is sold nowhere.
    publications_port.find_by_skus.return_value = [
        make_publication([make_variation(111, SKU), make_variation(222, None)])
    ]
    EXPECTED = {
        SKU: [make_listing(PUBLICATION_ID, 111, PublicationStatus.ACTIVE)],
        OTHER_SKU: [],
    }

    # 2. Act
    result = await service.find_listings(SKUS)

    # 3. Assert
    assert result == EXPECTED
