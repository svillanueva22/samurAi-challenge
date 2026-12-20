import sqlite3

import aiosqlite

from src.adapters.sqlite.database import (
    from_db_datetime,
    read_transaction,
    to_db_datetime,
    transaction,
)
from src.domain.models.stock import MovementKind, Product, StockMovement
from src.domain.ports.stock_port import StockPort
from src.shared.exceptions import ConflictError, NotFoundError
from src.shared.pagination import Page, last_page

_PRODUCT_COLUMNS = "sku, stock, counted_at"


class SqliteStockAdapter(StockPort):
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def create_products(self, products: list[Product]) -> None:
        async with transaction(self._db):
            await self._db.executemany(
                "INSERT INTO products (sku, stock, counted_at) VALUES (?, ?, ?)",
                [(p.sku, p.stock, to_db_datetime(p.counted_at)) for p in products],
            )

    async def find_products(self, skus: list[str]) -> dict[str, Product]:
        if not skus:
            return {}
        placeholders = ", ".join("?" for _ in skus)
        cursor = await self._db.execute(
            f"SELECT {_PRODUCT_COLUMNS} FROM products WHERE sku IN ({placeholders})", skus
        )
        return {row["sku"]: _to_product(row) for row in await cursor.fetchall()}

    async def list_products(self, page: int, page_size: int) -> Page[Product]:
        # A single snapshot: the total and the page must be consistent with each other.
        async with read_transaction(self._db):
            cursor = await self._db.execute("SELECT COUNT(*) FROM products")
            total = (await cursor.fetchone())[0]

            # Clamp: an out-of-range page returns the last one.
            effective_page = min(page, last_page(total, page_size))

            cursor = await self._db.execute(
                f"SELECT {_PRODUCT_COLUMNS} FROM products ORDER BY stock, sku LIMIT ? OFFSET ?",
                (page_size, (effective_page - 1) * page_size),
            )
            rows = await cursor.fetchall()

        return Page[Product](
            items=[_to_product(row) for row in rows],
            total=total,
            page=effective_page,
            page_size=page_size,
        )

    async def get_product(self, sku: str) -> Product:
        cursor = await self._db.execute(
            f"SELECT {_PRODUCT_COLUMNS} FROM products WHERE sku = ?", (sku,)
        )
        row = await cursor.fetchone()
        if row is None:
            raise NotFoundError(f"No existe el SKU {sku}")
        return _to_product(row)

    async def find_movements(self, order_id: int) -> list[StockMovement]:
        cursor = await self._db.execute(
            "SELECT m.order_id, p.sku, m.kind, m.quantity, m.created_at FROM stock_movements m"
            " JOIN products p ON p.id = m.product_id WHERE m.order_id = ? ORDER BY m.id",
            (order_id,),
        )
        return [
            StockMovement(
                order_id=row["order_id"],
                sku=row["sku"],
                kind=row["kind"],
                quantity=row["quantity"],
                created_at=from_db_datetime(row["created_at"]),
            )
            for row in await cursor.fetchall()
        ]

    async def record_movements(
        self, movements: list[StockMovement], expected_stock: dict[str, int]
    ) -> list[Product]:
        # Net delta per SKU: a sale subtracts and a return adds.
        deltas: dict[str, int] = {}
        for movement in movements:
            if movement.sku not in expected_stock:
                raise ValueError(f"Falta el stock esperado del SKU {movement.sku}")
            sign = -1 if movement.kind == MovementKind.SALE else 1
            deltas[movement.sku] = deltas.get(movement.sku, 0) + sign * movement.quantity

        # Any exception rolls back the whole transaction: nothing is written on a conflict.
        async with transaction(self._db):
            # SKU -> internal id. A SKU that doesn't exist is a bug in the caller.
            sorted_skus = sorted(deltas)
            placeholders = ", ".join("?" for _ in sorted_skus)
            cursor = await self._db.execute(
                f"SELECT sku, id FROM products WHERE sku IN ({placeholders})", sorted_skus
            )
            product_ids = {row["sku"]: row["id"] for row in await cursor.fetchall()}
            for sku in sorted_skus:
                if sku not in product_ids:
                    raise NotFoundError(f"No existe el SKU {sku}")

            for sku in sorted_skus:
                # Optimistic concurrency control: only applies if the stock is still the one read.
                cursor = await self._db.execute(
                    "UPDATE products SET stock = stock + ? WHERE id = ? AND stock = ?",
                    (deltas[sku], product_ids[sku], expected_stock[sku]),
                )
                if cursor.rowcount == 0:
                    raise ConflictError(f"El stock del SKU {sku} cambió desde que se leyó")

            try:
                await self._db.executemany(
                    "INSERT INTO stock_movements (order_id, product_id, kind, quantity, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            m.order_id,
                            product_ids[m.sku],
                            m.kind.value,
                            m.quantity,
                            to_db_datetime(m.created_at),
                        )
                        for m in movements
                    ],
                )
            except sqlite3.IntegrityError as error:
                # A concurrent writer recorded the same movement first. Other violations
                # (CHECK, FOREIGN KEY) are integrity bugs and propagate as they are.
                if error.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
                    raise ConflictError("El movimiento de stock ya estaba registrado") from error
                raise

            cursor = await self._db.execute(
                f"SELECT {_PRODUCT_COLUMNS} FROM products WHERE sku IN ({placeholders})"
                " ORDER BY sku",
                sorted_skus,
            )
            return [_to_product(row) for row in await cursor.fetchall()]


def _to_product(row: aiosqlite.Row) -> Product:
    return Product(
        sku=row["sku"], stock=row["stock"], counted_at=from_db_datetime(row["counted_at"])
    )
