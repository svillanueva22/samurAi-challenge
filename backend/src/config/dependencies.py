from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

import aiosqlite
import httpx
from fastapi import Depends, Request

from src.adapters.meli.orders_adapter import MeliOrdersAdapter
from src.adapters.sqlite.database import connect
from src.adapters.sqlite.notifications_adapter import SqliteNotificationsAdapter
from src.adapters.sqlite.orders_adapter import SqliteOrdersAdapter
from src.config.settings import Settings
from src.services.notifications_service import NotificationsService
from src.services.orders_service import OrdersService


def utc_now() -> datetime:
    return datetime.now(UTC)


# --- Composition: shared by request dependencies and the lifespan's worker ---


def build_orders_service(db: aiosqlite.Connection, http: httpx.AsyncClient) -> OrdersService:
    return OrdersService(MeliOrdersAdapter(http), SqliteOrdersAdapter(db))


def build_notifications_service(
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    settings: Settings,
    wake_worker: Callable[[], None],
) -> NotificationsService:
    return NotificationsService(
        SqliteNotificationsAdapter(db),
        build_orders_service(db, http),
        seller_id=settings.seller_id,
        max_attempts=settings.notification_max_attempts,
        retry_base=timedelta(seconds=settings.notification_retry_base_seconds),
        lease=timedelta(seconds=settings.notification_lease_seconds),
        clock=utc_now,
        wake_worker=wake_worker,
    )


# --- FastAPI dependencies ---


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http


async def get_db(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[aiosqlite.Connection]:
    # One connection per request: two requests never share a transaction.
    db = await connect(settings.db_path)
    try:
        yield db
    finally:
        await db.close()


DbConnection = Annotated[aiosqlite.Connection, Depends(get_db)]
HttpClient = Annotated[httpx.AsyncClient, Depends(get_http)]


def get_orders_service(db: DbConnection, http: HttpClient) -> OrdersService:
    return build_orders_service(db, http)


def get_notifications_service(
    request: Request,
    db: DbConnection,
    http: HttpClient,
    settings: Annotated[Settings, Depends(get_settings)],
) -> NotificationsService:
    return build_notifications_service(
        db, http, settings, wake_worker=request.app.state.notifications_worker.wake
    )


OrdersServiceDep = Annotated[OrdersService, Depends(get_orders_service)]
NotificationsServiceDep = Annotated[NotificationsService, Depends(get_notifications_service)]
