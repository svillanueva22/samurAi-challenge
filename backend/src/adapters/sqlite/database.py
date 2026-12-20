from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


async def connect(path: str | Path) -> aiosqlite.Connection:
    # isolation_level=None: autocommit; las transacciones se abren a mano con transaction().
    db = await aiosqlite.connect(path, isolation_level=None)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON")
    await db.execute("PRAGMA busy_timeout = 5000")
    return db


@asynccontextmanager
async def transaction(db: aiosqlite.Connection) -> AsyncIterator[None]:
    # IMMEDIATE toma el lock de escritura al empezar: dos requests no pueden
    # leer el mismo estado y escribir los dos encima.
    await db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        await db.execute("ROLLBACK")
        raise
    else:
        await db.execute("COMMIT")


@asynccontextmanager
async def read_transaction(db: aiosqlite.Connection) -> AsyncIterator[None]:
    # BEGIN (DEFERRED) no toma el lock de escritura. En WAL, todas las lecturas del
    # bloque ven el mismo snapshot: por ejemplo, un COUNT y el SELECT de la página.
    await db.execute("BEGIN")
    try:
        yield
    except BaseException:
        await db.execute("ROLLBACK")
        raise
    else:
        await db.execute("COMMIT")


async def reset_database(path: str | Path) -> None:
    """Borra la base y la crea de cero con el esquema. Se llama en cada arranque."""
    for suffix in ("", "-wal", "-shm"):
        Path(f"{path}{suffix}").unlink(missing_ok=True)

    db = await connect(path)
    try:
        await db.execute("PRAGMA journal_mode = WAL")
        await db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    finally:
        await db.close()


def to_db_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("Se esperaba una fecha con zona horaria")
    return value.astimezone(UTC).strftime(_DATETIME_FORMAT)


def from_db_datetime(value: str) -> datetime:
    return datetime.strptime(value, _DATETIME_FORMAT).replace(tzinfo=UTC)
