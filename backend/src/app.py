from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from src.adapters.sqlite.database import reset_database
from src.api.error_handlers import register_error_handlers
from src.api.routes import health
from src.config.settings import Settings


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
        # Acá se arrancan los workers (src/workers/) y se detienen después del yield.
        yield
        await app.state.http.aclose()

    app = FastAPI(title="Meli Seller Panel", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    return app
