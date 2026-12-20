# Plan: Etapa 3 — Cola de despacho

## Objetivo

- Cada orden paga que se prepara desde el depósito del vendedor tiene una fecha límite de despacho (`required_dispatch_date`), calculada con su `logistic_type` y la hora argentina de `date_closed`.
- La cola son las órdenes pendientes de preparar, ordenadas por fecha límite y, a igual fecha, por `date_closed` más antigua.
- `GET /dispatch/next`, `POST /dispatch/{order_id}/done` y `DELETE /dispatch/{order_id}`.
- Una orden que Meli cancela sale sola de la cola.

**Fuera de alcance:** el listado completo de la cola para el front (Etapa 5) y sincronizar el despacho con Meli (ver "Para después").

## Decisiones

| Tema | Decisión |
|---|---|
| Dónde vive | En `OrdersService` y en columnas de `orders`. No hay entidad, tabla ni port aparte: la cola es una consulta sobre `orders`, sin duplicar datos de la orden. |
| Estructura de la cola | No es una estructura en memoria ni una tabla: es un **índice parcial** (B-tree) sobre `orders (required_dispatch_date, date_closed, id)` con el `WHERE` de pertenencia a la cola. El índice ya está ordenado como la cola, así que funciona como un conjunto ordenado. |
| Pertenencia a la cola | Se **deduce**, no se guarda como estado: `status = 'paid' AND required_dispatch_date IS NOT NULL AND dispatched_at IS NULL AND dispatch_removed_at IS NULL`. No hay un `dispatch_status`: repetiría lo que ya dicen `status` y las fechas. |
| Estado de Meli vs. nuestro | `status` sigue siendo lo que informa Meli y nunca lo escribimos. Despachar o sacar de la cola son hechos nuestros (`dispatched_at`, `dispatch_removed_at`) que el upsert no toca, igual que `stock_status`. Así, una versión nueva de la orden que llega `paid` no vuelve a meter en la cola una orden despachada o sacada a mano. `dispatched` no existe como status de orden en Meli: despachar cambia el envío (`shipping.status = shipped`), no la orden. |
| Cancelación desde Meli (punto 5) | El upsert escribe `status = cancelled` y la orden deja de cumplir el `WHERE`: sale sola, sin ninguna escritura extra. |
| `DELETE` manual (punto 4) | Marca `dispatch_removed_at`. No toca `status` ni el stock: la cancelación real llega después por notificación y devuelve el stock como en la Etapa 2. El motivo de salida se deduce: `status = cancelled` es cancelación de Meli; `dispatch_removed_at` es el vendedor. |
| Qué entra a la cola | Orden `paid`, `logistic_type` en `self_service`, `cross_docking` o `drop_off`, y `stock_status` en `deducted`, `untracked` o `counted_in_snapshot`. |
| Fulfillment y sin envío | No entran: `fulfillment` sale del depósito de Meli, y una orden sin `logistic_type` no tiene envío que preparar. |
| Sin stock suficiente | Una orden `insufficient` no entra. Si una versión nueva la pasa a `deducted`, entra en ese momento, con la fecha calculada desde el pago (puede entrar ya vencida). |
| `xd_drop_off` | Se saca de `LogisticType`: no aparece en el enunciado ni en los fixtures. Una orden con un `logistic_type` desconocido falla el parseo (`InvalidExternalResponseError`) y su notificación queda `failed`, igual que hoy con un `status` desconocido. |
| Regla de fecha | `date_closed` se pasa a `America/Argentina/Buenos_Aires`. `self_service`: si la hora local es **anterior** a las 14:00, el mismo día; si no (14:00 incluido), el día siguiente. `cross_docking` y `drop_off`: el día siguiente al día local del pago. Días corridos: sin fines de semana ni feriados. |
| Zona horaria | Meli manda `-04:00`, no el offset argentino. Casos de los fixtures: la 489 (`13:05-04:00` = 14:05 ART) sale mañana; la 488 (`12:50-04:00` = 16:50Z = 13:50 ART) sale hoy. Calcular con la hora tal cual llega o en UTC da mal en los dos casos. |
| Tipo de `required_dispatch_date` | Es un **día del calendario argentino**, no un instante: `date` en el dominio y `TEXT 'YYYY-MM-DD'` en la base. En ese formato, comparar texto equivale a comparar fechas. No hay `CHECK` en la base: el tipo `date` del dominio y `to_db_date` / `from_db_date` garantizan el formato. `date_closed` sigue en UTC, como todas las fechas. |
| La fecha no se recalcula | Se escribe solo si la columna está en `NULL`. Un reintento de Meli o una versión nueva no la cambia. |
| Configuración | `DISPATCH_TIMEZONE` (`America/Argentina/Buenos_Aires`) y `FLEX_CUTOFF` (`14:00`) en settings. Llegan a `OrdersService` por constructor. Se suma `tzdata` a las dependencias: en Windows, `ZoneInfo` no encuentra la zona sin ese paquete. |
| Cancelación de una orden ya despachada | Se aplica lo de la Etapa 2: se devuelve el stock y `stock_status` queda `returned`. `dispatched_at` queda como estaba. |
| Desempate | `required_dispatch_date`, después `date_closed` y, por último, `id`, para que el orden sea determinista. |
| Concurrencia | Las transiciones son `UPDATE`s condicionales (el mismo `WHERE` de la cola) dentro de `transaction()`. Si la fila ya no está en la cola, el adapter lanza `ConflictError`, y el servicio vuelve a leer la orden una vez y reaplica las reglas (por ejemplo, un `done` simultáneo termina en el camino idempotente). Es control de concurrencia, como `WHERE stock = expected` en la Etapa 2. |

### Respuestas de los endpoints

| Caso | Respuesta |
|---|---|
| `GET /dispatch/next` con órdenes en la cola | `200` con la `Order` |
| `GET /dispatch/next` con la cola vacía | `204` sin body |
| `done` o `DELETE` de una orden inexistente, o que nunca entró a la cola (`required_dispatch_date` NULL) | `404` |
| `POST /dispatch/{id}/done` de una orden en la cola | `200` con la `Order` |
| `done` de una orden ya despachada | `200` con la `Order`, sin escribir (idempotente) |
| `done` de una orden sacada a mano, o que ya no está `paid` | `409` |
| `DELETE /dispatch/{id}` de una orden en la cola | `204` |
| `DELETE` de una orden ya sacada a mano, o que ya no está `paid` | `204`, sin escribir (`DELETE` es idempotente, RFC 9110) |
| `DELETE` de una orden ya despachada | `409` |

### Complejidad (para el README)

Con `n` órdenes en la cola:

| Operación | Costo | Por qué |
|---|---|---|
| `GET /dispatch/next` | O(log n) | Busca la primera entrada del índice parcial; no ordena. |
| Encolar (`sync_order`) | O(log n) | `UPDATE` por PK más la inserción en el índice. |
| `done` / `DELETE` / cancelación de Meli | O(log n) | `UPDATE` por PK más el borrado en el índice. Sacar del medio cuesta lo mismo que sacar la primera. |
| Recorrer la cola en orden (Etapa 5) | O(log n + k) | Recorre el índice, que ya está ordenado. |

Alternativas comparadas (`n` órdenes en la cola, `k` las que se leen):

| Estructura | `next` | Encolar | Sacar del medio (`done`, `DELETE`, cancelación) | Recorrer en orden |
|---|---|---|---|---|
| **Índice parcial B-tree en SQLite (elegida)** | O(log n) | O(log n) | O(log n) | O(log n + k) |
| Heap binario (`heapq`) | O(1) | O(log n) | O(n): hay que buscarla | O(n log n): ordenar una copia |
| Heap + mapa de posiciones (heap indexado) | O(1) | O(log n) | O(log n) | O(n log n) |
| Heap con borrado perezoso (lápidas) | O(log n) amortizado | O(log n) | O(1) marcar, y se paga al hacer `pop` | O(n log n) |
| Lista ordenada (`bisect`) | O(1) | O(n): desplaza | O(n) | O(k) |
| Árbol balanceado en memoria (`SortedList`) | O(log n) | O(log n) | O(log n) | O(log n + k) |
| `ORDER BY` sin índice | O(n log n) | O(1) | O(1) | O(n log n) |

- **El heap no sirve para esta cola.** La cola pide sacar órdenes del medio (`DELETE` y cancelaciones), y el heap solo es eficiente con el mínimo. Para sacar una del medio en O(log n) hay que mantener un mapa de posiciones; con lápidas, la memoria crece con lo borrado. Además, no recorre en orden, y la Etapa 5 necesita mostrar la cola ordenada.
- **El B-tree es un árbol balanceado.** Tiene la misma complejidad que un `SortedList` en memoria, con un factor de ramificación alto: con miles de órdenes, la búsqueda lee 2 o 3 páginas.
- **Lo que decide es la fuente de verdad.** Cualquier estructura en memoria duplica el estado de SQLite: cada escritura tendría que actualizar las dos sin poder hacerlo atómico, habría que reconstruirla al arrancar (O(n log n)), y cada proceso tendría su copia. El índice lo mantiene SQLite dentro de la misma transacción que la escritura.
- **Lo que se resigna:** en las constantes, un heap en memoria es más rápido que ir a SQLite. Con el volumen de un vendedor, la diferencia no importa; la consistencia sí.

El costo de las escrituras incluye el mantenimiento del índice: en SQLite, un índice parcial solo se actualiza para las filas que cumplen su `WHERE`.

## Estructura

```
backend/src/
├── domain/
│   ├── models/orders.py          # - LogisticType.XD_DROP_OFF; Order + required_dispatch_date, dispatched_at,
│   │                             #   dispatch_removed_at; SyncResult + required_dispatch_date
│   └── ports/orders_port.py      # + get_order, set_sync_effects (reemplaza a set_stock_status),
│                                 #   next_dispatch, mark_dispatched, remove_from_dispatch
├── adapters/sqlite/
│   ├── schema.sql                # orders + 3 columnas e índice parcial de la cola
│   ├── database.py               # + to_db_date / from_db_date
│   └── orders_adapter.py         # métodos nuevos; el upsert no toca las columnas nuevas
├── services/orders_service.py    # required_dispatch_date() (función pura), sync_order encola,
│                                 # next_dispatch, mark_dispatched, remove_from_dispatch
├── api/routes/dispatch.py        # GET /dispatch/next, POST /dispatch/{order_id}/done, DELETE /dispatch/{order_id}
└── config/
    ├── settings.py               # + dispatch_timezone, flex_cutoff
    └── dependencies.py           # OrdersService recibe ZoneInfo y el corte
```

`pyproject.toml` suma `tzdata`.

## Modelos de dominio

```python
class LogisticType(StrEnum):
    FULFILLMENT, SELF_SERVICE, CROSS_DOCKING, DROP_OFF   # sin XD_DROP_OFF

class Order(BaseModel):
    ...                                              # Etapas 1 y 2
    required_dispatch_date: date | None = None       # ours; Argentine calendar day; None if it never entered the queue
    dispatched_at: AwareDatetime | None = None       # ours; the seller marked it as dispatched
    dispatch_removed_at: AwareDatetime | None = None # ours; the seller took it out of the queue

class SyncResult(BaseModel):
    upsert: UpsertResult
    stock_status: OrderStockStatus | None            # None if SKIPPED
    required_dispatch_date: date | None              # the date this version qualifies for; None if it doesn't enter (or SKIPPED)
```

## Port

```python
class OrdersPort(ABC):
    ...                                              # upsert, list_orders
    async def get_order(self, order_id: int) -> Order: ...
        # with its items; NotFoundError if it doesn't exist
    async def set_sync_effects(
        self, order_id: int, stock_status: OrderStockStatus, required_dispatch_date: date | None
    ) -> None: ...
        # One transaction. Always writes stock_status; writes required_dispatch_date only if
        # the column is NULL (never recalculated). NotFoundError if the order doesn't exist.
    async def next_dispatch(self) -> Order | None: ...
        # first in the queue (WHERE of the queue, ORDER BY required_dispatch_date, date_closed, id LIMIT 1)
    async def mark_dispatched(self, order_id: int, now: datetime) -> None: ...
    async def remove_from_dispatch(self, order_id: int, now: datetime) -> None: ...
        # Conditional UPDATE with the WHERE of the queue. NotFoundError if the order doesn't exist;
        # ConflictError if it exists but is no longer in the queue.
```

`set_sync_effects` reemplaza a `set_stock_status`: escribir el stock y la fecha en una sola transacción evita que una falla entre las dos deje la orden fuera de la cola para siempre (el reintento daría `SKIPPED`).

## Esquema (`schema.sql`)

```sql
-- orders suma (ours: upserts never write them, same as stock_status):
    required_dispatch_date TEXT,   -- YYYY-MM-DD, Argentine calendar day; NULL if it never entered the queue
    dispatched_at          TEXT,   -- UTC; the seller marked it as dispatched
    dispatch_removed_at    TEXT    -- UTC; the seller took it out of the queue

-- The dispatch queue: orders pending preparation, already in dispatch order.
CREATE INDEX idx_orders_dispatch_queue
    ON orders (required_dispatch_date, date_closed, id)
    WHERE status = 'paid' AND required_dispatch_date IS NOT NULL
      AND dispatched_at IS NULL AND dispatch_removed_at IS NULL;
```

SQLite usa un índice parcial solo si el `WHERE` de la consulta contiene los mismos términos: las consultas del adapter repiten exactamente ese `WHERE` (una constante en el adapter). Se verifica con `EXPLAIN QUERY PLAN` que `next_dispatch` use el índice y no arme un `TEMP B-TREE` para ordenar.

## Servicio

### `OrdersService(marketplace_orders, orders, stock_service, *, dispatch_timezone, flex_cutoff, clock)`

**`required_dispatch_date(logistic_type, date_closed, dispatch_timezone, flex_cutoff) -> date | None`**: función pura a nivel de módulo, con la regla de fecha. Devuelve `None` para los tipos que no entran a la cola.

**`sync_order(order_id) -> SyncResult`**
1. `get_order` (marketplace) → `upsert`. Si fue `SKIPPED` → `SyncResult(upsert, None, None)`.
2. `stock_service.apply_order(order)`.
3. Si la orden está `paid` y el `stock_status` está en `deducted`, `untracked` o `counted_in_snapshot` → `required_dispatch_date(...)`. Si no, `None`. Una orden `paid` sin `date_closed` no entra y deja un warning en el log.
4. `orders.set_sync_effects(order.id, stock_status, fecha)` → `SyncResult(upsert, stock_status, fecha)`.

**`next_dispatch() -> Order | None`**: solo delega.

**`mark_dispatched(order_id) -> Order`**
1. `orders.get_order` (`NotFoundError` → 404).
2. `required_dispatch_date` es `None` → `NotFoundError` (nunca entró a la cola).
3. Ya tiene `dispatched_at` → devuelve la orden sin escribir.
4. Tiene `dispatch_removed_at`, o `status` no es `paid` → `ConflictError`.
5. `orders.mark_dispatched(order_id, now)` → devuelve la orden con `dispatched_at = now`. Si da `ConflictError`, vuelve al paso 1 una vez.

**`remove_from_dispatch(order_id) -> Order`**
1. y 2. Igual que `mark_dispatched`.
3. Tiene `dispatched_at` → `ConflictError`.
4. Ya tiene `dispatch_removed_at`, o `status` no es `paid` → devuelve la orden sin escribir.
5. `orders.remove_from_dispatch(order_id, now)` → devuelve la orden con `dispatch_removed_at = now`. Si da `ConflictError`, vuelve al paso 1 una vez.

Devuelve la orden aunque la ruta responda 204: así el resultado se puede testear sin mirar llamadas a mocks.

## Rutas (`api/routes/dispatch.py`)

- **`GET /dispatch/next`** → `200` con la `Order` (ítems, `stock_status` y los campos de despacho incluidos), o `204` si la cola está vacía. No la saca de la cola.
- **`POST /dispatch/{order_id}/done`** → `200` con la `Order`.
- **`DELETE /dispatch/{order_id}`** → `204`.

`GET /orders` suma los tres campos nuevos en cada orden.

## Settings nuevas (`.env.example`)

```
DISPATCH_TIMEZONE=America/Argentina/Buenos_Aires
FLEX_CUTOFF=14:00
```

Una zona horaria inválida hace fallar el arranque.

## Tests (según la skill `testing`)

### `tests/adapters/sqlite/`

`initial-test-data.sql` suma las columnas nuevas. El dataset tiene que cubrir:
- dos órdenes en la cola con distinta fecha límite, donde la de fecha más temprana tenga el `date_closed` **más tardío** (prueba que la fecha manda);
- dos con la misma fecha y distinto `date_closed`, y dos con la misma fecha y el mismo `date_closed` (desempate por `id`);
- una despachada, una sacada a mano, una `cancelled` con fecha (salió por Meli) y una `paid` sin fecha (`insufficient`): ninguna debe aparecer en la cola.

`test_orders_adapter.py`:
- `get_order`: la orden con sus ítems y los campos nuevos; inexistente → `NotFoundError`.
- `set_sync_effects`: escribe `stock_status` y la fecha cuando era `NULL`; con fecha previa, no la pisa; inexistente → `NotFoundError`.
- El upsert de una orden existente no pisa `required_dispatch_date`, `dispatched_at` ni `dispatch_removed_at`.
- `next_dispatch`: devuelve la primera según los desempates del dataset, con sus ítems.
- `mark_dispatched` y `remove_from_dispatch`: escriben la fecha (`count_rows_where`); orden fuera de la cola (despachada, sacada, cancelada o sin fecha) → `ConflictError` sin escribir; inexistente → `NotFoundError`.
- `next_dispatch` con la cola vacía → `None`. Usa la fixture `empty_connection` del `conftest.py`, que ya existe (la usa `test_list_orders_when_there_are_no_orders_returns_empty_page`): una base nueva con el `schema.sql` de producción y sin datos, que se cierra al terminar el test.

### `tests/services/test_orders_service.py`

`required_dispatch_date` (función pura, sin mocks):
- `self_service` a las 13:59:59 ART → el mismo día; a las 14:00:00 ART → el día siguiente.
- `self_service` con `13:05-04:00` (la 489) → el día siguiente; con `12:50-04:00` (la 488) → el mismo día.
- `cross_docking` y `drop_off` → el día siguiente.
- `cross_docking` con `2026-10-19T23:30-04:00` (00:30 ART del 20) → el 21. En hora local `-04:00` daría el 20.
- `fulfillment` → `None`.

`sync_order`:
- `paid` + `deducted` → `SyncResult` con la fecha, calculada en hora argentina (`date_closed` de la 489).
- `paid` + `untracked` y `paid` + `counted_in_snapshot` → con fecha.
- `paid` + `insufficient` → fecha `None`.
- `cancelled` → fecha `None`.
- `paid` fulfillment → fecha `None`.
- `paid` sin `date_closed` → fecha `None`.
- `SKIPPED` → `stock_status` y fecha `None` (ya existe; se adapta).

`mark_dispatched`:
- en la cola → la orden con `dispatched_at = NOW`;
- ya despachada → la orden tal como estaba;
- sacada a mano → `ConflictError`;
- `cancelled` → `ConflictError`;
- sin fecha → `NotFoundError`;
- inexistente → `NotFoundError`;
- el port da `ConflictError` y la relectura la muestra despachada → la orden despachada;
- el port da `ConflictError` dos veces → `ConflictError`.

`remove_from_dispatch`:
- en la cola → la orden con `dispatch_removed_at = NOW`;
- ya sacada → la orden tal como estaba;
- `cancelled` → la orden tal como estaba;
- despachada → `ConflictError`;
- sin fecha → `NotFoundError`;
- inexistente → `NotFoundError`;
- el port da `ConflictError` y la relectura la muestra `cancelled` → la orden tal como se releyó.

`next_dispatch` solo delega: no tiene test de service.

## Pasos (cada uno queda sin commitear, para que lo revise y lo commitee el usuario)

1. ✅ **Dominio, configuración y regla:** `tzdata`, settings (con `.env.example`), sacar `XD_DROP_OFF` (también de la lista del plan de `orders_ingestion`), los campos nuevos de `Order`, la función `required_dispatch_date` y sus tests.
   - `required_dispatch_date` lanza `ValueError` si `date_closed` no tiene zona horaria (igual que `to_db_datetime`). `OrdersService` no cambia en este paso: su constructor y `sync_order` quedan como estaban.
   - `FLEX_CUTOFF=14:00` se parsea a `time(14, 0)` con pydantic-settings (verificado). Los tests de la función cubren los casos de los fixtures 488 y 489 y el cambio de día en hora argentina.
   - El campo nuevo de `SyncResult` se agrega en el paso 3: si se agrega acá, `sync_order` deja de construirlo.
2. ✅ **SQLite:** schema, `to_db_date` / `from_db_date`, `initial-test-data.sql` y los métodos nuevos del adapter (que se agregan a `OrdersPort` en este paso), con sus tests. `set_sync_effects` reemplaza a `set_stock_status`; hasta el paso 3, `sync_order` la llama con fecha `None`.
   - `to_db_date` lanza `TypeError` si recibe un `datetime` (es subclase de `date`): así no se guarda un instante donde va un día.
   - `_DISPATCH_QUEUE_CONDITION` es una constante del adapter con los mismos términos que el `WHERE` del índice. `mark_dispatched` y `remove_from_dispatch` comparten `_leave_queue`: `UPDATE` condicional y, si no toca filas, un `SELECT` distingue `NotFoundError` de `ConflictError`, todo dentro de `transaction()`.
   - **Desvío:** `next_dispatch` usa `INDEXED BY idx_orders_dispatch_queue`. Sin estadísticas (la base se recrea en cada arranque y nunca corre `ANALYZE`), el planner elige `idx_orders_status` y ordena con `USE TEMP B-TREE FOR ORDER BY`. Con `ANALYZE` elegía el índice parcial por su cuenta. Con `INDEXED BY` el plan es `SEARCH orders USING INDEX idx_orders_dispatch_queue (required_dispatch_date>?)`, sin `TEMP B-TREE`. Los `UPDATE` de la cola van por PK, no lo necesitan. Decisión del usuario: `INDEXED BY` queda en el código con su comentario, pero el README no lo menciona ni habla de las limitaciones de SQLite o del reinicio; solo describe la complejidad del índice.
   - `OrdersService.sync_order` llama a `set_sync_effects(order.id, stock_status, None)` y se adaptó la fixture de `test_orders_service.py`; no hay otro cambio en el servicio.
   - Dataset (`initial-test-data.sql`): se agregaron las órdenes 109 a 113 (la base pasa de 8 a 13 órdenes) y se adaptaron las expectativas de paginación del listado (`total`, páginas y ids). Cola esperada, en orden: **109** (21/10, `date_closed` 18:01: la fecha gana aunque su `date_closed` es el más tardío), **101** y **104** (22/10, `date_closed` 10:05 y 13:01), **110** y **111** (23/10, mismo `date_closed`: desempata el `id`; 111 se inserta antes que 110). Fuera de la cola: 112 (despachada), 113 (sacada a mano), 103 (`cancelled` con fecha), 102 (`paid` sin fecha, `insufficient`); las tres con fecha tienen 19/10, así que serían las primeras si la condición las dejara entrar.
   - Tests nuevos: `get_order` (con ítems y campos de despacho, con varios ítems, inexistente), `set_sync_effects` (escribe stock y fecha, fecha `None` queda `NULL`, con fecha previa no la pisa, inexistente), upsert que conserva los campos de despacho (despachada y sacada), `next_dispatch` (primera de la cola, cola vacía) y `mark_dispatched` / `remove_from_dispatch` (en la cola, un test por cada orden fuera de la cola con `ConflictError` sin escribir, inexistente). Por pedido del usuario, sin `parametrize`: un test escrito por caso. `to_db_date` / `from_db_date` en `test_database.py`.
   - `EXPLAIN QUERY PLAN` verificado con un script descartable contra una base creada con `schema.sql`: usa el índice parcial y no arma `TEMP B-TREE`.

3. ✅ **Servicio:** `SyncResult.required_dispatch_date`, el constructor nuevo de `OrdersService` (y su armado en `dependencies.py`), `sync_order` encola, `mark_dispatched` y `remove_from_dispatch`, con sus tests.
   - `SyncResult.required_dispatch_date` es obligatorio (sin default), para que ninguna construcción lo omita sin darse cuenta. Se adaptaron las construcciones de `sync_order` y de `test_notifications_service.py`.
   - Constructor: `OrdersService(marketplace_orders, orders, stock_service, *, dispatch_timezone: tzinfo, flex_cutoff: time, clock)`. La configuración va como keyword-only, igual que en `StockService` y `NotificationsService`. `build_orders_service` pasa `ZoneInfo(settings.dispatch_timezone)`, `settings.flex_cutoff` y `utc_now`; no hay otro lugar que lo arme.
   - `sync_order`: `_dispatch_date` aplica la regla de entrada (`paid` y `stock_status` en `_QUEUEABLE_STOCK_STATUSES`) antes de llamar a la función pura. Una orden `paid` sin `date_closed` devuelve `None` con un warning, sin llegar a la función pura (que no acepta `None`).
   - `mark_dispatched` y `remove_from_dispatch` comparten `_leave_queue(order_id, needs_write, write, written_field)`: lee, lanza `NotFoundError` si `required_dispatch_date` es `None`, aplica las reglas del método y escribe. Las reglas son funciones de módulo (`_needs_dispatch`, `_needs_removal`) que devuelven `False` (camino idempotente, sin escribir), `True` (hay que escribir) o lanzan `ConflictError`. El `try/except ConflictError` envuelve solo la escritura del port, así que un `ConflictError` de las reglas no dispara la relectura. Son dos intentos (`_QUEUE_TRANSITION_ATTEMPTS = 2`): el segundo conflicto se propaga.
   - El `now` del resultado es el mismo que se escribió: `order.model_copy(update={campo: now})`.
   - Tests nuevos, uno por caso, sin `parametrize`. `sync_order`: `deducted` con el `date_closed` de la 489 (`13:05-04:00` → el 21; leído en `-04:00` daría el 20), `untracked`, `counted_in_snapshot`, `insufficient`, `cancelled`, fulfillment, `paid` sin `date_closed`, `SKIPPED` (adaptado). `mark_dispatched`: en la cola, ya despachada, sacada, `cancelled`, sin fecha, inexistente, conflicto y relectura despachada, dos conflictos. `remove_from_dispatch`: en la cola, ya sacada, `cancelled`, despachada, sin fecha, inexistente, conflicto y relectura cancelada. Los casos "tal como estaba" usan un `dispatched_at` / `dispatch_removed_at` previo (`EARLIER`), distinto de `NOW`: si el servicio escribiera, el resultado no coincidiría.
4. ✅ **API:** `routes/dispatch.py` y su registro en la app.
   - `GET /dispatch/next` declara `response_model=Order` y `responses={204: ...}`; con la cola vacía devuelve `Response(status_code=204)` (sin body ni `Content-Length` con contenido). `DELETE` usa `status_code=204` y devuelve `None`: FastAPI no escribe body en un 204. Las rutas no tienen lógica: los `404` y `409` salen del servicio y los mapean los handlers existentes.
   - Verificado con un script descartable (`TestClient` con lifespan): `next` en cola vacía da `204` con body vacío, `done` y `DELETE` de la orden 1 dan `404`, y `/openapi.json` lista `200` y `204` para `next`, `200` para `done` y `204` para `DELETE` (más el `422` de validación que agrega FastAPI). Sin tests de rutas, según la skill.
5. ✅ **Verificación manual y docs:** correr el mock y `fire`, y después recorrer la cola con `next` y `done`. Resultado esperado:
   - **20/10:** 494 (pagada el 19/10 a las 23:30 ART), 481, 488.
   - **21/10:** 482, 483, 495, 486, 490, 492, 489, 493.
   - **Fuera de la cola:** 485 (`insufficient`: la 486 se llevó la última BOT-500), 487 (fulfillment), 484 (`confirmed`) y 491 (entró pagada y salió sola con la cancelación).
   - `EXPLAIN QUERY PLAN` de `next_dispatch` usa `idx_orders_dispatch_queue` sin `TEMP B-TREE`.
   - README: estructura de la cola y complejidad de cada operación (sin mencionar `INDEXED BY` ni las limitaciones de SQLite), regla de fecha y zona horaria, por qué `dispatched` no es un status de orden, qué entra y qué no.

   - ✅ Verificado con el mock en el puerto 8081 (copia de `meli-challenge-fixtures/`, con su propio `.cursor`) y la app en el 3001 con su propia base (los puertos por defecto estaban en uso). Los 23 POST respondieron 200.
   - ✅ Orden de la cola, igual a lo esperado: 494 (20/10), 481 (20/10), 488 (20/10), 482, 483, 495, 486, 492, 489, 493 (todas 21/10). Con la 490 sacada a mano en el medio, `next` la saltea; sin sacarla, su lugar por `date_closed` (15:10Z) es entre la 486 y la 492. Al final, `next` da `204`.
   - ✅ Fuera de la cola: 485 (`insufficient`), 487 (fulfillment) y 484 (`confirmed`) sin `required_dispatch_date`; 491 `cancelled` y `returned`, con fecha (20/10) pero fuera de la cola.
   - ✅ Casos borde: `DELETE` de la 490 en la cola `204`; `done` de la 490 `409`; `done` de la 491 `409`; `DELETE` de la 491 `204`; `done` de la 487, 485, 484 y de un id inexistente `404`; `DELETE` de la 484 `404`; `DELETE` de la 494 ya despachada `409`; `done` repetido de la 494 `200` con el mismo `dispatched_at`; `DELETE` repetido de la 490 `204`.
   - ✅ Stock sin cambios respecto de la Etapa 2: REM-NEG-M 5, REM-NEG-L 4, GOR-001 24, ZAP-42 0, ZAP-43 2, BOT-500 0 (antes y después de recorrer la cola).
   - ✅ `EXPLAIN QUERY PLAN` de `next_dispatch` sobre la base de la corrida: `SEARCH orders USING INDEX idx_orders_dispatch_queue (required_dispatch_date>?)`, sin `TEMP B-TREE`.
   - Observación del entorno: en Windows, con `MELI_API_URL=http://localhost:8081` cada `GET` a Meli tardaba unos 2 s (probablemente `localhost` resuelve primero a IPv6 y el mock escucha solo en IPv4). El worker se atrasaba respecto de `fire` y leía la 491 directamente `cancelled` (el riesgo conocido del mock), así que quedaba sin fecha y sin `returned`. Con `http://127.0.0.1:8081` no hay lag y la 491 entra y sale como se espera.
   - ✅ README: tabla de etapas, variables nuevas, rutas con sus códigos, decisiones de la Etapa 3 (índice parcial, pertenencia deducida, regla de fecha y zona horaria, `dispatched` que no es status, qué entra y qué no, cancelación posterior al despacho, concurrencia), complejidad, alternativas, "Qué está flojo" y "Qué haría con un día más".

## Para después (no entra en esta etapa)

- ✅ Hecho en la Etapa 5 (`docs/plans/frontend/`): `GET /dispatch` paginado con toda la cola en orden (`OrdersPort.list_dispatch_queue`, con `INDEXED BY` sobre el mismo índice parcial, y `due_status` calculado en `OrdersService.list_dispatch_queue`).
- Informar el despacho a Meli (en la API real, el envío pasa a `shipped`) y procesar el topic `shipments`.
- Días hábiles y feriados en la regla de fecha.
- Un `stock_status` para la devolución física de una orden cancelada después de despachar.
- Reevaluar las órdenes `insufficient` cuando entra stock, sin esperar a que llegue una versión nueva.
