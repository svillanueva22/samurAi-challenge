from datetime import UTC, datetime, timedelta

import pytest

from src.adapters.sqlite.notifications_adapter import SqliteNotificationsAdapter
from src.domain.models.notifications import (
    MarketplaceNotification,
    NotificationStatus,
    QueuedNotification,
)
from src.shared.exceptions import NotFoundError
from tests.adapters.sqlite.conftest import count_rows_where

NOTIFICATIONS_TABLE = "notifications"
SELLER_ID = 468424240
APPLICATION_ID = 5503910054141466
LEASE = timedelta(seconds=30)
MISSING_ID = "[MISSING_NOTIFICATION]"


def _utc(hour: int, minute: int, second: int = 0) -> datetime:
    return datetime(2026, 10, 20, hour, minute, second, tzinfo=UTC)


@pytest.fixture
def adapter(connection) -> SqliteNotificationsAdapter:
    return SqliteNotificationsAdapter(connection)


# --- enqueue ---------------------------------------------------------------


async def test_enqueue_when_notification_is_new_returns_true(adapter, db):
    # 1. Arrange
    NOTIFICATION = MarketplaceNotification(
        id="[NEW_NOTIFICATION]",
        resource="/orders/2000006523481",
        user_id=SELLER_ID,
        topic="orders_v2",
        application_id=APPLICATION_ID,
        attempts=1,
        sent=_utc(12, 15, 2),
        received=_utc(12, 15, 1),
    )
    NOW = _utc(12, 15, 3)

    # 2. Act
    result = await adapter.enqueue(NOTIFICATION, NOW)

    # 3. Assert
    assert result is True
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND topic = ? AND resource = ? AND user_id = ? AND application_id = ?"
            " AND marketplace_attempts = 1 AND sent = ? AND received = ? AND status = ?"
            " AND attempts = 0 AND next_attempt_at = ? AND locked_until IS NULL"
            " AND last_error IS NULL AND enqueued_at = ? AND processed_at IS NULL",
            (
                "[NEW_NOTIFICATION]",
                "orders_v2",
                "/orders/2000006523481",
                SELLER_ID,
                APPLICATION_ID,
                "2026-10-20T12:15:02.000000Z",
                "2026-10-20T12:15:01.000000Z",
                "pending",
                "2026-10-20T12:15:03.000000Z",
                "2026-10-20T12:15:03.000000Z",
            ),
        )
        == 1
    )


async def test_enqueue_when_notification_already_exists_returns_false(adapter, db):
    # 1. Arrange
    DONE_ID = "done"
    # Marketplace retry: same id, higher attempts.
    NOTIFICATION = MarketplaceNotification(
        id=DONE_ID,
        resource="/orders/106",
        user_id=SELLER_ID,
        topic="orders_v2",
        application_id=APPLICATION_ID,
        attempts=2,
        sent=_utc(9, 30),
        received=_utc(8, 59, 59),
    )
    NOW = _utc(9, 30, 1)

    # 2. Act
    result = await adapter.enqueue(NOTIFICATION, NOW)

    # 3. Assert
    assert result is False
    assert count_rows_where(db, NOTIFICATIONS_TABLE, "id = ?", (DONE_ID,)) == 1
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND status = ? AND marketplace_attempts = 1",
            (DONE_ID, "done"),
        )
        == 1
    )


# --- claim_next --------------------------------------------------------------


async def test_claim_next_when_several_are_ready_returns_oldest_ready(adapter, db):
    # 1. Arrange
    # pending-retry-later was enqueued earlier, but its retry isn't due yet.
    NOW = _utc(12, 2)
    EXPECTED = QueuedNotification(
        notification=MarketplaceNotification(
            id="pending-ready",
            resource="/orders/101",
            user_id=SELLER_ID,
            topic="orders_v2",
            application_id=APPLICATION_ID,
            attempts=1,
            sent=_utc(11, 0),
            received=_utc(10, 59, 59),
        ),
        status=NotificationStatus.PROCESSING,
        attempts=1,
    )

    # 2. Act
    result = await adapter.claim_next(NOW, LEASE)

    # 3. Assert
    assert result == EXPECTED
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND status = ? AND attempts = 1 AND locked_until = ?",
            ("pending-ready", "processing", "2026-10-20T12:02:30.000000Z"),
        )
        == 1
    )
    assert count_rows_where(db, NOTIFICATIONS_TABLE, "status = ?", ("processing",)) == 3


async def test_claim_next_when_lease_expired_returns_the_abandoned_notification(adapter, db):
    # 1. Arrange
    NOW = _utc(12, 20)
    EXPECTED = QueuedNotification(
        notification=MarketplaceNotification(
            id="processing-expired",
            resource="/orders/104",
            user_id=SELLER_ID,
            topic="orders_v2",
            application_id=APPLICATION_ID,
            attempts=2,
            sent=_utc(10, 30),
            received=_utc(10, 29, 59),
        ),
        status=NotificationStatus.PROCESSING,
        attempts=2,
    )

    # 2. Act
    result = await adapter.claim_next(NOW, LEASE)

    # 3. Assert
    assert result == EXPECTED
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND status = ? AND attempts = 2 AND locked_until = ?",
            ("processing-expired", "processing", "2026-10-20T12:20:30.000000Z"),
        )
        == 1
    )


async def test_claim_next_when_none_is_ready_returns_none(adapter, db):
    # 1. Arrange
    NOW = _utc(9, 0)

    # 2. Act
    result = await adapter.claim_next(NOW, LEASE)

    # 3. Assert
    assert result is None
    assert count_rows_where(db, NOTIFICATIONS_TABLE, "status = ?", ("processing",)) == 2


# --- mark_done / mark_discarded / schedule_retry / mark_failed ---------------


async def test_mark_done_when_notification_exists_marks_it_done(adapter, db):
    # 1. Arrange
    NOTIFICATION_ID = "processing-locked"
    NOW = _utc(12, 30)

    # 2. Act
    result = await adapter.mark_done(NOTIFICATION_ID, NOW)

    # 3. Assert
    assert result is None
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND status = ? AND processed_at = ? AND locked_until IS NULL AND last_error IS NULL",
            (NOTIFICATION_ID, "done", "2026-10-20T12:30:00.000000Z"),
        )
        == 1
    )


async def test_mark_done_when_notification_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    NOW = _utc(12, 30)

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.mark_done(MISSING_ID, NOW)


async def test_mark_discarded_when_notification_exists_marks_it_discarded(adapter, db):
    # 1. Arrange
    NOTIFICATION_ID = "processing-locked"
    NOW = _utc(12, 30)
    REASON = "[ORDER_NOT_FOUND]"

    # 2. Act
    result = await adapter.mark_discarded(NOTIFICATION_ID, NOW, REASON)

    # 3. Assert
    assert result is None
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND status = ? AND processed_at = ? AND locked_until IS NULL AND last_error = ?",
            (NOTIFICATION_ID, "discarded", "2026-10-20T12:30:00.000000Z", REASON),
        )
        == 1
    )


async def test_mark_discarded_when_notification_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    NOW = _utc(12, 30)
    REASON = "[ORDER_NOT_FOUND]"

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.mark_discarded(MISSING_ID, NOW, REASON)


async def test_schedule_retry_when_notification_exists_returns_it_to_pending(adapter, db):
    # 1. Arrange
    NOTIFICATION_ID = "processing-locked"
    NEXT_ATTEMPT_AT = _utc(12, 31)
    ERROR = "[MARKETPLACE_TIMEOUT]"

    # 2. Act
    result = await adapter.schedule_retry(NOTIFICATION_ID, NEXT_ATTEMPT_AT, ERROR)

    # 3. Assert
    assert result is None
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND status = ? AND next_attempt_at = ? AND locked_until IS NULL"
            " AND last_error = ? AND processed_at IS NULL",
            (NOTIFICATION_ID, "pending", "2026-10-20T12:31:00.000000Z", ERROR),
        )
        == 1
    )


async def test_schedule_retry_when_notification_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    NEXT_ATTEMPT_AT = _utc(12, 31)
    ERROR = "[MARKETPLACE_TIMEOUT]"

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.schedule_retry(MISSING_ID, NEXT_ATTEMPT_AT, ERROR)


async def test_mark_failed_when_notification_exists_marks_it_failed(adapter, db):
    # 1. Arrange
    NOTIFICATION_ID = "processing-locked"
    NOW = _utc(12, 30)
    ERROR = "[INVALID_RESPONSE]"

    # 2. Act
    result = await adapter.mark_failed(NOTIFICATION_ID, NOW, ERROR)

    # 3. Assert
    assert result is None
    assert (
        count_rows_where(
            db,
            NOTIFICATIONS_TABLE,
            "id = ? AND status = ? AND processed_at = ? AND locked_until IS NULL AND last_error = ?",
            (NOTIFICATION_ID, "failed", "2026-10-20T12:30:00.000000Z", ERROR),
        )
        == 1
    )


async def test_mark_failed_when_notification_does_not_exist_raises_not_found_error(adapter):
    # 1. Arrange
    NOW = _utc(12, 30)
    ERROR = "[INVALID_RESPONSE]"

    # 2. Act / 3. Assert
    with pytest.raises(NotFoundError):
        await adapter.mark_failed(MISSING_ID, NOW, ERROR)
