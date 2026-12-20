from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest

from src.domain.models.notifications import (
    MarketplaceNotification,
    NotificationStatus,
    ProcessOutcome,
    QueuedNotification,
    ReceiveResult,
)
from src.domain.models.orders import OrderStockStatus, SyncResult, UpsertResult
from src.domain.ports.notifications_port import NotificationsPort
from src.services.notifications_service import NotificationsService
from src.services.orders_service import OrdersService
from src.shared.exceptions import (
    ConflictError,
    ExternalAPIError,
    InvalidExternalResponseError,
    NotFoundError,
)

SELLER_ID = 468424240
OTHER_SELLER_ID = 111111111
MAX_ATTEMPTS = 5
RETRY_BASE = timedelta(seconds=2)
LEASE = timedelta(seconds=30)
NOW = datetime(2026, 10, 20, 15, 0, tzinfo=UTC)
NOTIFICATION_ID = "[NOTIFICATION_ID]"
ORDER_ID = 2000006523481


def make_notification(
    topic: str = "orders_v2",
    user_id: int = SELLER_ID,
    resource: str = f"/orders/{ORDER_ID}",
) -> MarketplaceNotification:
    return MarketplaceNotification(
        id=NOTIFICATION_ID,
        resource=resource,
        user_id=user_id,
        topic=topic,
        application_id=5503910054141466,
        attempts=1,
        sent=NOW,
        received=NOW,
    )


def make_queued(attempts: int = 1, resource: str = f"/orders/{ORDER_ID}") -> QueuedNotification:
    return QueuedNotification(
        notification=make_notification(resource=resource),
        status=NotificationStatus.PROCESSING,
        attempts=attempts,
    )


@pytest.fixture
def notifications_port() -> AsyncMock:
    port = AsyncMock(spec=NotificationsPort)
    # The real port's mark_* and schedule_retry return None.
    port.mark_done.return_value = None
    port.mark_discarded.return_value = None
    port.schedule_retry.return_value = None
    port.mark_failed.return_value = None
    return port


@pytest.fixture
def orders_service() -> AsyncMock:
    return AsyncMock(spec=OrdersService)


@pytest.fixture
def service(notifications_port, orders_service) -> NotificationsService:
    return NotificationsService(
        notifications_port,
        orders_service,
        seller_id=SELLER_ID,
        max_attempts=MAX_ATTEMPTS,
        retry_base=RETRY_BASE,
        lease=LEASE,
        clock=lambda: NOW,
        wake_worker=Mock(),
    )


# --- receive -----------------------------------------------------------------


async def test_receive_when_order_notification_is_new_returns_enqueued(service, notifications_port):
    # 1. Arrange
    NOTIFICATION = make_notification()
    notifications_port.enqueue.return_value = True

    # 2. Act
    result = await service.receive(NOTIFICATION)

    # 3. Assert
    assert result == ReceiveResult.ENQUEUED


async def test_receive_when_order_notification_is_duplicate_returns_duplicate(
    service, notifications_port
):
    # 1. Arrange
    NOTIFICATION = make_notification()
    notifications_port.enqueue.return_value = False

    # 2. Act
    result = await service.receive(NOTIFICATION)

    # 3. Assert
    assert result == ReceiveResult.DUPLICATE


async def test_receive_when_topic_is_items_returns_ignored(service):
    # 1. Arrange
    NOTIFICATION = make_notification(topic="items", resource="/items/MLA1100000004")

    # 2. Act
    result = await service.receive(NOTIFICATION)

    # 3. Assert
    assert result == ReceiveResult.IGNORED


async def test_receive_when_topic_is_questions_returns_ignored(service):
    # 1. Arrange
    NOTIFICATION = make_notification(topic="questions", resource="/questions/11223344556")

    # 2. Act
    result = await service.receive(NOTIFICATION)

    # 3. Assert
    assert result == ReceiveResult.IGNORED


async def test_receive_when_notification_is_from_another_seller_returns_ignored(service):
    # 1. Arrange
    NOTIFICATION = make_notification(user_id=OTHER_SELLER_ID)

    # 2. Act
    result = await service.receive(NOTIFICATION)

    # 3. Assert
    assert result == ReceiveResult.IGNORED


# --- process_next --------------------------------------------------------------


async def test_process_next_when_queue_is_empty_returns_none(service, notifications_port):
    # 1. Arrange
    notifications_port.claim_next.return_value = None

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result is None


async def test_process_next_when_order_is_new_returns_done_with_its_sync_result(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued()
    SYNC = SyncResult(
        upsert=UpsertResult.CREATED,
        stock_status=OrderStockStatus.DEDUCTED,
        required_dispatch_date=date(2026, 10, 20),
    )
    orders_service.sync_order.return_value = SYNC
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID, status=NotificationStatus.DONE, sync=SYNC
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_order_is_stale_returns_done_with_skipped(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued()
    SYNC = SyncResult(upsert=UpsertResult.SKIPPED, stock_status=None, required_dispatch_date=None)
    orders_service.sync_order.return_value = SYNC
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID, status=NotificationStatus.DONE, sync=SYNC
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_order_does_not_exist_returns_discarded(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued()
    orders_service.sync_order.side_effect = NotFoundError("[NOT_FOUND]")
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.DISCARDED,
        error="NotFoundError: [NOT_FOUND]",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_resource_is_not_an_order_returns_discarded(
    service, notifications_port
):
    # 1. Arrange
    INVALID_RESOURCE = "/orders/abc"
    notifications_port.claim_next.return_value = make_queued(resource=INVALID_RESOURCE)
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.DISCARDED,
        error="resource inválido: /orders/abc",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_marketplace_fails_on_first_attempt_returns_pending_with_base_backoff(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued(attempts=1)
    orders_service.sync_order.side_effect = ExternalAPIError("[TIMEOUT]")
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.PENDING,
        next_attempt_at=NOW + RETRY_BASE,
        error="ExternalAPIError: [TIMEOUT]",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_marketplace_fails_on_third_attempt_returns_pending_with_quadrupled_backoff(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued(attempts=3)
    orders_service.sync_order.side_effect = ExternalAPIError("[TIMEOUT]")
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.PENDING,
        next_attempt_at=NOW + RETRY_BASE * 4,
        error="ExternalAPIError: [TIMEOUT]",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_stock_keeps_changing_concurrently_returns_failed(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued(attempts=1)
    orders_service.sync_order.side_effect = ConflictError("[STOCK_CHANGED]")
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.FAILED,
        error="ConflictError: [STOCK_CHANGED]",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_marketplace_fails_on_last_attempt_returns_failed(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued(attempts=MAX_ATTEMPTS)
    orders_service.sync_order.side_effect = ExternalAPIError("[TIMEOUT]")
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.FAILED,
        error="ExternalAPIError: [TIMEOUT]",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_response_is_invalid_returns_failed(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued(attempts=1)
    orders_service.sync_order.side_effect = InvalidExternalResponseError("[BAD_PAYLOAD]")
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.FAILED,
        error="InvalidExternalResponseError: [BAD_PAYLOAD]",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED


async def test_process_next_when_order_sync_fails_unexpectedly_returns_failed(
    service, notifications_port, orders_service
):
    # 1. Arrange
    notifications_port.claim_next.return_value = make_queued(attempts=1)
    orders_service.sync_order.side_effect = RuntimeError("[UNEXPECTED]")
    EXPECTED = ProcessOutcome(
        notification_id=NOTIFICATION_ID,
        status=NotificationStatus.FAILED,
        error="RuntimeError: [UNEXPECTED]",
    )

    # 2. Act
    result = await service.process_next()

    # 3. Assert
    assert result == EXPECTED
