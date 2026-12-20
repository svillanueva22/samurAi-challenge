"""Base de test para los adapters de SQLite.

Cada test usa una base SQLite real (no un mock) en un archivo temporal nuevo:
- se crea con el mismo schema.sql de producción (paridad de esquema),
- se carga con el dataset fijo de fixtures/initial-test-data.sql,
- `connection` es la conexión async que recibe el adapter bajo test,
- `db` es una conexión sqlite3 aparte, solo para los asserts.

`empty_connection` es una base con el schema y sin datos, para los escenarios
que necesitan una tabla vacía (por ejemplo, "sin resultados y sin filtros").

Es un archivo y no ":memory:" porque el Assert lee con otra conexión, y una
base en memoria solo es visible desde la conexión que la creó.
"""

import sqlite3
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import aiosqlite
import pytest

from src.adapters.sqlite.database import SCHEMA_PATH, connect

INITIAL_TEST_DATA_PATH = Path(__file__).parent / "fixtures" / "initial-test-data.sql"


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.executescript(INITIAL_TEST_DATA_PATH.read_text(encoding="utf-8"))
    conn.close()
    return path


@pytest.fixture
async def connection(db_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    conn = await connect(db_path)
    yield conn
    await conn.close()


@pytest.fixture
async def empty_connection(tmp_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    path = tmp_path / "empty.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.close()
    conn = await connect(path)
    yield conn
    await conn.close()


@pytest.fixture
def db(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    yield conn
    conn.close()


def count_rows(db: sqlite3.Connection, table: str) -> int:
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def count_rows_where(
    db: sqlite3.Connection, table: str, condition: str, params: tuple = ()
) -> int:
    """Para columnas que pueden ser NULL usar `columna IS ?` en lugar de `= ?`."""
    return db.execute(f"SELECT COUNT(*) FROM {table} WHERE {condition}", params).fetchone()[0]
