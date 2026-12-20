from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from src.adapters.sqlite.database import connect, reset_database
from src.api.error_handlers import register_error_handlers
from src.api.routes import health, orders, webhooks
from src.config.dependencies import build_notifications_service
from src.config.settings import Settings
from src.workers.notifications_worker import NotificationsWorker


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await reset_database(settings.db_path)
        app.state.settings = settings
        app.state.http = httpx.AsyncClient(
            base_url=settings.meli_api_url,
            timeout=settings.meli_timeout_seconds,
        )

        # The worker gets its own connection: it never shares a transaction with a request.
        worker_db = await connect(settings.db_path)
        worker = NotificationsWorker(poll_interval=settings.worker_poll_interval_seconds)
        app.state.notifications_worker = worker
        worker_service = build_notifications_service(
            worker_db, app.state.http, settings, wake_worker=worker.wake
        )
        worker.start(worker_service.process_next)
        try:
            yield
        finally:
            await worker.stop()
            await worker_db.close()
            await app.state.http.aclose()

    app = FastAPI(title="Meli Seller Panel", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(webhooks.router)
    app.include_router(orders.router)
    return app
