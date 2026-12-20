from collections.abc import AsyncIterator
from typing import Annotated

import aiosqlite
from fastapi import Depends, Request

from src.adapters.sqlite.database import connect
from src.config.settings import Settings


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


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
