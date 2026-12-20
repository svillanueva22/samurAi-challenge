from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path

import aiosqlite

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
_DATE_FORMAT = "%Y-%m-%d"


async def connect(path: str | Path) -> aiosqlite.Connection:
    # isolation_level=None: autocommit; transactions are opened explicitly with transaction().
    db = await aiosqlite.connect(path, isolation_level=None)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON")
    await db.execute("PRAGMA busy_timeout = 5000")
    return db


@asynccontextmanager
async def transaction(db: aiosqlite.Connection) -> AsyncIterator[None]:
    # IMMEDIATE takes the write lock up front: two requests can't both read
    # the same state and then both write over it.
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
    # BEGIN (DEFERRED) doesn't take the write lock. In WAL mode, every read in the
    # block sees the same snapshot: e.g. a COUNT and the page SELECT.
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
        # Runs once at startup, before the app serves any request.
        Path(f"{path}{suffix}").unlink(missing_ok=True)  # noqa: ASYNC240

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


def to_db_date(value: date) -> str:
    # datetime is a subclass of date: reject it so a timestamp is never stored as a calendar day.
    if isinstance(value, datetime):
        raise TypeError("Se esperaba una fecha (date), no un datetime")
    return value.strftime(_DATE_FORMAT)


def from_db_date(value: str) -> date:
    # Only the calendar day is kept, so a naive datetime never escapes.
    return datetime.strptime(value, _DATE_FORMAT).date()  # noqa: DTZ007
