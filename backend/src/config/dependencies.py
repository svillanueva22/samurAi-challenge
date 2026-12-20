from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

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

# TODO(step 5): move to settings (ITEMS_FILE_PATH / STOCK_FILE_PATH). Only the startup load
# reads these files, and it isn't wired yet.
_ITEMS_FILE_PATH = Path("../meli-challenge-fixtures/items.json")
_STOCK_FILE_PATH = Path("../meli-challenge-fixtures/stock.json")


def utc_now() -> datetime:
    return datetime.now(UTC)


# --- Composition: shared by request dependencies and the lifespan's worker ---


def build_publications_service(db: aiosqlite.Connection) -> PublicationsService:
    return PublicationsService(
        SqlitePublicationsAdapter(db), MeliPublicationsFileAdapter(_ITEMS_FILE_PATH)
    )


def build_stock_service(db: aiosqlite.Connection, settings: Settings) -> StockService:
    return StockService(
        SqliteStockAdapter(db),
        JsonWarehouseStockAdapter(_STOCK_FILE_PATH),
        build_publications_service(db),
        AlertsService(SqliteAlertsAdapter(db), clock=utc_now),
        seller_id=settings.seller_id,
        clock=utc_now,
    )


def build_orders_service(
    db: aiosqlite.Connection, http: httpx.AsyncClient, settings: Settings
) -> OrdersService:
    return OrdersService(
        MeliOrdersAdapter(http), SqliteOrdersAdapter(db), build_stock_service(db, settings)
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


OrdersServiceDep = Annotated[OrdersService, Depends(get_orders_service)]
NotificationsServiceDep = Annotated[NotificationsService, Depends(get_notifications_service)]
