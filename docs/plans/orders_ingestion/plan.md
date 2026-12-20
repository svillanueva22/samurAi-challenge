# Plan: Etapa 1 — Ingesta de órdenes

## Objetivo

- `POST /webhooks/meli`: recibe notificaciones de Meli, las valida y las encola en SQLite. Responde 200 enseguida.
- Un worker procesa la cola: busca la orden en la API de Meli y la persiste con sus ítems.
- `GET /orders`: listado paginado, filtrable por `status` y por `logistic_type`.
- Adapters:
  - **SQLite:** guardar órdenes y listarlas con filtros; cola de notificaciones.
  - **Meli:** obtener una orden (con sus `order_items`) y un ítem (publicación).

**Fuera de alcance:** stock (Etapa 2) y cola de despacho (Etapa 3). `get_item` queda implementado y testeado, pero la ingesta no lo usa todavía.

## Decisiones

| Tema | Decisión |
|---|---|
| Ports agnósticos | Los ports van por **entidad de dominio**, no por proveedor, y se llaman `<entidad>_port.py` / `<Entidad>Port`. La abstracción es de **naming y de modelos de dominio**: ni los ports ni los modelos se llaman "Meli", y la forma de la respuesta HTTP (`order_items`, `shipping_details`, `seller_custom_field`) se traduce en el adapter. Las **reglas de negocio** que dependen de cómo funciona Meli (qué `topic` interesa, cómo se lee `resource`) son lógica de negocio y viven en el servicio: el negocio está basado en Meli. Los ids siguen siendo `int`, como los de Meli (decisión consciente). |
| Vendedores | **Un solo vendedor.** Esto reemplaza la decisión multi-vendedor del setup inicial: no hay `seller_id` en las tablas ni filtros por vendedor en los endpoints. El id del vendedor está en settings (`SELLER_ID`). |
| Webhook | Valida el body (`MarketplaceNotification`), y el servicio filtra y encola. Siempre responde 200 a un body válido (encolada, duplicada o ignorada), así Meli no reintenta en vano. Responde 422 solo si el body está mal formado. |
| Cola persistida | Las notificaciones aceptadas se guardan en la tabla `notifications`, que hace de cola. Cada fila tiene `status` (`pending`, `processing`, `done`, `discarded`, `failed`), `attempts`, `last_error` y `processed_at`. Las `failed` y `discarded` quedan ahí para diagnóstico. **Por qué persistirla y no usar una cola en memoria:** (1) el 200 se responde recién cuando la notificación está guardada, así que si el proceso se cae después del 200 no se pierde (Meli no la reenvía); (2) el `_id` como PK deduplica los reintentos de Meli y ahorra fetches (la consistencia de los datos ya la garantiza el upsert idempotente); (3) `attempts` y `next_attempt_at` guardan el estado del backoff. Mientras la base se recree en cada arranque, la garantía (1) vale solo dentro de la vida del proceso; para que valga entre reinicios alcanza con dejar de recrear la base, sin cambiar la ingesta. |
| Notificaciones ignoradas | `topic != orders_v2` o `user_id` distinto del vendedor configurado: el servicio responde `IGNORED`, no se guardan y queda un log. Se responde 200. |
| Notificaciones duplicadas | Se deduplican por el `_id` de Meli (PK de la cola). Un reintento de Meli trae el mismo `_id` y `attempts` mayor (481 y 485). |
| Órdenes desordenadas | El upsert solo pisa la orden si el `last_updated` **de la orden que devuelve `GET /orders/{id}`** es **mayor** al `last_updated` guardado en `orders`. No se usa el `sent` de la notificación: la notificación solo avisa que algo cambió, y lo que versiona el contenido que persistimos es la orden misma. Si es igual o menor, no hace nada. Así una respuesta vieja nunca pisa una nueva, sin importar en qué orden se procesen. |
| Semántica | *At-least-once*: guardar la orden y marcar la notificación como hecha son transacciones separadas. Si el proceso se corta en el medio, la notificación se reprocesa, y el upsert es idempotente. |
| Orden inexistente (404) | El adapter lanza `NotFoundError` y la notificación pasa a `discarded`, sin reintento (599999). Lo mismo si `resource` no es `/orders/{id}`. |
| 5xx, 429, timeout, error de red | Reintento con backoff exponencial: `next_attempt_at = now + base * 2^(attempts-1)`. Al llegar a 5 intentos pasa a `failed` con el último error. |
| Otros 4xx o payload inválido | Es un error permanente: pasa a `failed` sin reintento (`InvalidExternalResponseError`). |
| Worker | Una tarea asyncio con su propia conexión a la base. El webhook la despierta con un `asyncio.Event` apenas encola, y además hace polling cada `poll_interval` para levantar los reintentos programados. Procesa de a una notificación, en orden de llegada. |
| Claim de la cola | `UPDATE ... RETURNING` dentro de `BEGIN IMMEDIATE`. La notificación pasa a `processing` con un `locked_until` (lease). Si el lease vence (el worker murió a mitad), otro claim la retoma. Soporta varios workers aunque hoy haya uno. |
| Ítems de la orden | "Persistir las órdenes con sus ítems" se refiere a las líneas de la orden (`order_items`), que vienen embebidas en `GET /orders/{id}` con `item.id`, `variation_id`, `seller_custom_field`, `title`, `quantity` y `unit_price`. Se guardan en la misma transacción que la orden, sin llamar a `GET /items/{id}`: la publicación no aporta nada a la orden, y guardarla desde la ingesta pisaría el estado que la Etapa 2 carga de `items.json` y administra (pausar o reactivar). Se reemplazan enteros (`DELETE` + `INSERT`) en la misma transacción del upsert. La PK es `(order_id, position)`: no se asume que `item_id + variation_id` sea único dentro de una orden. |
| `logistic_type` | Sale de `shipping_details.logistic_type` y puede ser `NULL` (una orden sin envío). |
| Enums | `OrderStatus` y `LogisticType` son vocabulario del dominio (hoy coinciden con los valores de Meli; el adapter los mapea). Un valor desconocido en la respuesta del marketplace es un payload inválido (`failed`, queda visible), y en el query param de `GET /orders` es un 422. |
| Orden del listado | `date_created DESC, id DESC`, determinístico para paginar. |
| Paginación | `page` desde 1, `page_size` entre 1 y 100 (20 por defecto). El body es un **array** de órdenes, y la metadata de paginación va en headers: `X-Total-Count` y `Link` (RFC 8288). **Clamp:** una `page` mayor que la última devuelve la última página con su contenido, nunca una vacía ni un error; el adapter lo resuelve y devuelve la página efectiva en `Page[T].page`, y los links se calculan con esa página, no con la pedida. Un array sin paginar solo se usa para conjuntos acotados por naturaleza (por ejemplo, las publicaciones de un SKU). |
| Fechas y montos | Se respetan las convenciones del setup inicial: fechas en UTC con `to_db_datetime`, montos como `Decimal` en el dominio y `TEXT` en la base. Meli manda los montos como número, y se convierten con `Decimal(str(value))`. |

### Riesgo conocido: lag del worker con el mock

El mock responde cada orden según el `sent` de la **última notificación disparada**, no el de la notificación que se procesa. Si el worker se atrasa respecto de `fire`, puede leer la 491 directamente como `cancelled` sin haberla visto `paid`.

- En la Etapa 1 da igual: el estado final es el mismo.
- En la Etapa 2, "cancelada sin haber estado paga en nuestro sistema" tiene que significar "no hay stock que devolver".

Despertar al worker con el `Event` minimiza ese lag. Lo documentamos en el README.

## Estructura

```
backend/src/
├── shared/
│   ├── exceptions.py                 # + InvalidExternalResponseError
│   └── pagination.py                 # Page[T], last_page(), build_link_header()
├── domain/
│   ├── models/
│   │   ├── orders.py                 # OrderStatus, LogisticType, OrderItem, Order, OrderFilters, UpsertResult
│   │   ├── items.py                  # ItemStatus, ItemVariation, Item
│   │   └── notifications.py          # MarketplaceNotification, QueuedNotification, NotificationStatus, ReceiveResult, ProcessOutcome
│   └── ports/
│       ├── orders_port.py            # OrdersPort: órdenes guardadas por nosotros
│       ├── marketplace_orders_port.py # MarketplaceOrdersPort: órdenes en el marketplace
│       ├── marketplace_items_port.py # MarketplaceItemsPort: publicaciones en el marketplace
│       └── notifications_port.py     # NotificationsPort: cola de notificaciones
├── adapters/
│   ├── meli/
│   │   ├── schemas.py                # modelos Pydantic de las respuestas crudas de Meli
│   │   ├── http.py                   # request compartido: mapeo de errores HTTP a excepciones
│   │   ├── orders_adapter.py         # MeliOrdersAdapter(MarketplaceOrdersPort)
│   │   └── items_adapter.py          # MeliItemsAdapter(MarketplaceItemsPort)
│   └── sqlite/
│       ├── schema.sql                # + orders, order_items, notifications
│       ├── orders_adapter.py         # SqliteOrdersAdapter(OrdersPort)
│       └── notifications_adapter.py  # SqliteNotificationsAdapter(NotificationsPort)
├── services/
│   ├── notifications_service.py      # receive(), process_next() → usa OrdersService
│   └── orders_service.py             # sync_order(), list_orders()
├── workers/
│   └── notifications_worker.py       # loop + wake() + stop()
├── api/pagination.py                 # PaginationParams + headers X-Total-Count y Link
├── api/routes/
│   ├── webhooks.py                   # POST /webhooks/meli
│   └── orders.py                     # GET /orders
└── config/
    ├── settings.py                   # + seller_id, worker_*, notification_*
    └── dependencies.py               # + adapters y servicios por request
```

## Modelos de dominio

```python
class OrderStatus(StrEnum):   # vocabulario del dominio (hoy, los valores de Meli)
    CONFIRMED, PAYMENT_REQUIRED, PAYMENT_IN_PROCESS, PARTIALLY_PAID, PAID,
    PARTIALLY_REFUNDED, PENDING_CANCEL, CANCELLED, INVALID

class LogisticType(StrEnum):
    FULFILLMENT, SELF_SERVICE, CROSS_DOCKING, DROP_OFF, XD_DROP_OFF

class OrderItem(BaseModel):
    item_id: str
    variation_id: int | None
    sku: str | None               # puede faltar (en Meli: seller_custom_field)
    title: str
    quantity: int                 # > 0
    unit_price: Decimal

class Order(BaseModel):
    id: int
    status: OrderStatus
    date_created: datetime
    date_closed: datetime | None  # fecha de pago; None si no está paga (484)
    last_updated: datetime
    total_amount: Decimal
    currency_id: str
    shipping_id: int | None
    logistic_type: LogisticType | None
    items: list[OrderItem]

class OrderFilters(BaseModel):
    status: OrderStatus | None = None
    logistic_type: LogisticType | None = None

class UpsertResult(StrEnum): CREATED, UPDATED, SKIPPED   # SKIPPED = last_updated igual o anterior
```

```python
class Item(BaseModel):              # publicación; la usa la Etapa 2
    id: str
    title: str
    status: ItemStatus              # active, paused, closed, under_review, inactive
    sku: str | None
    available_quantity: int
    variations: list[ItemVariation] # id, sku, available_quantity
```

```python
class MarketplaceNotification(BaseModel):  # el body del webhook; `_id` se mapea con alias
    id: str
    resource: str
    user_id: int
    topic: str
    application_id: int
    attempts: int
    sent: datetime
    received: datetime

class NotificationStatus(StrEnum): PENDING, PROCESSING, DONE, DISCARDED, FAILED

class QueuedNotification(BaseModel): # lo que devuelve claim_next()
    notification: MarketplaceNotification
    status: NotificationStatus
    attempts: int                   # nuestros intentos de procesarla, no los del marketplace

class ReceiveResult(StrEnum): ENQUEUED, DUPLICATE, IGNORED

class ProcessOutcome(BaseModel):    # lo que devuelve process_next(); hace testeable al service
    notification_id: str
    status: NotificationStatus      # el estado en que quedó la notificación
    upsert: UpsertResult | None
    next_attempt_at: datetime | None
    error: str | None
```

## Ports

```python
# Errores de los ports del marketplace: NotFoundError | ExternalAPIError | InvalidExternalResponseError
class MarketplaceOrdersPort(ABC):
    async def get_order(self, order_id: int) -> Order: ...

class MarketplaceItemsPort(ABC):
    async def get_item(self, item_id: str) -> Item: ...

class OrdersPort(ABC):
    async def upsert(self, order: Order) -> UpsertResult: ...
    async def list_orders(self, filters: OrderFilters, page: int, page_size: int) -> Page[Order]: ...  # no `list`: taparía el builtin dentro de la clase

class NotificationsPort(ABC):
    async def enqueue(self, notification: MarketplaceNotification, now: datetime) -> bool: ...  # False si el id ya existe
    async def claim_next(self, now: datetime, lease: timedelta) -> QueuedNotification | None: ...
    async def mark_done(self, notification_id: str, now: datetime) -> None: ...
    async def mark_discarded(self, notification_id: str, now: datetime, reason: str) -> None: ...
    async def schedule_retry(self, notification_id: str, next_attempt_at: datetime, error: str) -> None: ...
    async def mark_failed(self, notification_id: str, now: datetime, error: str) -> None: ...
```

`now` llega siempre por parámetro, así los tests no dependen del reloj.

Convención: un port por entidad de dominio y por rol (`OrdersPort` es nuestra base; `MarketplaceOrdersPort`, el marketplace). "Marketplace" nombra el rol, no el proveedor. Los adapters llevan el proveedor en el nombre (`MeliOrdersAdapter`, `SqliteOrdersAdapter`).

## Esquema (`schema.sql`)

```sql
CREATE TABLE orders (
    id            INTEGER PRIMARY KEY,          -- id de la orden en el marketplace
    status        TEXT    NOT NULL,
    date_created  TEXT    NOT NULL,
    date_closed   TEXT,
    last_updated  TEXT    NOT NULL,
    total_amount  TEXT    NOT NULL,
    currency_id   TEXT    NOT NULL,
    shipping_id   INTEGER,
    logistic_type TEXT
);
CREATE INDEX idx_orders_listing       ON orders (date_created DESC, id DESC);
CREATE INDEX idx_orders_status        ON orders (status);
CREATE INDEX idx_orders_logistic_type ON orders (logistic_type);

CREATE TABLE order_items (
    order_id     INTEGER NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    position     INTEGER NOT NULL,
    item_id      TEXT    NOT NULL,
    variation_id INTEGER,
    sku          TEXT,
    title        TEXT    NOT NULL,
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   TEXT    NOT NULL,
    PRIMARY KEY (order_id, position)
);

CREATE TABLE notifications (
    id                   TEXT    PRIMARY KEY,   -- _id de la notificación
    topic                TEXT    NOT NULL,
    resource             TEXT    NOT NULL,
    user_id              INTEGER NOT NULL,
    application_id       INTEGER NOT NULL,
    marketplace_attempts INTEGER NOT NULL,      -- intentos de entrega del marketplace
    sent                 TEXT    NOT NULL,
    received             TEXT    NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('pending','processing','done','discarded','failed')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TEXT    NOT NULL,
    locked_until    TEXT,
    last_error      TEXT,
    enqueued_at     TEXT    NOT NULL,
    processed_at    TEXT
);
CREATE INDEX idx_notifications_ready ON notifications (status, next_attempt_at);
```

### Estados de una notificación (`NotificationStatus`, en `domain/models/notifications.py`)

| Desde | Hacia | Cuándo |
|---|---|---|
| (no existe) | `pending` | `enqueue` en el webhook |
| `pending` | `processing` | `claim_next`, si `next_attempt_at <= now` |
| `processing` | `done` | fetch y upsert OK (incluye `SKIPPED`) |
| `processing` | `discarded` | `NotFoundError` (la orden no existe) o `resource` que no es `/orders/{id}` |
| `processing` | `pending` | `ExternalAPIError` con `attempts < max`; `next_attempt_at` con backoff |
| `processing` | `failed` | `ExternalAPIError` con `attempts >= max`, `InvalidExternalResponseError` o error inesperado |
| `processing` | `processing` | lease vencido: otro claim la retoma (`attempts + 1`) |

`done`, `discarded` y `failed` son terminales. El `CHECK` de la columna `status` refleja el enum. `ignored` no es un estado de la tabla: esas notificaciones nunca se guardan (es un valor de `ReceiveResult`).

También se saca de la cabecera de `schema.sql` la convención "toda tabla lleva `seller_id`".

### El upsert, en una transacción `BEGIN IMMEDIATE`

1. `SELECT last_updated FROM orders WHERE id = ?`.
2. Si existe y el guardado es `>=` al que llega → `SKIPPED`, sin tocar nada.
3. Si no existe → `INSERT` (`CREATED`); si existe y es anterior → `UPDATE` (`UPDATED`).
4. `DELETE` de los ítems de la orden e `INSERT` de los nuevos.

`BEGIN IMMEDIATE` toma el lock de escritura al empezar, así que leer la versión guardada y escribir son atómicos: dos upserts de la misma orden no se pisan.

### Lecturas consistentes

`list_orders` hace el `COUNT`, el `SELECT` de la página y el de sus ítems dentro de `read_transaction` (nuevo en `database.py`): un `BEGIN` deferred que no toma el lock de escritura y, en WAL, ve un único snapshot. Así el total y la página no se contradicen si entra un upsert en el medio.

### Cola: detalles de implementación

- `claim_next` es un solo `UPDATE ... WHERE id = (SELECT ... ORDER BY enqueued_at, id LIMIT 1) RETURNING ...`: elegir y tomar la notificación es atómico. FIFO por `enqueued_at`.
- `mark_done`, `mark_discarded`, `schedule_retry` y `mark_failed` lanzan `NotFoundError` si el id no existe, en vez de no hacer nada en silencio.

## Servicios

**Regla de capas:** un servicio solo usa los ports de su propia entidad. Lo que cruza dominios va de servicio a servicio, y cada uno baja "recto" a sus adapters. Por eso `NotificationsService` no toca los ports de órdenes: llama a `OrdersService.sync_order`.

### `NotificationsService(notifications, orders_service, seller_id, max_attempts, retry_base, lease, clock, wake_worker)`

**`receive(notification: MarketplaceNotification) -> ReceiveResult`**
- `topic != "orders_v2"` → `IGNORED`.
- `user_id != seller_id` → `IGNORED`.
- `notifications.enqueue(...)`: `True` → `wake_worker()` y `ENQUEUED`; `False` → `DUPLICATE`.

**`process_next() -> ProcessOutcome | None`**
1. `claim_next(now, lease)`: `None` → devuelve `None`.
2. Parsea `resource` con `^/orders/(\d+)$`. Si no matchea → `mark_discarded`.
3. `orders_service.sync_order(id)` → `mark_done`. Devuelve `DONE` con el `UpsertResult`.
4. Según el error que propague `sync_order` (qué hacer con él es estado de la notificación, así que se decide acá):
   - `NotFoundError` → `mark_discarded` (`DISCARDED`).
   - `ExternalAPIError`: si `attempts < max_attempts` → `schedule_retry` con backoff (`PENDING` y `next_attempt_at`). Si no → `mark_failed` (`FAILED`).
   - `InvalidExternalResponseError` o cualquier otra excepción → `mark_failed` y log con traceback (`FAILED`).
5. El `error` que queda en la notificación y en el `ProcessOutcome` es `"<Excepción>: <mensaje>"`.

`max_attempts` cuenta claims: con 5, los intentos 1 a 4 reintentan (2 s, 4 s, 8 s, 16 s) y el 5 falla. `asyncio.CancelledError` no se atrapa (es `BaseException`): si el worker se cancela a mitad, la notificación queda en `processing` y la retoma el lease.

### `OrdersService(marketplace_orders, orders)`

- `sync_order(order_id) -> UpsertResult`: `marketplace_orders.get_order` → `orders.upsert`. Propaga los errores del marketplace sin interpretarlos.
- `list_orders(filters, page, page_size)` solo delega. Por la skill, no se testea en el service: lo cubre el test del adapter.

## Worker (`src/workers/notifications_worker.py`)

```python
class NotificationsWorker:
    def __init__(self, poll_interval, stop_timeout=10): ...
    def start(self, process_next) -> None  # crea la asyncio.Task
    def wake(self) -> None                 # event.set(); no bloquea
    async def stop(self) -> None           # flag + event.set() + espera la task; si pasa stop_timeout, la cancela

    async def _run(self, process_next):
        while not stopping:
            event.clear()                  # antes de procesar: un wake() que llega en el medio no se pierde
            try:
                outcome = await process_next()
            except Exception:
                log; outcome = None        # el loop nunca muere; el lease devuelve la notificación a la cola
            if outcome is None:
                await wait_for(event.wait(), poll_interval)
```

- `start` recibe `process_next` en vez del servicio: el servicio necesita `worker.wake` en su constructor, así que primero se crea el worker, después el servicio, y recién ahí se arranca.
- **El worker no tiene tests** (decisión del usuario): no entra en las carpetas que permite la skill. Se verifica de punta a punta en el paso 6.
- El `lifespan` abre una conexión dedicada para el worker y arma el service con los adapters reales y `app.state.http`.
- La composición (qué adapter va en cada port) vive en `config/dependencies.py`: `build_orders_service` y `build_notifications_service`, que usan tanto las dependencias por request como el `lifespan`.
- Arranca el worker después de `reset_database` y lo detiene antes de cerrar el cliente http y la conexión.
- `app.state.notifications_worker` queda disponible para que la dependencia del webhook pase `wake_worker=worker.wake`.

## Rutas

### `POST /webhooks/meli`

- Body: `MarketplaceNotification`. Si es inválido, 422 automático de FastAPI.
- Responde `200 {"result": "enqueued" | "duplicate" | "ignored"}`.
- Flujo dentro del mismo request de Meli:
  1. FastAPI valida el body; si es inválido, 422.
  2. `receive()` filtra el topic y el vendedor (`ignored`, sin escribir nada), o hace el `INSERT` en `notifications` y el commit (`enqueued` o `duplicate`).
  3. `wake_worker()` despierta al worker sin esperarlo.
  4. Recién ahí sale el 200, como respuesta al POST de Meli.

  El procesamiento (fetch y upsert) pasa después, fuera del request: su resultado no cambia la respuesta. Si el `INSERT` falla, el request termina en 500 y Meli reintenta.

### `GET /orders`

- Query params: `status: OrderStatus | None`, `logistic_type: LogisticType | None`, `page: int = 1 (>=1)`, `page_size: int = 20 (1..100)`.
- Responde `200` con un **array** de `Order` (ítems embebidos, fechas en UTC ISO-8601) y los headers de paginación:

  ```
  GET /orders?status=confirmed&page=2&page_size=50

  200 OK
  X-Total-Count: 342
  Link: </orders?status=confirmed&page=1&page_size=50>; rel="first",
        </orders?status=confirmed&page=1&page_size=50>; rel="prev",
        </orders?status=confirmed&page=3&page_size=50>; rel="next",
        </orders?status=confirmed&page=7&page_size=50>; rel="last"
  ```

- Reglas de los links:
  - `last = max(1, ceil(total / page_size))`. Con `total = 0`, la única página es la 1 y el body es `[]`.
  - `first` y `last` van siempre. `prev` solo si la página efectiva es mayor a 1, y `next` solo si es menor que `last`.
  - URLs relativas, que conservan los filtros del request (`status`, `logistic_type`) y solo cambian `page` y `page_size`.
- Se arma en `src/api/pagination.py`:
  - `PaginationParams`: dependencia con `page` y `page_size` validados.
  - `set_pagination_headers(response, request, page)`: recibe el `Page[T]` del service, escribe `X-Total-Count` y `Link`, y la ruta devuelve `page.items`.
  - El cálculo no vive acá: está en funciones puras de `src/shared/pagination.py` (`last_page` y `build_link_header`), testeadas en `tests/shared/test_pagination.py`. Es una excepción acotada a la skill, que ya quedó documentada en ella. `src/api/pagination.py` solo lee el request y escribe los headers.

  Es representación HTTP: el dominio y los ports siguen usando `Page[T]`.
- Cuando se agregue CORS para el front (Etapa 5), hay que exponer `X-Total-Count` y `Link` en `Access-Control-Expose-Headers`, o el navegador no los deja leer.

## Settings nuevas (`.env.example`)

`SELLER_ID` es obligatoria, sin default: un id equivocado haría ignorar todas las notificaciones sin que nada falle. Las demás tienen default y validación (`> 0`).

```
SELLER_ID=468424240
WORKER_POLL_INTERVAL_SECONDS=1
NOTIFICATION_MAX_ATTEMPTS=5
NOTIFICATION_RETRY_BASE_SECONDS=2
NOTIFICATION_LEASE_SECONDS=30
```

## Tests (según la skill `testing`)

### `tests/adapters/meli/` (respx) ✅

Las fixtures JSON se copian de `meli-challenge-fixtures`:
- `order_single_item.json` (481),
- `order_same_sku_two_items.json` (483),
- `order_without_sku.json` (492),
- `order_not_paid.json` (484, sin `date_closed`),
- `item_with_variations.json`,
- `item_without_variations.json`,
- `order_missing_status.json` (481 sin `status`) y `order_unknown_status.json` (481 con `status: on_hold`).

Tests de `get_order`:
- `test_get_order_when_order_exists_returns_order`: 481, `EXPECTED` completo.
- `test_get_order_when_order_has_two_items_with_same_sku_returns_all_items`: 483.
- `test_get_order_when_item_has_no_sku_returns_item_with_null_sku`: 492.
- `test_get_order_when_order_is_not_paid_returns_null_date_closed`: 484.
- `test_get_order_when_api_returns_404_raises_not_found_error`.
- `test_get_order_when_api_returns_500_raises_external_api_error`.
- `test_get_order_when_api_returns_429_raises_external_api_error`.
- `test_get_order_when_request_times_out_raises_external_api_error`.
- `test_get_order_when_connection_fails_raises_external_api_error`.
- `test_get_order_when_api_returns_401_raises_invalid_external_response_error`.
- `test_get_order_when_body_is_not_json_raises_invalid_external_response_error`.
- `test_get_order_when_payload_misses_a_field_raises_invalid_external_response_error`.
- `test_get_order_when_status_is_unknown_raises_invalid_external_response_error`.

`test_orders_adapter.py` (`MeliOrdersAdapter.get_order`) y `test_items_adapter.py` (`MeliItemsAdapter.get_item`: el ítem con variaciones, el ítem sin variaciones, 404 y 500).

### `tests/adapters/sqlite/` ✅

Se carga `initial-test-data.sql` con:
- 8 órdenes (101 a 108) con combinaciones de `status` y `logistic_type`, para cubrir los 8 escenarios de paginación con `PAGE_SIZE = 2`. Incluye una con dos ítems del mismo SKU, una sin SKU, una sin `date_closed`, una con montos con centavos y una sin envío (`logistic_type` NULL),
- sus ítems,
- notificaciones en cada estado: `pending` lista, `pending` con `next_attempt_at` futuro, `processing` con lease vencido, `processing` con lease vigente, `done`.

Los escenarios 4 y 8 ("segunda página fuera de rango") se prueban pidiendo una página muy posterior a la última (99), porque sin filtros el dataset tiene más de `PAGE_SIZE` órdenes.

**Conflicto con la skill:** el escenario 1 de paginación ("sin filtros, sin resultados") no se puede dar con un dataset fijo no vacío, porque no hay un scope obligatorio como en el proyecto de origen de la skill. Lo resolvemos con una fixture `empty_connection`, que crea solo el schema. No inserta nada en Arrange, así que no rompe la regla.

`test_orders_adapter.py`:
- Upsert:
  - `when_order_is_new_returns_created`: verifica la fila con todas las columnas y cada ítem.
  - `when_last_updated_is_newer_returns_updated`: status nuevo e ítems reemplazados; cuenta los ítems viejos (0) y los nuevos.
  - `when_last_updated_is_older_returns_skipped`: la fila queda con los valores originales.
  - `when_last_updated_is_equal_returns_skipped`.
- `list_orders`:
  - los 8 escenarios de paginación (sin filtro / filtro por `status`),
  - filtro solo por `logistic_type`,
  - filtro por los dos,
  - verificación de que los ítems vuelven embebidos y en orden.

`test_notifications_adapter.py`:
- Enqueue: nueva (`True`, fila `pending` con `attempts=0`) y duplicada (`False`, una sola fila).
- `claim_next`:
  - devuelve la `pending` más vieja lista, que pasa a `processing` con `attempts+1` y `locked_until`,
  - saltea las de `next_attempt_at` futuro,
  - retoma una `processing` con lease vencido,
  - devuelve `None` si no hay ninguna lista.
- `mark_done`, `mark_discarded`, `schedule_retry` y `mark_failed`: cada uno verifica todas las columnas que escribe, y tiene su test de id inexistente (`NotFoundError`).

### `tests/shared/test_pagination.py` (funciones puras) ✅

- `last_page`: sin resultados → 1; `total` múltiplo de `page_size`; con resto → redondea para arriba.
- `build_link_header`:
  - página del medio → los cuatro links (el ejemplo de 342 resultados),
  - primera página → sin `prev`,
  - última página → sin `next`,
  - sin resultados → `first` y `last` en la página 1,
  - varios filtros → los conserva y reemplaza `page` y `page_size`,
  - página posterior a la última → `ValueError` (los links se calculan con la página ya clampeada).

### `tests/services/test_notifications_service.py` (AsyncMock con spec) ✅

- `receive`:
  - `orders_v2` nueva → `ENQUEUED`,
  - duplicada → `DUPLICATE`,
  - `topic=items` → `IGNORED`,
  - `topic=questions` → `IGNORED`,
  - otro `user_id` → `IGNORED`.
- `process_next`:
  - sin pendientes → `None`,
  - happy path → `DONE` con `CREATED`,
  - orden vieja → `DONE` con `SKIPPED`,
  - `NotFoundError` → `DISCARDED`,
  - `resource` inválido → `DISCARDED`,
  - `ExternalAPIError` en el intento 1 → `PENDING` con `next_attempt_at = now + base`,
  - `ExternalAPIError` en el intento 3 → `now + base*4`,
  - `ExternalAPIError` en el intento `max` → `FAILED`,
  - `InvalidExternalResponseError` → `FAILED`,
  - excepción inesperada en `sync_order` → `FAILED`.

### `tests/services/test_orders_service.py` ✅

- `sync_order`: orden nueva → `CREATED`; versión guardada más nueva → `SKIPPED`; `NotFoundError` y `ExternalAPIError` se propagan.

Los tests de `NotificationsService` mockean `OrdersService` (`AsyncMock(spec=OrdersService)`), no los ports de órdenes.

Comando: `cd backend && pytest`.

## Pasos (cada uno queda sin commitear, para que lo revise y lo commitee el usuario)

1. ✅ **Dominio:**
   - `Page[T]`, `InvalidExternalResponseError` (y su 502 en `error_handlers`),
   - los modelos y los ports (por entidad de dominio, agnósticos al proveedor).
2. ✅ **Adapter de Meli:** `schemas.py`, `http.py`, `orders_adapter.py` e `items_adapter.py`, con sus fixtures JSON y tests.
3. ✅ **Adapters de SQLite:**
   - `schema.sql`, `initial-test-data.sql` y `empty_connection`,
   - `SqliteOrdersAdapter` y `SqliteNotificationsAdapter`, con sus tests.
4. ✅ **Servicios:** `NotificationsService` y `OrdersService` (`sync_order` y `list_orders`), con sus tests.
5. ✅ **Worker y API:**
   - el worker, el `lifespan`, las settings y `.env.example`,
   - las dependencias y las rutas `webhooks` y `orders`.
6. ✅ **Verificación manual y docs:**
   - `python mock_meli.py serve`, `uvicorn main:app --port 3000` y `python mock_meli.py fire --url http://127.0.0.1:3000/webhooks/meli --delay 0.2`, siempre con el Python de `backend/.venv` y con `backend/.env` creado desde `.env.example`.
   - Usar `127.0.0.1` y no `localhost` en `fire`: en Windows, el cliente prueba primero IPv6 (`::1`) y uvicorn solo escucha en IPv4, así que cada notificación pierde unos 2 s (medido: 52,4 s con `localhost` contra 5,7 s con `127.0.0.1` para las 23).
   - ✅ Verificado, primero con el mock en el puerto 8081 y después en el 8080, y también por el usuario. Los 23 POST respondieron 200; 17 entraron a la cola (3 duplicadas y 3 de otros topics no) y todo dio lo esperado, incluida la 491 como `cancelled` y el clamp de `page=99`. Un `status` inválido da 422.
   - Resultado esperado de `GET /orders`:
     - `total = 15`,
     - por `status`: `paid` 13, `confirmed` 1 (484), `cancelled` 1 (491),
     - por `logistic_type`: `self_service` 8, `cross_docking` 4, `drop_off` 2, `fulfillment` 1,
     - la 599999 queda `discarded` en `notifications`.
   - ✅ Fila "Vendedores" del plan inicial actualizada.
   - ✅ README con lo de la Etapa 1: cómo correrlo (venv, `.env`, `127.0.0.1` en `fire`, `curl.exe` en PowerShell), API, arquitectura, decisiones, lo flojo y lo pendiente. Cada etapa lo extiende.

## Para después (no entra en esta etapa)

- Un test end-to-end que reproduzca `notifications.jsonl` contra los fixtures (Etapa 4).
- Un endpoint de observabilidad de la cola (`GET /notifications?status=failed`) y reprocesar las `failed` a mano.
- Validar la autenticidad del webhook: Meli no firma las notificaciones, así que habría que restringir por IP de origen.
