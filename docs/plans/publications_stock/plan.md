# Plan: Etapa 2 — Stock compartido entre publicaciones

## Objetivo

- Al arrancar, cargar `items.json` y `stock.json` y construir la relación SKU → publicaciones/variaciones.
- Cuando una orden pasa a `paid`, descontar stock por SKU. Si un SKU llega a 0, pausar sus variaciones (y la publicación, si no le queda ninguna activa). Si una orden paga se cancela, devolver el stock y reactivar lo que pausamos.
- Una orden paga sin stock suficiente no descuenta nada y genera una alerta que requiere atención.
- `GET /stock/{sku}`, `GET /items` y `GET /alerts`.

**Fuera de alcance:** la cola de despacho (Etapa 3) y sincronizar las pausas con Meli (ver "Para después").

## Decisiones

| Tema | Decisión |
|---|---|
| Modelo SKU ↔ publicaciones | Tres tablas: `products` (un SKU y su stock), `publications` y `variations`. La variación tiene FK a la publicación (`publication_id`) y FK al producto (`product_id`, nullable). `products` tiene un `id` propio como PK y `sku` UNIQUE: si el vendedor renombra un SKU, cambia una sola fila. El `id` no sale de los adapters: el dominio y la API hablan en SKU, y el adapter traduce con un join. Una publicación tiene N variaciones; un SKU tiene N variaciones en distintas publicaciones. |
| Publicación sin variaciones | Se modela como una publicación con **una variación sintética**: `marketplace_variation_id` NULL y el SKU del ítem. Así toda la lógica de pausas trabaja siempre sobre variaciones. |
| SKU de una variación | El `seller_custom_field` de la variación. En un ítem sin variaciones, el del ítem. El SKU a nivel ítem de una publicación con variaciones se ignora (en los fixtures siempre es `null`). |
| Nombres | `products` y no `items`: en Meli un *item* es una publicación. El modelo de dominio `Item` pasa a llamarse `Publication` y el port `MarketplaceItemsPort` pasa a `MarketplacePublicationsPort`, para que el vocabulario del dominio sea uno solo. El endpoint sigue siendo `GET /items`, como pide el enunciado. |
| Fuente de la carga | Los archivos `items.json` y `stock.json`, con rutas en settings. Se leen con adapters de archivo que implementan ports (`MarketplacePublicationsPort` y `WarehouseStockPort`). |
| `available_quantity` de las publicaciones | Se ignora. La fuente de verdad del stock es `stock.json` (lo dice el README de los fixtures). |
| `as_of` de `stock.json` | Es la hora del conteo y se guarda por producto (`products.counted_at`). Una línea de orden solo descuenta si `date_closed > counted_at`: lo pagado antes ya está restado en el conteo. Caso: la 494 (pagada el 19/10 22:30 -04:00, antes del `as_of` del 20/10 06:00 -03:00). |
| SKU sin stock en `stock.json` | Si una variación tiene un SKU que no está en `stock.json`, se crea el producto con stock 0 y `counted_at = as_of`, y su variación arranca pausada. Queda un warning en el log. |
| `seller_id` de los archivos | Si el `seller_id` de `stock.json` no coincide con `SELLER_ID`, el arranque falla: es el depósito de otro vendedor. El `seller_id` de cada ítem no se valida: obligaría a sumarlo a `Publication` solo para esto, y `SELLER_ID` se usa para filtrar, no para validar el catálogo. |
| SKU de una línea de orden | El `sku` de la línea (`seller_custom_field` en Meli), que es lo que Meli informa como vendido. Las líneas de una orden se **agregan por SKU** antes de validar (la 483 son dos publicaciones distintas con REM-NEG-M: se valida y descuenta REM-NEG-M ×2). |
| Todo o nada | Si alguno de los SKUs de la orden no alcanza, no se descuenta ninguno. |
| Stock nunca negativo | Lo garantiza `StockService`: lee el stock, valida y recién ahí descuenta. Además: (1) el adapter escribe con `UPDATE ... WHERE sku = ? AND stock = <leído>`, que es control de concurrencia (igual que `last_updated` en órdenes), no una regla de negocio. Si no matchea lanza `ConflictError` y el servicio relee y revalida, hasta 3 veces. (2) `CHECK (stock >= 0)` en el schema, como invariante de integridad: solo salta si el servicio tiene un bug. Hoy un solo worker escribe stock y procesa de a una orden, así que (1) es la red para cuando haya más de uno. |
| Stock insuficiente | Es un resultado de negocio, no un error: la orden se guarda con el status de Meli (`paid`), no descuenta nada, queda con `stock_status = insufficient` y se crea una alerta. La notificación queda `done`. No se usa `invalid` (es un status de Meli) ni un 409 (no hay request HTTP que lo reciba: la orden llega por el worker). |
| Reevaluación | Si llega una versión nueva de una orden `paid` que todavía no descontó (por ejemplo, quedó `insufficient`), se vuelve a evaluar. Si ahora alcanza, descuenta y resuelve la alerta. |
| Devolución de stock | Un ledger, `stock_movements(order_id, sku, kind, quantity)` con `kind` `sale` o `return` y `UNIQUE(order_id, sku, kind)`. Al cancelar se devuelve exactamente lo que se descontó para esa orden y todavía no se devolvió. No se usa un historial de status: devolvería stock que nunca se descontó (una orden paga sin stock que después se cancela, o una fulfillment). La constraint hace idempotente cada movimiento. |
| Fulfillment | `logistic_type = fulfillment` no toca stock (`stock_status = fulfillment`), ni al pagar ni al cancelar. Se decide por orden. |
| Líneas sin SKU | No mueven stock y su publicación nunca se pausa (MLA…8, la 492). Se decide **por línea**: en una orden mixta se descuentan solo las líneas con SKU. Si ninguna línea tiene SKU, `stock_status = untracked`. A diferencia de fulfillment, la orden sí entra en la cola de despacho de la Etapa 3: el producto está en el depósito del vendedor, solo que no sabemos cuál es. |
| Pausa | Al llegar un SKU a 0 se pausan **sus variaciones** (`paused`, motivo `out_of_stock`). La publicación pasa a `paused` (motivo `out_of_stock`) solo si estaba `active` y no le queda ninguna variación activa. Caso: ZAP-42 en 0 pausa MLA…6 entera (solo vende ZAP-42), pero MLA…5 sigue activa por ZAP-43. |
| Reactivación | Cuando un SKU pasa de 0 a más de 0, se reactivan solo las variaciones y publicaciones pausadas con motivo `out_of_stock`. Lo pausado por otro motivo (en el archivo, o en Meli) no se toca. |
| Pausar en Meli | Solo en nuestra base. En producción sería un `PUT /items/{id}` a Meli; el mock no tiene endpoints de escritura. Se documenta en el README. |
| `stock_status` de la orden | Columna nuestra en `orders`, separada del `status` de Meli. Valores: `none` (no hay efecto: no está paga, o se canceló sin haber descontado), `deducted`, `returned`, `insufficient`, `fulfillment`, `untracked`, `counted_in_snapshot`. El upsert no la toca; la escribe `OrdersService` con lo que devuelve `StockService`. La va a usar la Etapa 3 para decidir qué entra a la cola. |
| Alertas | Tabla `alerts`: `order_id`, `type` (`insufficient_stock`), `info` (JSON con cada SKU faltante: pedido y disponible), `created_at`, `resolved_at`. `UNIQUE(order_id, type)`: reprocesar la orden no duplica la alerta (la 485 llega tres veces). Se resuelve sola si la orden se cancela o si una reevaluación logra descontar. |
| Quién gana con stock escaso | La primera orden que se procesa, no la que se pagó antes (la 486 llega antes que la 485 y se lleva la última BOT-500). |
| Otros status | `confirmed`, `payment_required`, etc. no tocan stock. `partially_refunded` y `pending_cancel` tampoco: el stock se devuelve recién con `cancelled`. |
| Dependencias entre servicios | `OrdersService → StockService → PublicationsService` y `StockService → AlertsService`. Sin ciclos: la carga inicial la orquesta `StockService`, que le pasa a `PublicationsService` qué SKUs están en 0. |
| Worker | Se mantiene el de la Etapa 1. Es una tarea asyncio en el mismo hilo que procesa una notificación por vez, así que es el único que escribe stock y lo hace en serie. |

## Estructura

```
backend/src/
├── domain/
│   ├── models/
│   │   ├── publications.py           # (antes items.py) PublicationStatus, VariationStatus, PauseReason, Variation, Publication
│   │   ├── stock.py                  # Product, StockMovement, MovementKind, StockSnapshot, StockOutcome
│   │   ├── alerts.py                 # AlertType, StockShortage, Alert, AlertFilters
│   │   └── orders.py                 # + OrderStockStatus, Order.stock_status, SyncResult
│   └── ports/
│       ├── marketplace_publications_port.py  # (antes marketplace_items_port.py) + list_publications()
│       ├── warehouse_stock_port.py           # WarehouseStockPort: el conteo del depósito
│       ├── stock_port.py                     # StockPort: products + stock_movements
│       ├── publications_port.py              # PublicationsPort: publications + variations
│       ├── alerts_port.py                    # AlertsPort
│       └── orders_port.py                    # + set_stock_status()
├── adapters/
│   ├── files/
│   │   ├── publications_adapter.py   # MeliPublicationsFileAdapter(MarketplacePublicationsPort): lee items.json
│   │   └── warehouse_stock_adapter.py # JsonWarehouseStockAdapter(WarehouseStockPort): lee stock.json
│   ├── meli/
│   │   ├── schemas.py                # MeliItem.to_domain() -> Publication (con la variación sintética)
│   │   └── publications_adapter.py   # (antes items_adapter.py) MeliPublicationsAdapter: + GET /items
│   └── sqlite/
│       ├── schema.sql                # + products, stock_movements, publications, variations, alerts, orders.stock_status
│       ├── stock_adapter.py          # SqliteStockAdapter(StockPort)
│       ├── publications_adapter.py   # SqlitePublicationsAdapter(PublicationsPort)
│       ├── alerts_adapter.py         # SqliteAlertsAdapter(AlertsPort)
│       └── orders_adapter.py         # + set_stock_status, stock_status en el listado
├── services/
│   ├── stock_service.py              # load_initial_stock(), apply_order(), get_sku()
│   ├── publications_service.py       # fetch_catalog(), save_catalog(), pause_sku(), reactivate_sku(), list_by_sku(), list_publications()
│   ├── alerts_service.py             # raise_insufficient_stock(), resolve_for_order(), list_alerts()
│   └── orders_service.py             # sync_order() aplica el stock y devuelve SyncResult
├── api/routes/
│   ├── stock.py                      # GET /stock/{sku}
│   ├── items.py                      # GET /items
│   └── alerts.py                     # GET /alerts
└── config/
    ├── settings.py                   # + items_file_path, stock_file_path
    └── dependencies.py               # + builders de los servicios nuevos
```

`shared/exceptions.py` suma `ConflictError` (409 en `error_handlers`).

## Modelos de dominio

```python
class PublicationStatus(StrEnum): ACTIVE, PAUSED, CLOSED, UNDER_REVIEW, INACTIVE   # (antes ItemStatus)
class VariationStatus(StrEnum): ACTIVE, PAUSED
class PauseReason(StrEnum): OUT_OF_STOCK      # solo reactivamos lo que pausamos nosotros

class Variation(BaseModel):
    marketplace_variation_id: int | None      # None = variación sintética de un ítem sin variaciones
    sku: str | None                           # None = sin control de stock
    status: VariationStatus
    paused_reason: PauseReason | None

class Publication(BaseModel):
    id: str                                   # MLA…
    title: str
    status: PublicationStatus
    paused_reason: PauseReason | None
    variations: list[Variation]               # min_length=1
```

```python
class Product(BaseModel):
    sku: str
    stock: int                                # >= 0
    counted_at: AwareDatetime                 # as_of del conteo

class MovementKind(StrEnum): SALE, RETURN

class StockMovement(BaseModel):
    order_id: int
    sku: str
    kind: MovementKind
    quantity: int                             # > 0; el signo lo da kind
    created_at: AwareDatetime

class StockSnapshot(BaseModel):               # lo que devuelve WarehouseStockPort
    seller_id: int
    as_of: AwareDatetime
    quantities: dict[str, int]                # sku -> stock, >= 0

class StockOutcome(BaseModel):                # lo que devuelve StockService.apply_order
    stock_status: OrderStockStatus
    movements: list[StockMovement]            # los que registró esta llamada
    paused_skus: list[str]
    reactivated_skus: list[str]
    alert: Alert | None                       # la alerta creada o resuelta
```

```python
class OrderStockStatus(StrEnum):
    NONE, DEDUCTED, RETURNED, INSUFFICIENT, FULFILLMENT, UNTRACKED, COUNTED_IN_SNAPSHOT

class Order(BaseModel):
    ...                                       # lo de la Etapa 1
    stock_status: OrderStockStatus = OrderStockStatus.NONE   # nuestro; el marketplace no lo trae

class SyncResult(BaseModel):                  # lo que devuelve OrdersService.sync_order
    upsert: UpsertResult
    stock_status: OrderStockStatus | None     # None si fue SKIPPED (no se evaluó)
```

```python
class AlertType(StrEnum): INSUFFICIENT_STOCK

class StockShortage(BaseModel):
    sku: str
    requested: int
    available: int                            # 0 si el SKU no existe

class Alert(BaseModel):
    id: int
    order_id: int
    type: AlertType
    info: list[StockShortage]                 # columna `info`, JSON
    created_at: AwareDatetime
    resolved_at: AwareDatetime | None

class AlertFilters(BaseModel):
    resolved: bool | None = None
```

`ProcessOutcome` cambia `upsert: UpsertResult | None` por `sync: SyncResult | None`.

## Ports

```python
class MarketplacePublicationsPort(ABC):        # (antes MarketplaceItemsPort)
    async def get_publication(self, publication_id: str) -> Publication: ...
    async def list_publications(self) -> list[Publication]: ...   # el catálogo completo del vendedor

class WarehouseStockPort(ABC):
    async def get_snapshot(self) -> StockSnapshot: ...

class StockPort(ABC):
    async def create_products(self, products: list[Product]) -> None: ...
    async def find_products(self, skus: list[str]) -> dict[str, Product]: ...   # los que existen
    async def get_product(self, sku: str) -> Product: ...                        # NotFoundError
    async def find_movements(self, order_id: int) -> list[StockMovement]: ...
    async def record_movements(
        self, movements: list[StockMovement], expected_stock: dict[str, int]
    ) -> list[Product]: ...
        # En una transacción: inserta los movimientos y aplica cada delta con
        # `WHERE stock = expected`. ConflictError si algún stock cambió. Devuelve los productos actualizados.

class PublicationsPort(ABC):
    async def create_publications(self, publications: list[Publication]) -> None: ...
    async def find_by_sku(self, sku: str) -> list[Publication]: ...   # con todas sus variaciones
    async def update_statuses(self, publications: list[Publication]) -> None: ...
        # status y paused_reason de la publicación y de sus variaciones
    async def list_publications(self, page: int, page_size: int) -> Page[Publication]: ...

class AlertsPort(ABC):
    async def create(self, order_id: int, alert_type: AlertType, info: list[StockShortage], now: datetime) -> Alert: ...
        # si ya existe para (order_id, alert_type), la deja como está y la devuelve
    async def resolve(self, order_id: int, alert_type: AlertType, now: datetime) -> Alert | None: ...
        # None si no había una abierta
    async def list_alerts(self, filters: AlertFilters, page: int, page_size: int) -> Page[Alert]: ...

class OrdersPort(ABC):
    ...                                        # lo de la Etapa 1
    async def set_stock_status(self, order_id: int, stock_status: OrderStockStatus) -> None: ...
```

## Esquema (`schema.sql`)

```sql
-- orders suma:
    stock_status TEXT NOT NULL DEFAULT 'none'
        CHECK (stock_status IN ('none','deducted','returned','insufficient',
                                'fulfillment','untracked','counted_in_snapshot'))

CREATE TABLE products (
    id         INTEGER PRIMARY KEY,         -- nuestro; no sale del adapter
    sku        TEXT    NOT NULL UNIQUE,
    stock      INTEGER NOT NULL CHECK (stock >= 0),
    counted_at TEXT    NOT NULL                 -- as_of del conteo del depósito
);

CREATE TABLE stock_movements (
    id         INTEGER PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders (id),
    product_id INTEGER NOT NULL REFERENCES products (id),
    kind       TEXT    NOT NULL CHECK (kind IN ('sale', 'return')),
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    created_at TEXT    NOT NULL,
    UNIQUE (order_id, product_id, kind)
);

CREATE TABLE publications (
    id            TEXT PRIMARY KEY,             -- MLA…
    title         TEXT NOT NULL,
    status        TEXT NOT NULL
        CHECK (status IN ('active','paused','closed','under_review','inactive')),
    paused_reason TEXT CHECK (paused_reason IN ('out_of_stock'))
);

CREATE TABLE variations (
    id                       INTEGER PRIMARY KEY,   -- nuestro
    publication_id           TEXT    NOT NULL REFERENCES publications (id),
    marketplace_variation_id INTEGER,                -- NULL en la variación sintética
    product_id               INTEGER REFERENCES products (id),  -- NULL = sin control de stock
    status                   TEXT    NOT NULL CHECK (status IN ('active', 'paused')),
    paused_reason            TEXT    CHECK (paused_reason IN ('out_of_stock'))
);
-- IFNULL: en un índice UNIQUE dos NULL no chocan, y una publicación tiene una sola sintética.
CREATE UNIQUE INDEX ux_variations_marketplace_id
    ON variations (publication_id, IFNULL(marketplace_variation_id, -1));
CREATE INDEX idx_variations_product ON variations (product_id);

CREATE TABLE alerts (
    id          INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders (id),
    type        TEXT    NOT NULL CHECK (type IN ('insufficient_stock')),
    info        TEXT    NOT NULL,               -- JSON: [{"sku", "requested", "available"}]
    created_at  TEXT    NOT NULL,
    resolved_at TEXT,
    UNIQUE (order_id, type)
);
CREATE INDEX idx_alerts_listing ON alerts (created_at DESC, id DESC);
```

## Servicios

### `StockService(stock, warehouse_stock, publications_service, alerts_service, seller_id, clock)`

Usa solo los ports de stock (`StockPort` y `WarehouseStockPort`). El catálogo lo lee y lo guarda `PublicationsService`, dueño de los ports de publicaciones.

**`load_initial_stock() -> InitialStockLoad`** (lo llama el `lifespan` después de `reset_database`; devuelve los productos, los SKUs en 0 y las publicaciones guardadas, para poder testearlo por su resultado)
1. `warehouse_stock.get_snapshot()`. Si su `seller_id` no es `SELLER_ID` → `InvalidExternalResponseError` y el arranque falla (antes de leer el catálogo).
2. `publications_service.fetch_catalog()`.
3. Los SKUs de las variaciones que no están en el snapshot se crean con stock 0 (warning).
4. `stock.create_products(...)` con `counted_at = as_of`.
5. `publications_service.save_catalog(publications, out_of_stock_skus)`.

**`apply_order(order: Order) -> StockOutcome`** (lo llama `OrdersService` cuando el upsert fue `CREATED` o `UPDATED`)
- `paid`:
  1. `fulfillment` → `FULFILLMENT`.
  2. Líneas con SKU; si no hay ninguna → `UNTRACKED`.
  3. Se descartan las líneas cuyo producto tiene `counted_at >= date_closed`. Si no queda ninguna → `COUNTED_IN_SNAPSHOT`.
  4. Si ya hay una `sale` de esta orden en el ledger → `DEDUCTED` sin movimientos nuevos.
  5. Agrega cantidades por SKU y lee los productos. Si algún SKU no existe o no alcanza → `alerts_service.raise_insufficient_stock` y `INSUFFICIENT`, sin descontar nada.
  6. `stock.record_movements` con las `sale` y el stock leído como esperado. Si da `ConflictError`, vuelve al paso 5 (hasta 3 intentos).
  7. Por cada SKU que quedó en 0 → `publications_service.pause_sku`.
  8. `alerts_service.resolve_for_order` (por si venía de `insufficient`) → `DEDUCTED`.
- `cancelled`:
  1. `alerts_service.resolve_for_order` (ya no requiere atención).
  2. Las `sale` de la orden sin su `return`. Si no hay ninguna: `RETURNED` si ya estaban devueltas, `NONE` si nunca descontó.
  3. `stock.record_movements` con las `return` (mismo control de conflicto).
  4. Por cada SKU que pasó de 0 a más de 0 → `publications_service.reactivate_sku` → `RETURNED`.
- Cualquier otro status → `NONE`.

**`get_sku(sku) -> SkuStock`**: `stock.get_product(sku)` (`NotFoundError` → 404) y `publications_service.list_by_sku(sku)`. `SkuStock(sku, stock, counted_at, publications)` es un modelo nuevo en `domain/models/stock.py`.

### `PublicationsService(publications, marketplace_publications)`

- `fetch_catalog() -> list[Publication]`: `marketplace_publications.list_publications()`. Solo delega.

- `save_catalog(publications, out_of_stock_skus)`: pausa (motivo `out_of_stock`) las variaciones de esos SKUs y las publicaciones activas que quedan sin variaciones activas, y las guarda.
- `pause_sku(sku) -> list[Publication]`: aplica la regla de pausa a las publicaciones de `find_by_sku` y guarda solo las que cambiaron. Devuelve las cambiadas.
- `reactivate_sku(sku) -> list[Publication]`: la regla de reactivación, igual.
- `list_by_sku` y `list_publications` solo delegan (no se testean en el service).

### `AlertsService(alerts, clock)`

- `raise_insufficient_stock(order_id, shortages) -> Alert` y `resolve_for_order(order_id) -> Alert | None`: delegan con `now` y el tipo.
- `list_alerts(filters, page, page_size)`: delega.

### `OrdersService(marketplace_orders, orders, stock_service)`

**`sync_order(order_id) -> SyncResult`**: `get_order` → `upsert`. Si fue `SKIPPED` → `SyncResult(upsert, None)`. Si no → `stock_service.apply_order(order)` → `orders.set_stock_status(...)` → `SyncResult(upsert, outcome.stock_status)`.

## Rutas

- **`GET /stock/{sku}`** → `200 {"sku", "stock", "counted_at", "publications": [Publication]}`, con las publicaciones que venden el SKU y todas sus variaciones. Es un array sin paginar: lo acota el SKU. SKU inexistente → 404.
- **`GET /items`** → array de `Publication` paginado (`page`, `page_size`, `X-Total-Count`, `Link`), por `id`.
- **`GET /alerts?resolved=`** → array de `Alert` paginado, por `created_at DESC, id DESC`.
- **`GET /orders`** suma `stock_status` en cada orden.

Las rutas devuelven los modelos de dominio tal cual (como `GET /orders`): la variación expone `marketplace_variation_id`. Nuestros ids internos (`variations.id`, `products.id`) no salen de los adapters.

## Settings nuevas (`.env.example`)

```
ITEMS_FILE_PATH=../meli-challenge-fixtures/items.json
STOCK_FILE_PATH=../meli-challenge-fixtures/stock.json
```

Si falta un archivo o tiene un formato inválido, el arranque falla.

## Tests (según la skill `testing`)

### `tests/adapters/files/`

Fixtures JSON copiadas de `meli-challenge-fixtures` (`items.json` y `stock.json`).
- `list_publications`: el catálogo completo, con la variación sintética en los ítems sin variaciones y `sku = None` en MLA…8. Archivo inexistente y JSON inválido → `InvalidExternalResponseError`.
- `get_snapshot`: el snapshot completo. Cantidad negativa → `InvalidExternalResponseError`.

### `tests/adapters/meli/`

- Los tests de `get_item` pasan a `get_publication` y esperan la variación sintética.
- `list_publications` (`GET /items`): la lista completa; 500 → `ExternalAPIError`.

### `tests/adapters/sqlite/`

`initial-test-data.sql` suma productos (uno en 0), publicaciones (con varias variaciones de SKUs distintos, una sin variaciones, una sin SKU, una pausada por `out_of_stock` y una pausada sin motivo), movimientos (una `sale` sin `return` y un par `sale` + `return`) y alertas (abiertas y resueltas, suficientes para los 8 escenarios de paginación).

- `test_stock_adapter.py`: `create_products`; `find_products` (existentes y faltantes); `get_product` y su `NotFoundError`; `find_movements`; `record_movements` (descuenta e inserta, devuelve; con `expected_stock` desactualizado → `ConflictError` y no escribe nada).
- `test_publications_adapter.py`: `create_publications` (con la sintética); `find_by_sku` (publicaciones completas, incluidas las variaciones de otros SKUs); `update_statuses`; `list_publications` con los 8 escenarios de paginación.
- `test_alerts_adapter.py`: `create` (nueva y existente); `resolve` (abierta y sin alerta → `None`); `list_alerts` con los 8 escenarios y el filtro `resolved`.
- `test_orders_adapter.py`: `set_stock_status`; el upsert de una orden existente no pisa `stock_status`; el listado lo devuelve.

### `tests/services/`

`test_stock_service.py` (mockea `StockPort`, `WarehouseStockPort`, `PublicationsService` y `AlertsService`):
- `apply_order` con `paid`:
  - stock suficiente → `DEDUCTED` con su movimiento,
  - dos líneas del mismo SKU → un movimiento con la suma,
  - las líneas entran por separado pero la suma no → `INSUFFICIENT`,
  - un SKU sí y otro no → `INSUFFICIENT` y ningún movimiento,
  - SKU inexistente → `INSUFFICIENT` con `available = 0`,
  - el SKU llega a 0 → `paused_skus`,
  - ya descontada → `DEDUCTED` sin movimientos,
  - `insufficient` que ahora alcanza → `DEDUCTED` y alerta resuelta,
  - fulfillment → `FULFILLMENT`,
  - sin SKU → `UNTRACKED`,
  - mixta → `DEDUCTED` solo de las líneas con SKU,
  - pagada antes del conteo → `COUNTED_IN_SNAPSHOT`,
  - `ConflictError` una vez → `DEDUCTED`; tres veces → `ConflictError`.
- `apply_order` con `cancelled`: con `sale` → `RETURNED` y `reactivated_skus`; sin `sale` → `NONE`; ya devuelta → `RETURNED` sin movimientos; con alerta abierta → la resuelve.
- `apply_order` con `confirmed` → `NONE`.
- `load_initial_stock`: SKU del catálogo que no está en el snapshot → producto con stock 0 y SKU en `out_of_stock_skus`; `seller_id` distinto → error.

`test_publications_service.py`:
- `pause_sku`: publicación de un solo SKU → pausada; con otro SKU activo → sigue activa y solo se pausa la variación; publicación `closed` → no cambia.
- `reactivate_sku`: pausada por `out_of_stock` → activa; pausada sin motivo → no cambia; variación pausada por stock en una publicación activa → activa.
- `save_catalog`: SKU en 0 → variación y publicación pausadas al guardar.

`test_orders_service.py`: `sync_order` nuevo → `SyncResult(CREATED, DEDUCTED)`; `SKIPPED` → `stock_status = None`.

`test_notifications_service.py`: se adapta a `SyncResult`.

`AlertsService` solo delega: no tiene tests de service.

## Pasos (cada uno queda sin commitear, para que lo revise y lo commitee el usuario)

1. ✅ **Dominio:** el renombre de `Item` a `Publication` (modelos, port, adapter de Meli y sus tests), los modelos y ports nuevos, `ConflictError` y su 409.
   - Los métodos nuevos de ports que ya existían (`MarketplacePublicationsPort.list_publications` y `OrdersPort.set_stock_status`) se agregan en el paso que los implementa (2 y 3): si se agregaran acá, los adapters actuales dejarían de instanciarse y los tests se romperían.
   - En `AlertsPort` el parámetro se llama `alert_type` (no `type`, que tapa el builtin).
2. ✅ **Adapters de archivo** y `list_publications` de Meli (se agrega al port en este paso), con sus tests.
   - La lectura compartida está en `adapters/files/json_file.py` (`read_json`): lee con `asyncio.to_thread` y traduce archivo inexistente, no UTF-8 o JSON inválido a `InvalidExternalResponseError`.
   - Los adapters de archivo releen el archivo en cada llamada. Alcanza para la carga del arranque; si algún día se usan por request, habría que cachear.
3. ✅ **SQLite:** schema, `initial-test-data.sql` y los adapters de stock, publicaciones, alertas y el cambio en órdenes (`set_stock_status` se agrega a `OrdersPort` en este paso), con sus tests.
   - El dataset de test se renombró de `initial-data.sql` a `initial-test-data.sql`, para que no se confunda con la carga inicial de producción (que sale de los archivos).
   - `record_movements`: un `SKU` sin stock esperado es `ValueError` (bug de quien llama); un `UNIQUE` violado es `ConflictError`; un `CHECK` o una FK violados se propagan crudos (son bugs de integridad).
   - `update_statuses` también lanza `NotFoundError` si no existe una variación, no solo la publicación.
   - `list_publications` no tiene filtros: sus tests cubren los escenarios 1 a 4 de paginación.
   - `products` usa un `id` propio como PK y `sku` UNIQUE; `stock_movements` y `variations` referencian por `product_id`. El id no sale de los adapters: el dominio, los ports y la API (`GET /stock/{sku}`) siguen hablando en SKU. Un SKU inexistente en `record_movements` o en `create_publications` es `NotFoundError` y no se escribe nada.
   - El `stock_status` sembrado en las órdenes del dataset no es coherente con el ledger ni con las alertas: cada tabla se prueba por separado en los tests de adapters.
4. ✅ **Servicios:** `PublicationsService`, `AlertsService`, `StockService` y los cambios en `OrdersService` y `NotificationsService`, con sus tests.
   - Regla de pausa: la publicación se pausa solo si estaba `active`, esta llamada pausó al menos una de sus variaciones y no le queda ninguna activa. Una publicación `closed`, `under_review` o pausada sin motivo conserva su status aunque se pausen sus variaciones.
   - Regla de reactivación: la publicación vuelve a `active` si está pausada por `out_of_stock` y tiene alguna variación activa, aunque en esta llamada no haya cambiado ninguna variación.
   - En un `ConflictError`, `StockService` vuelve a leer productos **y** ledger antes de reintentar: si otro escritor ya registró la venta de la orden, devuelve `DEDUCTED`.
   - Un `ConflictError` que sobrevive a los 3 intentos de `StockService` deja la notificación en `failed`, no se reintenta: la orden ya quedó guardada, así que un reintento daría `SKIPPED` y el stock no se aplicaría nunca. `failed` lo deja visible.
   - Movimientos, `paused_skus`, `reactivated_skus` y productos salen ordenados por SKU.
   - `config/dependencies.py` ya arma `StockService` y `PublicationsService`, con las rutas de los archivos como constantes temporales hasta el paso 5.
5. ✅ **Arranque y API:** carga en el `lifespan` antes de arrancar el worker, settings, `.env.example`, dependencias y las rutas `stock`, `items` y `alerts`.
   - El `lifespan` carga el stock (`_load_initial_stock`, con su propia conexión) después de `reset_database` y antes de arrancar el worker. Si falla, la app no arranca, y los `try/finally` anidados cierran el cliente http y la conexión del worker.
   - `ITEMS_FILE_PATH` y `STOCK_FILE_PATH` tienen default relativo a `backend/`, que es desde donde se corre la app.
6. ✅ **Verificación manual y docs:** correr el mock y `fire` (como en la Etapa 1). Resultado esperado:
   - Stock: REM-NEG-M 5, REM-NEG-L 4, GOR-001 24, ZAP-42 0, ZAP-43 2, BOT-500 0.
   - Pausadas: MLA…7 entera (BOT-500), MLA…6 entera (ZAP-42) y la variación 555001 de MLA…5. MLA…5 sigue activa.
   - `stock_status`: 485 `insufficient` (con una sola alerta abierta), 487 `fulfillment`, 491 `returned`, 492 `untracked`, 494 `counted_in_snapshot`, 484 `none` y el resto `deducted`.
   - README: modelo SKU ↔ publicaciones, cómo se garantiza el stock no negativo, sin SKU, `as_of`, la pausa solo local (el `PUT` a Meli) y el riesgo del lag del mock con la 491.

   - ✅ Verificado con el mock en el puerto 8081 y la app en el 3001 (los puertos por defecto estaban en uso). Los 23 POST respondieron 200 y todo dio lo esperado: el stock de los 6 SKUs, las pausas (MLA…6 y MLA…7 enteras, la variación 555001 de MLA…5), el `stock_status` de las 15 órdenes y una sola alerta abierta, la de la 485 (BOT-500: pedido 1, disponible 0).
   - ✅ README: variables nuevas, rutas, flujo con el stock, decisiones de la Etapa 2, "Qué está flojo" y "Qué haría con un día más".

## Para después (no entra en esta etapa)

- Sincronizar pausas y reactivaciones con Meli (`PUT /items/{id}`) con un outbox, y procesar los topics `items` para enterarse de cambios hechos en Meli.
- ✅ Hecho en la Etapa 5 (`docs/plans/frontend/`): `GET /stock` paginado con todos los SKUs (`StockPort.list_products`, `PublicationsPort.find_by_skus`, `PublicationsService.find_listings` y `StockService.list_stock`), y `Variation.label` desde `attribute_combinations`.
- Resolver una alerta a mano desde la API.
- Convergencia ante fallas a mitad de `apply_order`: si se registra la venta y después falla la pausa o la resolución de la alerta, reprocesar la orden da "ya descontada" y no vuelve a pausar. Con un solo proceso que no se corta no pasa; si cambia, los caminos "ya descontada" y "ya devuelta" deberían volver a pausar los SKUs en 0 y resolver la alerta (las dos cosas son idempotentes).
