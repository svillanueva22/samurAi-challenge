from datetime import date, datetime
from decimal import Decimal
from typing import Any

import aiosqlite

from src.adapters.sqlite.database import (
    from_db_date,
    from_db_datetime,
    read_transaction,
    to_db_date,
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
from src.shared.exceptions import ConflictError, NotFoundError
from src.shared.pagination import Page, last_page

_ORDER_COLUMNS = (
    "id, status, date_created, date_closed, last_updated,"
    " total_amount, currency_id, shipping_id, logistic_type, stock_status,"
    " required_dispatch_date, dispatched_at, dispatch_removed_at"
)

# Queue membership. It must be textually identical to the WHERE of idx_orders_dispatch_queue
# (schema.sql): SQLite only uses a partial index when the query's WHERE contains its terms.
_DISPATCH_QUEUE_CONDITION = (
    "status = 'paid' AND required_dispatch_date IS NOT NULL"
    " AND dispatched_at IS NULL AND dispatch_removed_at IS NULL"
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

    async def find_orders(self, order_ids: list[int]) -> dict[int, Order]:
        if not order_ids:
            return {}
        placeholders = ", ".join("?" for _ in order_ids)
        # One snapshot: each row and its items must belong to the same version.
        async with read_transaction(self._db):
            cursor = await self._db.execute(
                f"SELECT {_ORDER_COLUMNS} FROM orders WHERE id IN ({placeholders})", order_ids
            )
            rows = await cursor.fetchall()
            items_by_order = await self._find_items([row["id"] for row in rows])
        return {row["id"]: _to_order(row, items_by_order.get(row["id"], [])) for row in rows}

    async def get_order(self, order_id: int) -> Order:
        # One snapshot: the row and its items must belong to the same version.
        async with read_transaction(self._db):
            cursor = await self._db.execute(
                f"SELECT {_ORDER_COLUMNS} FROM orders WHERE id = ?", (order_id,)
            )
            row = await cursor.fetchone()
            if row is None:
                raise NotFoundError(f"No existe la orden {order_id}")
            items_by_order = await self._find_items([order_id])
        return _to_order(row, items_by_order.get(order_id, []))

    async def set_sync_effects(
        self, order_id: int, stock_status: OrderStockStatus, required_dispatch_date: date | None
    ) -> None:
        # COALESCE: the date is written only if the column is NULL, so it's never recalculated.
        async with transaction(self._db):
            cursor = await self._db.execute(
                "UPDATE orders SET stock_status = ?,"
                " required_dispatch_date = COALESCE(required_dispatch_date, ?) WHERE id = ?",
                (
                    stock_status.value,
                    to_db_date(required_dispatch_date)
                    if required_dispatch_date is not None
                    else None,
                    order_id,
                ),
            )
            if cursor.rowcount == 0:
                raise NotFoundError(f"No existe la orden {order_id}")

    async def next_dispatch(self) -> Order | None:
        # INDEXED BY: the database is recreated on every startup and never gets ANALYZE, so
        # without statistics the planner prefers idx_orders_status and sorts (O(n log n)).
        # Forcing the partial index reads the first entry already in order (O(log n)).
        async with read_transaction(self._db):
            cursor = await self._db.execute(
                f"SELECT {_ORDER_COLUMNS} FROM orders INDEXED BY idx_orders_dispatch_queue"
                f" WHERE {_DISPATCH_QUEUE_CONDITION}"
                " ORDER BY required_dispatch_date, date_closed, id LIMIT 1"
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            items_by_order = await self._find_items([row["id"]])
        return _to_order(row, items_by_order.get(row["id"], []))

    async def list_dispatch_queue(self, page: int, page_size: int) -> Page[Order]:
        # INDEXED BY, as in next_dispatch: the partial index already holds the queue in order,
        # so both the count and the page walk it without a separate sort.
        async with read_transaction(self._db):
            cursor = await self._db.execute(
                "SELECT COUNT(*) FROM orders INDEXED BY idx_orders_dispatch_queue"
                f" WHERE {_DISPATCH_QUEUE_CONDITION}"
            )
            total = (await cursor.fetchone())[0]

            # Clamp: an out-of-range page returns the last one.
            effective_page = min(page, last_page(total, page_size))

            cursor = await self._db.execute(
                f"SELECT {_ORDER_COLUMNS} FROM orders INDEXED BY idx_orders_dispatch_queue"
                f" WHERE {_DISPATCH_QUEUE_CONDITION}"
                " ORDER BY required_dispatch_date, date_closed, id LIMIT ? OFFSET ?",
                (page_size, (effective_page - 1) * page_size),
            )
            order_rows = await cursor.fetchall()
            items_by_order = await self._find_items([row["id"] for row in order_rows])

        return Page[Order](
            items=[_to_order(row, items_by_order.get(row["id"], [])) for row in order_rows],
            total=total,
            page=effective_page,
            page_size=page_size,
        )

    async def mark_dispatched(self, order_id: int, now: datetime) -> None:
        await self._leave_queue("dispatched_at", order_id, now)

    async def remove_from_dispatch(self, order_id: int, now: datetime) -> None:
        await self._leave_queue("dispatch_removed_at", order_id, now)

    async def _leave_queue(self, column: str, order_id: int, now: datetime) -> None:
        # The conditional UPDATE is concurrency control, not a business decision: if the row
        # left the queue between the service's read and this write, nothing is written.
        async with transaction(self._db):
            cursor = await self._db.execute(
                f"UPDATE orders SET {column} = ? WHERE id = ? AND {_DISPATCH_QUEUE_CONDITION}",
                (to_db_datetime(now), order_id),
            )
            if cursor.rowcount > 0:
                return
            cursor = await self._db.execute("SELECT 1 FROM orders WHERE id = ?", (order_id,))
            if await cursor.fetchone() is None:
                raise NotFoundError(f"No existe la orden {order_id}")
            raise ConflictError(f"La orden {order_id} ya no está en la cola de despacho")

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
        required_dispatch_date=(
            from_db_date(row["required_dispatch_date"]) if row["required_dispatch_date"] else None
        ),
        dispatched_at=from_db_datetime(row["dispatched_at"]) if row["dispatched_at"] else None,
        dispatch_removed_at=(
            from_db_datetime(row["dispatch_removed_at"]) if row["dispatch_removed_at"] else None
        ),
    )
