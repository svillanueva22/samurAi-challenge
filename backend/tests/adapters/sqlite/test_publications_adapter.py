import pytest

from src.adapters.sqlite.publications_adapter import SqlitePublicationsAdapter
from src.domain.models.publications import (
    PauseReason,
    Publication,
    PublicationStatus,
    Variation,
    VariationStatus,
)
from src.shared.exceptions import NotFoundError
from src.shared.pagination import Page
from tests.adapters.sqlite.conftest import count_rows_where

PUBLICATIONS_TABLE = "publications"
VARIATIONS_TABLE = "variations"
PAGE_SIZE = 2

# Product ids in initial-test-data.sql (variations reference products by id).
GOR_001_ID = 2
REM_NEG_L_ID = 3
REM_NEG_M_ID = 4
ZAP_42_ID = 5
ZAP_43_ID = 6

ACTIVE = VariationStatus.ACTIVE
PAUSED = VariationStatus.PAUSED
OUT_OF_STOCK = PauseReason.OUT_OF_STOCK


def _variation(
    marketplace_variation_id: int | None,
    sku: str | None,
    status: VariationStatus = ACTIVE,
    paused_reason: PauseReason | None = None,
    *,
    label: str | None = None,
) -> Variation:
    return Variation(
        marketplace_variation_id=marketplace_variation_id,
        sku=sku,
        label=label,
        status=status,
        paused_reason=paused_reason,
    )


def _publication(
    id: str,
    title: str,
    status: PublicationStatus,
    paused_reason: PauseReason | None,
    variations: list[Variation],
) -> Publication:
    return Publication(
        id=id, title=title, status=status, paused_reason=paused_reason, variations=variations
    )


# Mirror of initial-test-data.sql, ordered by id.
DATASET = {
    "MLA1100000001": _publication(
        "MLA1100000001",
        "[REMERA]",
        PublicationStatus.ACTIVE,
        None,
        [
            _variation(111001, "REM-NEG-M", label="[NEGRO / M]"),
            _variation(111002, "REM-NEG-L", label="[NEGRO / L]"),
        ],
    ),
    "MLA1100000002": _publication(
        "MLA1100000002",
        "[REMERA_ENVIO_GRATIS]",
        PublicationStatus.ACTIVE,
        None,
        [_variation(None, "REM-NEG-M")],
    ),
    "MLA1100000004": _publication(
        "MLA1100000004",
        "[GORRA]",
        PublicationStatus.ACTIVE,
        None,
        [_variation(None, "GOR-001")],
    ),
    "MLA1100000005": _publication(
        "MLA1100000005",
        "[ZAPATILLA]",
        PublicationStatus.ACTIVE,
        None,
        [
            _variation(555001, "ZAP-42", PAUSED, OUT_OF_STOCK, label="[BLANCO / 42]"),
            _variation(555002, "ZAP-43", label="[BLANCO / 43]"),
        ],
    ),
    "MLA1100000006": _publication(
        "MLA1100000006",
        "[ZAPATILLA_TIPO_B]",
        PublicationStatus.PAUSED,
        OUT_OF_STOCK,
        [_variation(None, "ZAP-42", PAUSED, OUT_OF_STOCK)],
    ),
    "MLA1100000007": _publication(
        "MLA1100000007",
        "[BOTIN]",
        PublicationStatus.PAUSED,
        None,
        [_variation(None, "BOT-500")],
    ),
    "MLA1100000008": _publication(
        "MLA1100000008",
        "[LLAVERO]",
        PublicationStatus.ACTIVE,
        None,
        [_variation(None, None)],
    ),
}


def _page(ids: list[str], page: int) -> Page[Publication]:
    return Page[Publication](
        items=[DATASET[id] for id in ids], total=len(DATASET), page=page, page_size=PAGE_SIZE
    )


@pytest.fixture
def adapter(connection) -> SqlitePublicationsAdapter:
    return SqlitePublicationsAdapter(connection)


# --- create_publications -------------------------------------------------------


async def test_create_publications_when_publications_are_new_stores_them_with_their_variations(
    adapter, db
):
    # 1. Arrange
    PUBLICATIONS = [
        _publication(
            "MLA1999999991",
            "[NEW_PUBLICATION]",
            PublicationStatus.PAUSED,
            OUT_OF_STOCK,
            [
                _variation(901001, "REM-NEG-L", label="[NEW_LABEL]"),
                _variation(901002, "GOR-001", PAUSED, OUT_OF_STOCK),
            ],
        ),
        # Without variations in the marketplace: the synthetic variation has a NULL id.
        _publication(
            "MLA1999999992",
            "[NEW_PUBLICATION_WITHOUT_VARIATIONS]",
            PublicationStatus.ACTIVE,
            None,
            [_variation(None, "GOR-001")],
        ),
        _publication(
            "MLA1999999993",
            "[NEW_PUBLICATION_WITHOUT_SKU]",
            PublicationStatus.ACTIVE,
            None,
            [_variation(None, None)],
        ),
    ]

    # 2. Act
    await adapter.create_publications(PUBLICATIONS)

    # 3. Assert
    assert count_rows_where(db, PUBLICATIONS_TABLE, "id LIKE 'MLA19999999%'") == 3
    assert (
        count_rows_where(
            db,
            PUBLICATIONS_TABLE,
            "id = ? AND title = ? AND status = ? AND paused_reason = ?",
            ("MLA1999999991", "[NEW_PUBLICATION]", "paused", "out_of_stock"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            PUBLICATIONS_TABLE,
            "id = ? AND title = ? AND status = ? AND paused_reason IS NULL",
            ("MLA1999999992", "[NEW_PUBLICATION_WITHOUT_VARIATIONS]", "active"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            PUBLICATIONS_TABLE,
            "id = ? AND title = ? AND status = ? AND paused_reason IS NULL",
            ("MLA1999999993", "[NEW_PUBLICATION_WITHOUT_SKU]", "active"),
        )
        == 1
    )
    assert count_rows_where(db, VARIATIONS_TABLE, "publication_id LIKE 'MLA19999999%'") == 4
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id = ? AND product_id = ? AND label = ?"
            " AND status = ? AND paused_reason IS NULL",
            ("MLA1999999991", 901001, REM_NEG_L_ID, "[NEW_LABEL]", "active"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id = ? AND product_id = ?"
            " AND label IS NULL AND status = ? AND paused_reason = ?",
            ("MLA1999999991", 901002, GOR_001_ID, "paused", "out_of_stock"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id IS NULL AND product_id = ?"
            " AND label IS NULL AND status = ? AND paused_reason IS NULL",
            ("MLA1999999992", GOR_001_ID, "active"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id IS NULL AND product_id IS NULL"
            " AND label IS NULL AND status = ? AND paused_reason IS NULL",
            ("MLA1999999993", "active"),
        )
        == 1
    )


async def test_create_publications_when_a_sku_does_not_exist_raises_not_found_error_and_writes_nothing(
    adapter, db
):
    # 1. Arrange
    PUBLICATIONS = [
        _publication(
            "MLA1999999991",
            "[NEW_PUBLICATION]",
            PublicationStatus.ACTIVE,
            None,
            [_variation(901001, "REM-NEG-L")],
        ),
        _publication(
            "MLA1999999992",
            "[NEW_PUBLICATION_WITH_MISSING_SKU]",
            PublicationStatus.ACTIVE,
            None,
            [_variation(None, "[MISSING_SKU]")],
        ),
    ]

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.create_publications(PUBLICATIONS)

    assert count_rows_where(db, PUBLICATIONS_TABLE, "id LIKE 'MLA19999999%'") == 0
    assert count_rows_where(db, VARIATIONS_TABLE, "publication_id LIKE 'MLA19999999%'") == 0


# --- find_by_sku -----------------------------------------------------------------


async def test_find_by_sku_when_sku_is_shared_returns_publications_with_all_their_variations(
    adapter,
):
    # 1. Arrange
    SKU = "REM-NEG-M"
    # 01 also includes its REM-NEG-L variation.
    EXPECTED = [DATASET["MLA1100000001"], DATASET["MLA1100000002"]]

    # 2. Act
    result = await adapter.find_by_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_find_by_sku_when_sku_is_paused_returns_publications_with_their_statuses(adapter):
    # 1. Arrange
    SKU = "ZAP-42"
    # 05 also includes its active ZAP-43 variation.
    EXPECTED = [DATASET["MLA1100000005"], DATASET["MLA1100000006"]]

    # 2. Act
    result = await adapter.find_by_sku(SKU)

    # 3. Assert
    assert result == EXPECTED


async def test_find_by_sku_when_sku_has_no_publications_returns_empty_list(adapter):
    # 1. Arrange
    UNKNOWN_SKU = "[UNKNOWN_SKU]"

    # 2. Act
    result = await adapter.find_by_sku(UNKNOWN_SKU)

    # 3. Assert
    assert result == []


# --- find_by_skus ----------------------------------------------------------------


async def test_find_by_skus_when_skus_share_publications_returns_each_publication_once_by_id(
    adapter,
):
    # 1. Arrange
    # 01 sells both REM-NEG-M and REM-NEG-L and 02 shares REM-NEG-M with 01; 06 shares ZAP-42
    # with 05. Each publication comes once, with all its variations.
    SKUS = ["ZAP-42", "REM-NEG-L", "REM-NEG-M"]
    EXPECTED = [
        DATASET["MLA1100000001"],
        DATASET["MLA1100000002"],
        DATASET["MLA1100000005"],
        DATASET["MLA1100000006"],
    ]

    # 2. Act
    result = await adapter.find_by_skus(SKUS)

    # 3. Assert
    assert result == EXPECTED


async def test_find_by_skus_when_no_sku_has_publications_returns_empty_list(adapter):
    # 1. Arrange
    # ACC-001 exists but no publication sells it.
    SKUS = ["ACC-001", "[UNKNOWN_SKU]"]

    # 2. Act
    result = await adapter.find_by_skus(SKUS)

    # 3. Assert
    assert result == []


async def test_find_by_skus_when_no_skus_are_given_returns_empty_list(adapter):
    # 1. Arrange
    SKUS: list[str] = []

    # 2. Act
    result = await adapter.find_by_skus(SKUS)

    # 3. Assert
    assert result == []


# --- update_statuses ---------------------------------------------------------------


async def test_update_statuses_when_publications_exist_updates_them_and_their_variations(
    adapter, db
):
    # 1. Arrange
    PUBLICATIONS = [
        # 05: all its variations paused, so the publication pauses too.
        _publication(
            "MLA1100000005",
            "[ZAPATILLA]",
            PublicationStatus.PAUSED,
            OUT_OF_STOCK,
            [
                _variation(555001, "ZAP-42", PAUSED, OUT_OF_STOCK),
                _variation(555002, "ZAP-43", PAUSED, OUT_OF_STOCK),
            ],
        ),
        # 06: reactivated, including its synthetic variation.
        _publication(
            "MLA1100000006",
            "[ZAPATILLA_TIPO_B]",
            PublicationStatus.ACTIVE,
            None,
            [_variation(None, "ZAP-42", ACTIVE, None)],
        ),
    ]

    # 2. Act
    await adapter.update_statuses(PUBLICATIONS)

    # 3. Assert
    assert (
        count_rows_where(
            db,
            PUBLICATIONS_TABLE,
            "id = ? AND title = ? AND status = ? AND paused_reason = ?",
            ("MLA1100000005", "[ZAPATILLA]", "paused", "out_of_stock"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            PUBLICATIONS_TABLE,
            "id = ? AND title = ? AND status = ? AND paused_reason IS NULL",
            ("MLA1100000006", "[ZAPATILLA_TIPO_B]", "active"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id = ? AND product_id = ? AND status = ?"
            " AND paused_reason = ?",
            ("MLA1100000005", 555002, ZAP_43_ID, "paused", "out_of_stock"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id = ? AND product_id = ? AND status = ?"
            " AND paused_reason = ?",
            ("MLA1100000005", 555001, ZAP_42_ID, "paused", "out_of_stock"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id IS NULL AND product_id = ? AND status = ?"
            " AND paused_reason IS NULL",
            ("MLA1100000006", ZAP_42_ID, "active"),
        )
        == 1
    )
    # Nothing else changed: 04 stays active, and so does the synthetic variation of 02.
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id IS NULL AND status = ?",
            ("MLA1100000004", "active"),
        )
        == 1
    )


async def test_update_statuses_when_a_publication_does_not_exist_raises_not_found_error_and_writes_nothing(
    adapter, db
):
    # 1. Arrange
    PUBLICATIONS = [
        _publication(
            "MLA1100000004",
            "[GORRA]",
            PublicationStatus.PAUSED,
            OUT_OF_STOCK,
            [_variation(None, "GOR-001", PAUSED, OUT_OF_STOCK)],
        ),
        _publication(
            "MLA1999999999",
            "[MISSING_PUBLICATION]",
            PublicationStatus.PAUSED,
            OUT_OF_STOCK,
            [_variation(None, "GOR-001", PAUSED, OUT_OF_STOCK)],
        ),
    ]

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.update_statuses(PUBLICATIONS)

    # The valid one, processed first, was rolled back.
    assert (
        count_rows_where(
            db,
            PUBLICATIONS_TABLE,
            "id = ? AND status = ? AND paused_reason IS NULL",
            ("MLA1100000004", "active"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id IS NULL AND status = ?"
            " AND paused_reason IS NULL",
            ("MLA1100000004", "active"),
        )
        == 1
    )


async def test_update_statuses_when_a_variation_does_not_exist_raises_not_found_error_and_writes_nothing(
    adapter, db
):
    # 1. Arrange
    PUBLICATIONS = [
        _publication(
            "MLA1100000001",
            "[REMERA]",
            PublicationStatus.PAUSED,
            OUT_OF_STOCK,
            [
                _variation(111001, "REM-NEG-M", PAUSED, OUT_OF_STOCK),
                _variation(999999, "REM-NEG-L", PAUSED, OUT_OF_STOCK),
            ],
        ),
    ]

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.update_statuses(PUBLICATIONS)

    assert (
        count_rows_where(
            db,
            PUBLICATIONS_TABLE,
            "id = ? AND status = ? AND paused_reason IS NULL",
            ("MLA1100000001", "active"),
        )
        == 1
    )
    assert (
        count_rows_where(
            db,
            VARIATIONS_TABLE,
            "publication_id = ? AND marketplace_variation_id = ? AND status = ? AND paused_reason IS NULL",
            ("MLA1100000001", 111001, "active"),
        )
        == 1
    )


# --- list_publications: pagination scenarios 1-4 ---------------------------------------
# Scenarios 5-8 (with filters) don't apply: list_publications has no filters.


async def test_list_publications_when_there_are_no_publications_returns_empty_page(
    empty_connection,
):
    # 1. Arrange
    adapter = SqlitePublicationsAdapter(empty_connection)
    EXPECTED = Page[Publication](items=[], total=0, page=1, page_size=PAGE_SIZE)

    # 2. Act
    result = await adapter.list_publications(1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_publications_when_first_page_returns_first_publications_by_id(adapter):
    # 1. Arrange
    EXPECTED = _page(["MLA1100000001", "MLA1100000002"], page=1)

    # 2. Act
    result = await adapter.list_publications(1, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_publications_when_second_page_returns_next_publications(adapter):
    # 1. Arrange
    EXPECTED = _page(["MLA1100000004", "MLA1100000005"], page=2)

    # 2. Act
    result = await adapter.list_publications(2, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED


async def test_list_publications_when_page_is_out_of_range_returns_last_page(adapter):
    # 1. Arrange
    OUT_OF_RANGE_PAGE = 99
    EXPECTED = _page(["MLA1100000008"], page=4)

    # 2. Act
    result = await adapter.list_publications(OUT_OF_RANGE_PAGE, PAGE_SIZE)

    # 3. Assert
    assert result == EXPECTED
