# Plan: Setup inicial (estructura del proyecto)

## Objetivo

Dejar armada la estructura de carpetas y la infraestructura común del backend para que cada etapa del enunciado se sume sin reorganizar nada:

- app FastAPI con su ciclo de vida,
- configuración,
- conexión y transacciones de SQLite,
- manejo de errores,
- infraestructura de tests.

**Fuera de alcance:** la lógica de negocio de cualquier etapa (órdenes, stock, despacho). Cada etapa tiene su propio plan en `docs/plans/{feature}/`.

## Arquitectura

Ports & adapters:

- **`api/routes`:** valida el input y delega en un servicio. Sin lógica de negocio.
- **`services`:** toda la lógica de negocio. Habla con el exterior solo a través de los ports.
- **`domain/ports`:** interfaces (ABC) que definen qué necesitan los servicios.
- **`adapters`:** implementan los ports (SQLite, API de Meli). Solo saben *cómo* conseguir o guardar la información.
- **`workers`:** procesos en segundo plano dentro de la app, por ejemplo el que procesa las notificaciones de Meli.

## Estructura

```
backend/
├── pyproject.toml
├── .env.example
├── main.py                              # entry point: app = create_app()
├── src/
│   ├── app.py                           # create_app(settings=None) + lifespan + routers + error handlers
│   ├── config/
│   │   ├── settings.py                  # Settings (pydantic-settings, lee .env)
│   │   └── dependencies.py              # Depends de FastAPI: settings, conexión a la base, servicios
│   ├── shared/
│   │   └── exceptions.py                # AppError, NotFoundError, ExternalAPIError
│   ├── domain/
│   │   ├── models/                      # modelos de dominio (Pydantic)
│   │   └── ports/                       # interfaces que implementan los adapters
│   ├── adapters/
│   │   ├── meli/                        # cliente de la API de Meli (httpx)
│   │   └── sqlite/
│   │       ├── database.py              # connect(), transaction(), reset_database(), fechas UTC
│   │       ├── schema.sql               # esquema completo; cada etapa agrega sus tablas
│   │       └── (repositorios)
│   ├── services/                        # lógica de negocio
│   ├── workers/                         # tareas en segundo plano que arranca el lifespan
│   └── api/
│       ├── error_handlers.py            # AppError -> respuesta HTTP
│       └── routes/
│           └── health.py                # GET /health
└── tests/
    ├── adapters/
    │   ├── sqlite/
    │   │   ├── conftest.py              # base temporal con el schema.sql real + helpers de asserts
    │   │   ├── fixtures/
    │   │   │   └── initial-test-data.sql     # dataset fijo (vacío hasta la Etapa 1)
    │   │   └── test_database.py
    │   └── meli/
    │       ├── conftest.py              # httpx.AsyncClient + respx
    │       └── fixtures/                # respuestas JSON de Meli
    └── services/                        # tests de servicios con AsyncMock sobre los ports
```

Cada carpeta de `src/` y `tests/` es un paquete, con su `__init__.py`.

## Piezas de infraestructura

### `src/app.py`

```python
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        await reset_database(settings.db_path)
        app.state.settings = settings
        app.state.http = httpx.AsyncClient(base_url=settings.meli_api_url,
                                           timeout=settings.meli_timeout_seconds)
        # Etapa 1: acá arranca el worker de notificaciones y se detiene al salir.
        yield
        await app.state.http.aclose()

    app = FastAPI(title="Meli Seller Panel", lifespan=lifespan)
    register_error_handlers(app)
    app.include_router(health.router)
    return app
```

### `src/config/settings.py`

`meli_api_url`, `meli_timeout_seconds` y `db_path`, leídos de `.env`. `.env.example` tiene los valores para correr contra el mock local.

### `src/config/dependencies.py`

- `get_settings(request)`: devuelve `request.app.state.settings`.
- `get_db`: generador async. Abre **una conexión por request** y la cierra al terminar, para que dos requests nunca compartan una transacción.

### `src/adapters/sqlite/database.py`

- `connect(path)`: `isolation_level=None` (las transacciones se abren a mano), `row_factory = Row`, `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 5000`.
- `transaction(db)`: context manager con `BEGIN IMMEDIATE`. Hace `COMMIT` si el bloque termina bien y `ROLLBACK` si falla.
- `reset_database(path)`: borra el archivo y sus `-wal`/`-shm`, activa WAL y ejecuta `schema.sql`.
- `to_db_datetime` / `from_db_datetime`: fechas en UTC con formato fijo `%Y-%m-%dT%H:%M:%S.%fZ`, así compararlas como texto en SQL equivale a compararlas como fechas. Rechaza fechas sin zona horaria.

### `src/shared/exceptions.py` y `src/api/error_handlers.py`

| Excepción | HTTP |
|---|---|
| `NotFoundError(AppError)` | 404 |
| `ExternalAPIError(AppError)` | 502 |
| `AppError` (cualquier otra) | 500 |

Las respuestas tienen la forma `{"detail": "<mensaje>"}`.

### `GET /health`

Hace `SELECT 1` contra la base y responde `{"status": "ok"}`. Sirve para verificar que la app levantó y que la base responde.

## Tests

Siguen la skill `testing`, adaptada de Supabase/Postgres a SQLite:
- Viven solo en `tests/adapters/` y `tests/services/`.
- Usan la estructura AAA y nombres `test_<metodo>_when_<condicion>_returns_<resultado>`.
- Nunca usan `assert_called*`.

### Infraestructura que queda lista

**`tests/adapters/sqlite/conftest.py`:**
- La base de test es SQLite real, no un mock, en un **archivo temporal nuevo por test**.
- Se crea con el mismo `schema.sql` de producción (paridad de esquema) y después se carga `fixtures/initial-test-data.sql`.
- Fixtures:
  - `db_path`: la ruta de la base.
  - `connection`: conexión async creada con el mismo `connect()` de producción, para el adapter bajo test.
  - `db`: conexión `sqlite3` sincrónica, **solo para los asserts**.
- Helpers `count_rows(db, table)` y `count_rows_where(db, table, condition, params)`.
- Es un archivo y no `:memory:` porque el Assert lee con otra conexión, y una base en memoria solo la ve la conexión que la creó.

**`tests/adapters/meli/conftest.py`:**
- `meli_api`: un `respx.mock` sobre una URL base de test.
- `http_client`: un `httpx.AsyncClient` apuntando a esa URL.
- `load_fixture(name)`: lee un JSON de `fixtures/`.

### Tests de esta etapa

`tests/adapters/sqlite/test_database.py`, sobre las funciones de fechas:
- `test_to_db_datetime_when_value_has_offset_returns_utc_string`: `2026-10-20T08:15:00-04:00` → `"2026-10-20T12:15:00.000000Z"`.
- `test_to_db_datetime_when_value_is_naive_raises_value_error`.
- `test_from_db_datetime_when_value_has_stored_format_returns_utc_datetime`.

Comando: `cd backend && pytest`.

## Decisiones para las etapas siguientes

Las tomamos acá para que la estructura las soporte. El detalle va en el plan de cada etapa.

| Tema | Decisión |
|---|---|
| Criterio general | Se construye como producción. No hay simplificaciones del tipo "para el challenge alcanza". |
| Base de datos | SQLite, recreada en cada arranque. Lo que importa es que el estado persista mientras corre el proceso y que las escrituras concurrentes no se pisen (transacciones, `last_updated`). |
| Webhook de Meli | Valida y guarda la notificación en una cola en SQLite y responde 200 enseguida. La búsqueda de la orden y el procesamiento los hace un worker. |
| Worker | Tarea asyncio dentro de la app (en `src/workers/`), que se arranca y se detiene en el `lifespan`. |
| Vendedores | **Un solo vendedor** (reemplaza la decisión original de multi-vendedor, que venía de un malentendido). No hay `seller_id` en las tablas ni filtros por vendedor en los endpoints; el id del vendedor está en settings (`SELLER_ID`) y solo se usa para ignorar notificaciones de otro `user_id`. Ver `docs/plans/orders_ingestion/plan.md`. |
| Montos | `Decimal` en el dominio y `TEXT` en SQLite. |

### Hallazgos de los fixtures (para la Etapa 1)

- `logistic_type` está en `shipping_details.logistic_type`, no en `shipping` (que solo trae `id`).
- `variation_id` está dentro de `order_items[].item`.
- Las fechas vienen con offset `-04:00`, no `-03:00`.
- Mientras corre `fire`, el mock responde `GET /orders/{id}` con la versión vigente al `sent` de la última notificación disparada. Cuando termina, responde con el estado final.
- Hay casos raros en las órdenes:
  - duplicadas: 481 y 485,
  - desordenadas: 489 llega antes que 488,
  - paga y después cancelada: 491,
  - dos ítems con el mismo SKU: 483,
  - ítem sin SKU: 492,
  - orden inexistente: 599999.

## Pasos

1. ✅ Scaffold base: `pyproject.toml`, `.gitignore`, `.env.example`, settings, excepciones base, `create_app` y `main.py`.
2. ✅ Infraestructura:
   - `database.py` y `schema.sql` vacío,
   - `dependencies.py`,
   - `NotFoundError` y `error_handlers.py`,
   - `GET /health`,
   - paquete `workers/`,
   - el `lifespan` completo.
3. ✅ Tests: los conftest de `sqlite` y `meli`, `initial-test-data.sql` vacío y `test_database.py`. `pytest` en verde.
4. ✅ Verificación manual: `uvicorn main:app --port 3000` y `curl http://localhost:3000/health` responde `{"status": "ok"}`.
