from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.config.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        yield

    return FastAPI(title="Meli Seller Panel", lifespan=lifespan)
