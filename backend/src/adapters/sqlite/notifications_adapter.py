from datetime import datetime, timedelta

import aiosqlite

from src.adapters.sqlite.database import from_db_datetime, to_db_datetime, transaction
from src.domain.models.notifications import (
    MarketplaceNotification,
    NotificationStatus,
    QueuedNotification,
)
from src.domain.ports.notifications_port import NotificationsPort
from src.shared.exceptions import NotFoundError


class SqliteNotificationsAdapter(NotificationsPort):
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def enqueue(self, notification: MarketplaceNotification, now: datetime) -> bool:
        now_db = to_db_datetime(now)
        async with transaction(self._db):
            cursor = await self._db.execute(
                "INSERT INTO notifications (id, topic, resource, user_id, application_id,"
                " marketplace_attempts, sent, received, status, attempts, next_attempt_at,"
                " enqueued_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)"
                " ON CONFLICT (id) DO NOTHING",
                (
                    notification.id,
                    notification.topic,
                    notification.resource,
                    notification.user_id,
                    notification.application_id,
                    notification.attempts,
                    to_db_datetime(notification.sent),
                    to_db_datetime(notification.received),
                    NotificationStatus.PENDING.value,
                    now_db,
                    now_db,
                ),
            )
            return cursor.rowcount == 1

    async def claim_next(self, now: datetime, lease: timedelta) -> QueuedNotification | None:
        now_db = to_db_datetime(now)
        # A single UPDATE ... RETURNING: picking and claiming the notification is atomic,
        # so two workers never claim the same one.
        async with transaction(self._db):
            cursor = await self._db.execute(
                "UPDATE notifications"
                " SET status = ?, attempts = attempts + 1, locked_until = ?"
                " WHERE id = ("
                "   SELECT id FROM notifications"
                "   WHERE (status = ? AND next_attempt_at <= ?)"
                "      OR (status = ? AND locked_until <= ?)"
                "   ORDER BY enqueued_at, id LIMIT 1"
                " )"
                " RETURNING id, topic, resource, user_id, application_id, marketplace_attempts,"
                " sent, received, status, attempts",
                (
                    NotificationStatus.PROCESSING.value,
                    to_db_datetime(now + lease),
                    NotificationStatus.PENDING.value,
                    now_db,
                    NotificationStatus.PROCESSING.value,
                    now_db,
                ),
            )
            row = await cursor.fetchone()
            await cursor.close()

        if row is None:
            return None
        return QueuedNotification(
            notification=MarketplaceNotification(
                id=row["id"],
                topic=row["topic"],
                resource=row["resource"],
                user_id=row["user_id"],
                application_id=row["application_id"],
                attempts=row["marketplace_attempts"],
                sent=from_db_datetime(row["sent"]),
                received=from_db_datetime(row["received"]),
            ),
            status=row["status"],
            attempts=row["attempts"],
        )

    async def mark_done(self, notification_id: str, now: datetime) -> None:
        await self._update(
            notification_id,
            "status = ?, processed_at = ?, locked_until = NULL",
            (NotificationStatus.DONE.value, to_db_datetime(now)),
        )

    async def mark_discarded(self, notification_id: str, now: datetime, reason: str) -> None:
        await self._update(
            notification_id,
            "status = ?, processed_at = ?, locked_until = NULL, last_error = ?",
            (NotificationStatus.DISCARDED.value, to_db_datetime(now), reason),
        )

    async def schedule_retry(
        self, notification_id: str, next_attempt_at: datetime, error: str
    ) -> None:
        await self._update(
            notification_id,
            "status = ?, next_attempt_at = ?, locked_until = NULL, last_error = ?",
            (NotificationStatus.PENDING.value, to_db_datetime(next_attempt_at), error),
        )

    async def mark_failed(self, notification_id: str, now: datetime, error: str) -> None:
        await self._update(
            notification_id,
            "status = ?, processed_at = ?, locked_until = NULL, last_error = ?",
            (NotificationStatus.FAILED.value, to_db_datetime(now), error),
        )

    async def _update(self, notification_id: str, assignments: str, params: tuple) -> None:
        async with transaction(self._db):
            cursor = await self._db.execute(
                f"UPDATE notifications SET {assignments} WHERE id = ?",
                (*params, notification_id),
            )
            if cursor.rowcount == 0:
                raise NotFoundError(f"No existe la notificación {notification_id}")
