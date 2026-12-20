from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

import aiosqlite
import httpx
from fastapi import Depends, Request

from src.adapters.files.publications_adapter import MeliPublicationsFileAdapter
from src.adapters.files.warehouse_stock_adapter import JsonWarehouseStockAdapter
from src.adapters.meli.orders_adapter import MeliOrdersAdapter
from src.adapters.sqlite.alerts_adapter import SqliteAlertsAdapter
from src.adapters.sqlite.database import connect
from src.adapters.sqlite.notifications_adapter import SqliteNotificationsAdapter
from src.adapters.sqlite.orders_adapter import SqliteOrdersAdapter
from src.adapters.sqlite.publications_adapter import SqlitePublicationsAdapter
from src.adapters.sqlite.stock_adapter import SqliteStockAdapter
from src.config.settings import Settings
from src.services.alerts_service import AlertsService
from src.services.notifications_service import NotificationsService
from src.services.orders_service import OrdersService
from src.services.publications_service import PublicationsService
from src.services.stock_service import StockService


def utc_now() -> datetime:
    return datetime.now(UTC)


# --- Composition: shared by request dependencies and the lifespan's worker ---


def build_publications_service(db: aiosqlite.Connection, settings: Settings) -> PublicationsService:
    return PublicationsService(
        SqlitePublicationsAdapter(db), MeliPublicationsFileAdapter(settings.items_file_path)
    )


def build_alerts_service(db: aiosqlite.Connection) -> AlertsService:
    return AlertsService(SqliteAlertsAdapter(db), clock=utc_now)


def build_stock_service(db: aiosqlite.Connection, settings: Settings) -> StockService:
    return StockService(
        SqliteStockAdapter(db),
        JsonWarehouseStockAdapter(settings.stock_file_path),
        build_publications_service(db, settings),
        build_alerts_service(db),
        seller_id=settings.seller_id,
        clock=utc_now,
    )


def build_orders_service(
    db: aiosqlite.Connection, http: httpx.AsyncClient, settings: Settings
) -> OrdersService:
    return OrdersService(
        MeliOrdersAdapter(http),
        SqliteOrdersAdapter(db),
        build_stock_service(db, settings),
        build_alerts_service(db),
        dispatch_timezone=ZoneInfo(settings.dispatch_timezone),
        flex_cutoff=settings.flex_cutoff,
        clock=utc_now,
    )


def build_notifications_service(
    db: aiosqlite.Connection,
    http: httpx.AsyncClient,
    settings: Settings,
    wake_worker: Callable[[], None],
) -> NotificationsService:
    return NotificationsService(
        SqliteNotificationsAdapter(db),
        build_orders_service(db, http, settings),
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


def get_orders_service(
    db: DbConnection,
    http: HttpClient,
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrdersService:
    return build_orders_service(db, http, settings)


def get_notifications_service(
    request: Request,
    db: DbConnection,
    http: HttpClient,
    settings: Annotated[Settings, Depends(get_settings)],
) -> NotificationsService:
    return build_notifications_service(
        db, http, settings, wake_worker=request.app.state.notifications_worker.wake
    )


def get_stock_service(
    db: DbConnection, settings: Annotated[Settings, Depends(get_settings)]
) -> StockService:
    return build_stock_service(db, settings)


def get_publications_service(
    db: DbConnection, settings: Annotated[Settings, Depends(get_settings)]
) -> PublicationsService:
    return build_publications_service(db, settings)


def get_alerts_service(db: DbConnection) -> AlertsService:
    return build_alerts_service(db)


OrdersServiceDep = Annotated[OrdersService, Depends(get_orders_service)]
NotificationsServiceDep = Annotated[NotificationsService, Depends(get_notifications_service)]
StockServiceDep = Annotated[StockService, Depends(get_stock_service)]
PublicationsServiceDep = Annotated[PublicationsService, Depends(get_publications_service)]
AlertsServiceDep = Annotated[AlertsService, Depends(get_alerts_service)]
