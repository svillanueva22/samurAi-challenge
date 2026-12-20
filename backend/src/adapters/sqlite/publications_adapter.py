import aiosqlite

from src.adapters.sqlite.database import read_transaction, transaction
from src.domain.models.publications import Publication, Variation
from src.domain.ports.publications_port import PublicationsPort
from src.shared.exceptions import NotFoundError
from src.shared.pagination import Page, last_page

_PUBLICATION_COLUMNS = "id, title, status, paused_reason"


class SqlitePublicationsAdapter(PublicationsPort):
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def create_publications(self, publications: list[Publication]) -> None:
        async with transaction(self._db):
            # SKU -> internal product id. A SKU that doesn't exist is a bug in the caller.
            skus = sorted({v.sku for p in publications for v in p.variations if v.sku})
            product_ids: dict[str, int] = {}
            if skus:
                placeholders = ", ".join("?" for _ in skus)
                cursor = await self._db.execute(
                    f"SELECT sku, id FROM products WHERE sku IN ({placeholders})", skus
                )
                product_ids = {row["sku"]: row["id"] for row in await cursor.fetchall()}
            for sku in skus:
                if sku not in product_ids:
                    raise NotFoundError(f"No existe el SKU {sku}")

            await self._db.executemany(
                "INSERT INTO publications (id, title, status, paused_reason) VALUES (?, ?, ?, ?)",
                [
                    (
                        p.id,
                        p.title,
                        p.status.value,
                        p.paused_reason.value if p.paused_reason else None,
                    )
                    for p in publications
                ],
            )
            await self._db.executemany(
                "INSERT INTO variations (publication_id, marketplace_variation_id, product_id,"
                " label, status, paused_reason) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        p.id,
                        v.marketplace_variation_id,
                        product_ids[v.sku] if v.sku else None,
                        v.label,
                        v.status.value,
                        v.paused_reason.value if v.paused_reason else None,
                    )
                    for p in publications
                    for v in p.variations
                ],
            )

    async def find_by_sku(self, sku: str) -> list[Publication]:
        return await self.find_by_skus([sku])

    async def find_by_skus(self, skus: list[str]) -> list[Publication]:
        if not skus:
            return []
        placeholders = ", ".join("?" for _ in skus)
        # A single snapshot: publications and their variations must be consistent.
        async with read_transaction(self._db):
            cursor = await self._db.execute(
                f"SELECT {_PUBLICATION_COLUMNS} FROM publications WHERE id IN ("
                "   SELECT v.publication_id FROM variations v"
                f"   JOIN products p ON p.id = v.product_id WHERE p.sku IN ({placeholders})"
                ") ORDER BY id",
                skus,
            )
            rows = await cursor.fetchall()
            variations_by_publication = await self._find_variations([row["id"] for row in rows])
        return [_to_publication(row, variations_by_publication[row["id"]]) for row in rows]

    async def update_statuses(self, publications: list[Publication]) -> None:
        async with transaction(self._db):
            for publication in publications:
                cursor = await self._db.execute(
                    "UPDATE publications SET status = ?, paused_reason = ? WHERE id = ?",
                    (
                        publication.status.value,
                        publication.paused_reason.value if publication.paused_reason else None,
                        publication.id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise NotFoundError(f"No existe la publicación {publication.id}")

                for variation in publication.variations:
                    # IS: the synthetic variation has a NULL marketplace_variation_id.
                    cursor = await self._db.execute(
                        "UPDATE variations SET status = ?, paused_reason = ?"
                        " WHERE publication_id = ? AND marketplace_variation_id IS ?",
                        (
                            variation.status.value,
                            variation.paused_reason.value if variation.paused_reason else None,
                            publication.id,
                            variation.marketplace_variation_id,
                        ),
                    )
                    if cursor.rowcount == 0:
                        raise NotFoundError(
                            f"No existe la variación {variation.marketplace_variation_id}"
                            f" de la publicación {publication.id}"
                        )

    async def list_publications(self, page: int, page_size: int) -> Page[Publication]:
        # A single snapshot: the total and the page must be consistent with each other.
        async with read_transaction(self._db):
            cursor = await self._db.execute("SELECT COUNT(*) FROM publications")
            total = (await cursor.fetchone())[0]

            # Clamp: an out-of-range page returns the last one.
            effective_page = min(page, last_page(total, page_size))

            cursor = await self._db.execute(
                f"SELECT {_PUBLICATION_COLUMNS} FROM publications ORDER BY id LIMIT ? OFFSET ?",
                (page_size, (effective_page - 1) * page_size),
            )
            rows = await cursor.fetchall()
            variations_by_publication = await self._find_variations([row["id"] for row in rows])

        return Page[Publication](
            items=[_to_publication(row, variations_by_publication[row["id"]]) for row in rows],
            total=total,
            page=effective_page,
            page_size=page_size,
        )

    async def _find_variations(self, publication_ids: list[str]) -> dict[str, list[Variation]]:
        if not publication_ids:
            return {}
        placeholders = ", ".join("?" for _ in publication_ids)
        cursor = await self._db.execute(
            "SELECT v.publication_id, v.marketplace_variation_id, p.sku, v.label, v.status,"
            " v.paused_reason"
            " FROM variations v LEFT JOIN products p ON p.id = v.product_id"
            f" WHERE v.publication_id IN ({placeholders}) ORDER BY v.id",
            publication_ids,
        )
        variations: dict[str, list[Variation]] = {}
        for row in await cursor.fetchall():
            variations.setdefault(row["publication_id"], []).append(
                Variation(
                    marketplace_variation_id=row["marketplace_variation_id"],
                    sku=row["sku"],
                    label=row["label"],
                    status=row["status"],
                    paused_reason=row["paused_reason"],
                )
            )
        return variations


def _to_publication(row: aiosqlite.Row, variations: list[Variation]) -> Publication:
    return Publication(
        id=row["id"],
        title=row["title"],
        status=row["status"],
        paused_reason=row["paused_reason"],
        variations=variations,
    )
