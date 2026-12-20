from decimal import Decimal
from typing import Any

import aiosqlite

from src.adapters.sqlite.database import (
    from_db_datetime,
    read_transaction,
    to_db_datetime,
    transaction,
)
from src.domain.models.orders import (
    Order,
    OrderFilters,
    OrderItem,
    OrderStockStatus,
    UpsertResult,
)
from src.domain.ports.orders_port import OrdersPort
from src.shared.exceptions import NotFoundError
from src.shared.pagination import Page, last_page

_ORDER_COLUMNS = (
    "id, status, date_created, date_closed, last_updated,"
    " total_amount, currency_id, shipping_id, logistic_type, stock_status"
)


class SqliteOrdersAdapter(OrdersPort):
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def upsert(self, order: Order) -> UpsertResult:
        last_updated = to_db_datetime(order.last_updated)
        values = (
            order.status.value,
            to_db_datetime(order.date_created),
            to_db_datetime(order.date_closed) if order.date_closed else None,
            last_updated,
            str(order.total_amount),
            order.currency_id,
            order.shipping_id,
            order.logistic_type.value if order.logistic_type else None,
            order.id,
        )

        # BEGIN IMMEDIATE: reading the stored version and writing are atomic, so two
        # upserts of the same order don't clobber each other.
        async with transaction(self._db):
            cursor = await self._db.execute(
                "SELECT last_updated FROM orders WHERE id = ?", (order.id,)
            )
            stored = await cursor.fetchone()

            # Dates use a fixed UTC format: comparing text is equivalent to comparing dates.
            if stored is not None and stored["last_updated"] >= last_updated:
                return UpsertResult.SKIPPED

            if stored is None:
                await self._db.execute(
                    "INSERT INTO orders (status, date_created, date_closed, last_updated,"
                    " total_amount, currency_id, shipping_id, logistic_type, id)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    values,
                )
                result = UpsertResult.CREATED
            else:
                await self._db.execute(
                    "UPDATE orders SET status = ?, date_created = ?, date_closed = ?,"
                    " last_updated = ?, total_amount = ?, currency_id = ?, shipping_id = ?,"
                    " logistic_type = ? WHERE id = ?",
                    values,
                )
                result = UpsertResult.UPDATED

            await self._db.execute("DELETE FROM order_items WHERE order_id = ?", (order.id,))
            await self._db.executemany(
                "INSERT INTO order_items (order_id, position, item_id, variation_id, sku,"
                " title, quantity, unit_price) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        order.id,
                        position,
                        item.item_id,
                        item.variation_id,
                        item.sku,
                        item.title,
                        item.quantity,
                        str(item.unit_price),
                    )
                    for position, item in enumerate(order.items)
                ],
            )
            return result

    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]:
        conditions: list[str] = []
        params: list[Any] = []
        if filters.status is not None:
            conditions.append("status = ?")
            params.append(filters.status.value)
        if filters.logistic_type is not None:
            conditions.append("logistic_type = ?")
            params.append(filters.logistic_type.value)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        # A single snapshot: the total and the page must be consistent with each other.
        async with read_transaction(self._db):
            cursor = await self._db.execute(f"SELECT COUNT(*) FROM orders {where}", params)
            total = (await cursor.fetchone())[0]

            # Clamp: an out-of-range page returns the last one.
            effective_page = min(page, last_page(total, page_size))

            cursor = await self._db.execute(
                f"SELECT {_ORDER_COLUMNS} FROM orders {where}"
                " ORDER BY date_created DESC, id DESC LIMIT ? OFFSET ?",
                [*params, page_size, (effective_page - 1) * page_size],
            )
            order_rows = await cursor.fetchall()
            items_by_order = await self._find_items([row["id"] for row in order_rows])

        return Page[Order](
            items=[_to_order(row, items_by_order.get(row["id"], [])) for row in order_rows],
            total=total,
            page=effective_page,
            page_size=page_size,
        )

    async def set_stock_status(self, order_id: int, stock_status: OrderStockStatus) -> None:
        async with transaction(self._db):
            cursor = await self._db.execute(
                "UPDATE orders SET stock_status = ? WHERE id = ?",
                (stock_status.value, order_id),
            )
            if cursor.rowcount == 0:
                raise NotFoundError(f"No existe la orden {order_id}")

    async def _find_items(self, order_ids: list[int]) -> dict[int, list[OrderItem]]:
        if not order_ids:
            return {}
        placeholders = ", ".join("?" for _ in order_ids)
        cursor = await self._db.execute(
            "SELECT order_id, item_id, variation_id, sku, title, quantity, unit_price"
            f" FROM order_items WHERE order_id IN ({placeholders})"
            " ORDER BY order_id, position",
            order_ids,
        )
        items: dict[int, list[OrderItem]] = {}
        for row in await cursor.fetchall():
            items.setdefault(row["order_id"], []).append(
                OrderItem(
                    item_id=row["item_id"],
                    variation_id=row["variation_id"],
                    sku=row["sku"],
                    title=row["title"],
                    quantity=row["quantity"],
                    unit_price=Decimal(row["unit_price"]),
                )
            )
        return items


def _to_order(row: aiosqlite.Row, items: list[OrderItem]) -> Order:
    return Order(
        id=row["id"],
        status=row["status"],
        date_created=from_db_datetime(row["date_created"]),
        date_closed=from_db_datetime(row["date_closed"]) if row["date_closed"] else None,
        last_updated=from_db_datetime(row["last_updated"]),
        total_amount=Decimal(row["total_amount"]),
        currency_id=row["currency_id"],
        shipping_id=row["shipping_id"],
        logistic_type=row["logistic_type"],
        items=items,
        stock_status=row["stock_status"],
    )
