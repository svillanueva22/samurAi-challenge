import json
from datetime import datetime

import aiosqlite

from src.adapters.sqlite.database import (
    from_db_datetime,
    read_transaction,
    to_db_datetime,
    transaction,
)
from src.domain.models.alerts import Alert, AlertFilters, AlertType, StockShortage
from src.domain.ports.alerts_port import AlertsPort
from src.shared.pagination import Page, last_page

_ALERT_COLUMNS = "id, order_id, type, info, created_at, resolved_at"


class SqliteAlertsAdapter(AlertsPort):
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def create(
        self, order_id: int, alert_type: AlertType, info: list[StockShortage], now: datetime
    ) -> Alert:
        async with transaction(self._db):
            # On conflict the existing alert stays untouched, and it is the one returned.
            await self._db.execute(
                "INSERT INTO alerts (order_id, type, info, created_at) VALUES (?, ?, ?, ?)"
                " ON CONFLICT (order_id, type) DO NOTHING",
                (
                    order_id,
                    alert_type.value,
                    json.dumps([shortage.model_dump() for shortage in info]),
                    to_db_datetime(now),
                ),
            )
            cursor = await self._db.execute(
                f"SELECT {_ALERT_COLUMNS} FROM alerts WHERE order_id = ? AND type = ?",
                (order_id, alert_type.value),
            )
            row = await cursor.fetchone()
        return _to_alert(row)

    async def resolve(self, order_id: int, alert_type: AlertType, now: datetime) -> Alert | None:
        async with transaction(self._db):
            cursor = await self._db.execute(
                "UPDATE alerts SET resolved_at = ?"
                " WHERE order_id = ? AND type = ? AND resolved_at IS NULL"
                f" RETURNING {_ALERT_COLUMNS}",
                (to_db_datetime(now), order_id, alert_type.value),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _to_alert(row) if row is not None else None

    async def list_alerts(self, filters: AlertFilters, page: int, page_size: int) -> Page[Alert]:
        where = ""
        if filters.resolved is not None:
            where = (
                "WHERE resolved_at IS NOT NULL" if filters.resolved else "WHERE resolved_at IS NULL"
            )

        # A single snapshot: the total and the page must be consistent with each other.
        async with read_transaction(self._db):
            cursor = await self._db.execute(f"SELECT COUNT(*) FROM alerts {where}")
            total = (await cursor.fetchone())[0]

            # Clamp: an out-of-range page returns the last one.
            effective_page = min(page, last_page(total, page_size))

            cursor = await self._db.execute(
                f"SELECT {_ALERT_COLUMNS} FROM alerts {where}"
                " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (page_size, (effective_page - 1) * page_size),
            )
            rows = await cursor.fetchall()

        return Page[Alert](
            items=[_to_alert(row) for row in rows],
            total=total,
            page=effective_page,
            page_size=page_size,
        )


def _to_alert(row: aiosqlite.Row) -> Alert:
    return Alert(
        id=row["id"],
        order_id=row["order_id"],
        type=row["type"],
        info=[StockShortage.model_validate(item) for item in json.loads(row["info"])],
        created_at=from_db_datetime(row["created_at"]),
        resolved_at=from_db_datetime(row["resolved_at"]) if row["resolved_at"] else None,
    )
