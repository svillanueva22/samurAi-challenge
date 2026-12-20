# Mini panel de vendedor de Mercado Libre

Servicio que recibe notificaciones de Mercado Libre por webhook, mantiene el estado de las órdenes y su stock y arma una cola de despacho. El enunciado completo está en [`ENUNCIADO.md`](ENUNCIADO.md).

| Etapa | Estado |
|---|---|
| 1. Ingesta de órdenes | ✅ Hecha |
| 2. Stock compartido entre publicaciones | ✅ Hecha |
| 3. Cola de despacho | ✅ Hecha |
| 4. Tests, README y `PROMPTS.md` | Este README y los tests crecen con cada etapa |
| 5. Front (opcional) | Pendiente |

Stack: Python 3.11+, FastAPI, Pydantic v2, SQLite (aiosqlite), httpx. Tests con pytest, pytest-asyncio y respx. Lint y formato con ruff.

## Cómo correrlo

### Requisitos

- Python 3.11 o superior (se desarrolló con 3.14).

### Instalación

Desde `backend/`:

```bash
python -m venv .venv
source .venv/bin/activate          # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
cp .env.example .env               # PowerShell: Copy-Item .env.example .env
```

`.env.example` ya trae los valores para los fixtures. La única variable obligatoria es `SELLER_ID`, porque un id equivocado haría ignorar todas las notificaciones sin que nada falle.

| Variable | Default | Para qué |
|---|---|---|
| `SELLER_ID` | — (obligatoria) | El vendedor. Se ignoran las notificaciones de otro `user_id`. |
| `MELI_API_URL` | `http://127.0.0.1:8080` | La API de Meli (el mock). Va `127.0.0.1` y no `localhost`: en Windows, `localhost` prueba primero IPv6 y el mock solo escucha en IPv4, así que cada llamada al mock se demora. |
| `MELI_TIMEOUT_SECONDS` | `5` | Timeout de cada request a Meli. |
| `DB_PATH` | `meli.db` | Archivo SQLite. Se recrea en cada arranque. |
| `ITEMS_FILE_PATH` | `../meli-challenge-fixtures/items.json` | Catálogo de publicaciones que se carga al arrancar. Relativo a `backend/`. |
| `STOCK_FILE_PATH` | `../meli-challenge-fixtures/stock.json` | Conteo del depósito que se carga al arrancar. Relativo a `backend/`. |
| `DISPATCH_TIMEZONE` | `America/Argentina/Buenos_Aires` | Zona horaria con la que se calcula la fecha límite de despacho. Una zona inválida hace fallar el arranque. |
| `FLEX_CUTOFF` | `14:00` | Hora de corte de `self_service`: antes del corte se despacha el mismo día, desde el corte, al día siguiente. |
| `WORKER_POLL_INTERVAL_SECONDS` | `1` | Cada cuánto el worker revisa la cola si nadie lo despierta. |
| `NOTIFICATION_MAX_ATTEMPTS` | `5` | Intentos antes de dar una notificación por fallida. |
| `NOTIFICATION_RETRY_BASE_SECONDS` | `2` | Base del backoff exponencial. |
| `NOTIFICATION_LEASE_SECONDS` | `30` | Cuánto dura el lease de una notificación tomada por el worker. |

### Levantar todo

Hacen falta tres terminales. 

```bash
# Terminal 1: API mock de Meli en http://localhost:8080
python meli-challenge-fixtures/mock_meli.py serve

# Terminal 2: el servicio en http://127.0.0.1:3000 (desde backend/, con la venv activada)
# Al arrancar carga items.json y stock.json; si fallan (o el stock es de otro vendedor), no arranca.
uvicorn main:app --port 3000

# Terminal 3: dispara las notificaciones de los fixtures contra el webhook
python meli-challenge-fixtures/mock_meli.py fire --url http://127.0.0.1:3000/webhooks/meli --delay 0.2
```

### Tests

```bash
cd backend && pytest
```

Corren contra un SQLite real (un archivo temporal nuevo por test, creado con el `schema.sql` de producción) y contra la API de Meli simulada con respx. No hace falta levantar el mock.

### Lint y formato

```bash
cd backend && ruff check . && ruff format --check .   # verificar
cd backend && ruff check --fix . && ruff format .     # corregir
```

La configuración está en `backend/pyproject.toml` (`[tool.ruff]`): líneas de 100 caracteres y reglas de pycodestyle, pyflakes, isort, bugbear, pyupgrade, naming, datetimes sin zona, async y pytest, entre otras.

## API

| Método | Ruta | Qué hace |
|---|---|---|
| `POST` | `/webhooks/meli` | Recibe una notificación de Meli, la encola y responde `200 {"result": "enqueued" \| "duplicate" \| "ignored"}`. Un body inválido da 422. |
| `GET` | `/orders` | Lista las órdenes, filtrables por `status` y `logistic_type`, de la más nueva a la más vieja, con sus ítems, su `stock_status` y sus campos de despacho (`required_dispatch_date`, `dispatched_at`, `dispatch_removed_at`). |
| `GET` | `/stock/{sku}` | Stock actual del SKU y las publicaciones que lo venden, con todas sus variaciones. 404 si el SKU no existe. |
| `GET` | `/items` | Las publicaciones con su estado y el de sus variaciones, ordenadas por id. |
| `GET` | `/alerts` | Las órdenes pagas que no se pudieron cumplir por falta de stock, de la más nueva a la más vieja. Filtrable por `resolved`. |
| `GET` | `/dispatch/next` | La próxima orden a preparar. `200` con la orden, o `204` si la cola está vacía. No la saca de la cola. |
| `POST` | `/dispatch/{id}/done` | Marca la orden como despachada. `200` con la orden; `200` también si ya estaba despachada (idempotente); `404` si no existe o nunca entró a la cola; `409` si el vendedor la sacó de la cola o Meli ya la canceló. |
| `DELETE` | `/dispatch/{id}` | El vendedor saca la orden de la cola. `204`; `204` también si ya estaba sacada o cancelada (idempotente); `404` si no existe o nunca entró a la cola; `409` si ya está despachada. |
| `GET` | `/health` | Chequea que el servicio y la base respondan. |

### Paginación

Los listados se paginan con `?page=&page_size=`. `page` empieza en 1 y `page_size` va de 1 a 100, con 20 por defecto. El body es un array JSON plano y la metadata va en headers:

```
GET /orders?status=confirmed&page=2&page_size=50

200 OK
X-Total-Count: 342
Link: </orders?status=confirmed&page=1&page_size=50>; rel="first",
      </orders?status=confirmed&page=1&page_size=50>; rel="prev",
      </orders?status=confirmed&page=3&page_size=50>; rel="next",
      </orders?status=confirmed&page=7&page_size=50>; rel="last"
```

- Los links (RFC 8288) son relativos y conservan los filtros.
- Una página posterior a la última devuelve la última con su contenido, nunca una página vacía ni un error. Los links se calculan con esa página efectiva.

## Arquitectura

Ports & adapters:

```
backend/src/
├── api/routes/     # valida el input y delega en un servicio; sin lógica de negocio
├── services/       # toda la lógica de negocio
├── domain/
│   ├── models/     # modelos Pydantic inmutables
│   └── ports/      # interfaces (ABC)
├── adapters/       # implementan los ports: sqlite/, meli/ y files/ (items.json y stock.json)
├── workers/        # tareas asyncio que arrancan y se detienen con la app
├── shared/         # agnóstico al dominio: excepciones, Page[T], funciones puras
└── config/         # settings y armado de dependencias
```

- Las rutas solo validan el input y llaman a un servicio.
- Los adapters solo saben *cómo* conseguir o guardar los datos: no toman decisiones de negocio.
- **Un servicio solo usa los ports de su propia entidad.** Lo que cruza dominios va de servicio a servicio. Por ejemplo, `NotificationsService` no toca los ports de órdenes: llama a `OrdersService.sync_order`.
- Los ports van por entidad de dominio y por rol, nunca por proveedor: `OrdersPort` es nuestra base y `MarketplaceOrdersPort` es el marketplace. "Meli" solo aparece en los adapters (`MeliOrdersAdapter`, `SqliteOrdersAdapter`).

### Flujo de una notificación

```
Meli ──POST /webhooks/meli──▶ NotificationsService.receive
                                 │  ¿topic orders_v2 y nuestro vendedor? si no → "ignored"
                                 │  INSERT en la cola (notifications); si el _id ya está → "duplicate"
                                 │  despierta al worker
                              ◀──┘  200 "enqueued" (recién después del commit)

NotificationsWorker ──▶ NotificationsService.process_next
                           │  toma la próxima notificación lista (claim con lease)
                           │  OrdersService.sync_order: GET /orders/{id} en Meli → upsert en SQLite
                           │    si la orden cambió → StockService.apply_order: descuenta o devuelve stock,
                           │    pausa o reactiva publicaciones y crea o resuelve alertas
                           └▶ done │ discarded (404) │ reintento con backoff │ failed
```

## Decisiones de diseño y trade-offs

El detalle de la implementación de cada feature está en los planes de [`docs/plans/{feature}`](docs/plans/). 

### Persistencia

- **SQLite, recreado en cada arranque.** No hay migraciones y el estado no sobrevive a un reinicio, pero sí se mantiene mientras corre el proceso y las escrituras concurrentes no se pisan.
  - Las escrituras usan transacciones `BEGIN IMMEDIATE`, que toman el lock de escritura al empezar.
  - Las lecturas que hacen varias consultas (el total y la página) usan una transacción de lectura, así ven un único snapshot (WAL).
  - *Trade-off:* para que sobreviva a reinicios alcanza con dejar de recrear la base, pero haría falta un esquema de migraciones.
- **Un solo vendedor.** No hay `seller_id` en las tablas ni filtros por vendedor. `SELLER_ID` solo sirve para ignorar notificaciones de otro vendedor. *Trade-off:* pasar a multi-vendedor implica tocar el esquema y todas las consultas.
- **Fechas en UTC y montos exactos.** Las fechas se guardan como texto UTC con formato fijo y se rechazan las que no traen zona horaria (Meli manda las órdenes con offset `-04:00`). Los montos son `Decimal` en el dominio y texto en la base, para no perder centavos con `float`.

### Ingesta de órdenes (Etapa 1)

- **El webhook encola y responde enseguida; un worker procesa.** El 200 sale recién cuando la notificación está guardada, y el fetch de la orden pasa después, fuera del request. Así Meli no espera nuestra llamada a su API, y una notificación que ya recibió su 200 no se pierde si el procesamiento falla.
  - *Trade-off:* hay un pequeño lag entre el 200 y la orden guardada, y más piezas que un procesamiento síncrono (una cola y un worker).
- **La cola es una tabla de SQLite, no una cola en memoria.**
  - El `_id` de la notificación es la PK, así que los reintentos de Meli se deduplican sin buscar la orden de nuevo.
  - Los intentos, el próximo reintento y el último error quedan guardados. Las notificaciones fallidas o descartadas quedan visibles para diagnóstico.
  - El worker toma cada notificación con un `UPDATE ... RETURNING` atómico y un *lease*: si el worker muere a mitad, la notificación vuelve a la cola cuando vence el lease. Soporta varios workers, aunque hoy corre uno.
- **Las respuestas desordenadas se resuelven con el `last_updated` de la orden.** Solo se pisa una orden guardada si la que llega de la API es estrictamente más nueva. No se usa el `sent` de la notificación: la notificación solo avisa que algo cambió, y lo que versiona el contenido es la orden misma.
- **La semántica es *at-least-once*.** Guardar la orden y marcar la notificación como hecha son transacciones separadas. Si el proceso se corta en el medio, la notificación se reprocesa, y el upsert es idempotente.
- **Errores, según su tipo:**

  | Error | Qué pasa |
  |---|---|
  | 404 (la orden no existe) o `resource` que no es `/orders/{id}` | Se descarta sin reintentar. |
  | 5xx, 429, timeout o error de red | Se reintenta con backoff exponencial (2, 4, 8 y 16 s). Al quinto intento queda `failed`. |
  | Otro 4xx o una respuesta que no se puede interpretar (por ejemplo, un `status` desconocido) | Queda `failed` sin reintentar: reintentar no lo arregla. |

- **Los ítems de la orden son los `order_items` que vienen en `GET /orders/{id}`.** Se guardan en la misma transacción que la orden, y se reemplazan enteros en cada actualización. La ingesta no llama a `GET /items/{id}`: la publicación no aporta nada a la orden.
- **Las reglas que dependen de Meli viven en los servicios.** Qué `topic` interesa y cómo se lee `resource` son reglas de negocio, aunque sean de Meli. La abstracción del proveedor llega solo al naming y a los modelos de dominio: el negocio está basado en Meli, y esconderlo en un adapter escondería reglas de negocio.

### Stock compartido entre publicaciones (Etapa 2)

- **El modelo SKU ↔ publicaciones son tres tablas:** `products` (un SKU y su stock), `publications` y `variations`.
  - Cada variación apunta a su publicación y a su producto. Una publicación tiene N variaciones y un SKU tiene N variaciones repartidas en distintas publicaciones.
  - **Un ítem sin variaciones tiene una variación sintética** con el SKU del ítem. Así las pausas siempre trabajan sobre variaciones, sin un caso especial.
  - `products` tiene un `id` propio como PK y `sku` UNIQUE: si el vendedor renombra un SKU, cambia una sola fila. El `id` no sale de la base: la API habla en SKU (`GET /stock/{sku}`).
  - En una orden, el SKU de cada línea es el que informa Meli (`seller_custom_field`). Las líneas se **suman por SKU** antes de validar: la 2000006523483 son dos publicaciones distintas que venden REM-NEG-M, y se valida y descuenta REM-NEG-M ×2.
- **La fuente de verdad del stock es `stock.json`.** El `available_quantity` de las publicaciones se ignora. Los SKUs del catálogo que no están en `stock.json` se crean con stock 0 y quedan pausados.
- **`as_of` de `stock.json`.** Es la hora del conteo y se guarda por producto. Una orden pagada antes del conteo ya está restada en él y no descuenta de nuevo (`stock_status = counted_in_snapshot`). Es el caso de la 2000006523494, pagada el 19/10 a las 22:30 -04:00, cuando el conteo es del 20/10 a las 06:00 -03:00.
- **Cómo se garantiza que el stock nunca quede negativo:**
  - El servicio lee el stock, valida todos los SKUs de la orden y recién ahí descuenta. **Es todo o nada:** si un SKU no alcanza, no se descuenta ninguno.
  - El descuento se escribe con `UPDATE ... WHERE stock = <el que leyó el servicio>`. Si otra escritura lo cambió en el medio, el servicio vuelve a leer y a validar (hasta 3 veces). Es control de concurrencia, como el `last_updated` de las órdenes.
  - `CHECK (stock >= 0)` en la tabla, como red de integridad: solo salta si el servicio tiene un bug.
  - Hoy un solo worker escribe stock y procesa de a una orden, así que el control de concurrencia es la red para cuando haya más de uno.
- **Una orden paga sin stock no es un error, es un resultado de negocio.** La orden se guarda con el status de Meli (`paid`), no descuenta nada, queda con `stock_status = insufficient` y se crea una alerta (`GET /alerts`) con el detalle de cada SKU: cuánto se pidió y cuánto había. No se usa el status `invalid`, que es de Meli, y la notificación queda procesada, porque reintentar no genera stock. La alerta se resuelve sola si la orden se cancela, o si una versión nueva de la orden encuentra stock.
  - En los fixtures: BOT-500 tiene stock 1 y hay dos órdenes pagas. Gana la que se procesa primero (la 2000006523486), y la 2000006523485 queda con alerta.
- **Devolver stock con un ledger, no con un historial de status.** Cada descuento y cada devolución quedan en `stock_movements`, con `UNIQUE (orden, producto, tipo)`. Al cancelar se devuelve exactamente lo que se descontó para esa orden. Un historial de status ("si estuvo `paid`, devolver") devolvería stock que nunca se descontó: una orden paga sin stock que después se cancela, o una de fulfillment.
- **Fulfillment y líneas sin SKU no mueven stock, por motivos distintos.**
  - Fulfillment (`stock_status = fulfillment`) sale del depósito de Meli. Se decide por orden.
  - Una línea sin SKU (el llavero, MLA1100000008) vende algo del depósito del vendedor, pero no sabemos qué producto es: no hay ningún dato que la vincule al stock. Se decide **por línea**: en una orden mixta se descuentan solo las líneas con SKU. Si ninguna tiene SKU, `stock_status = untracked`, y su publicación nunca se pausa. A diferencia de fulfillment, va a entrar en la cola de despacho.
- **Se pausan variaciones, no publicaciones enteras.** Cuando un SKU llega a 0 se pausan sus variaciones, y una publicación se pausa solo si no le queda ninguna variación activa. ZAP-42 en 0 pausa entera la MLA1100000006, que solo vende ZAP-42, pero la MLA1100000005 sigue activa vendiendo ZAP-43.
- **Solo se reactiva lo que pausamos nosotros.** Las pausas guardan el motivo (`out_of_stock`). Al volver el stock se reactiva solo lo pausado por ese motivo. Una publicación cerrada, en revisión o pausada a mano no se toca.
- **Las pausas son solo locales.** En producción, pausar o reactivar es un `PUT /items/{id}` a Meli. El mock no tiene endpoints de escritura, así que el estado vive en nuestra base.
- **Riesgo conocido con el mock:** el mock responde cada orden según el `sent` de la última notificación disparada, no el de la que se está procesando. Si el worker se atrasa respecto de `fire`, puede leer la 2000006523491 directamente como `cancelled` sin haberla visto `paid`. En ese caso no hay stock que devolver, y la orden nunca entra a la cola de despacho (`POST /dispatch/{id}/done` da `404` en lugar de `409`). Despertar al worker apenas se encola minimiza el lag. Con la 2000006523491 el margen es chico: sus dos notificaciones salen una detrás de la otra, a 0,2 s, así que cualquier demora del worker mayor a eso la hace leer `cancelled`. `MELI_API_URL` con `localhost` en Windows suma esa demora (ver la tabla de variables); con `--delay` más alto en `fire` desaparece.

### Cola de despacho (Etapa 3)

- **La cola es un índice parcial sobre `orders`, no una tabla ni una estructura en memoria.** Es un B-tree sobre `(required_dispatch_date, date_closed, id)` con el `WHERE` de pertenencia a la cola, así que ya está ordenado como la cola: la primera entrada del índice es la próxima orden. Funciona como un conjunto ordenado que mantiene SQLite dentro de la misma transacción que cada escritura.
- **La pertenencia se deduce, no se guarda.** Una orden está en la cola si `status = paid`, tiene `required_dispatch_date` y no tiene `dispatched_at` ni `dispatch_removed_at`. No hay un `dispatch_status` ni una tabla aparte, porque repetirían lo que ya dicen `status` y las fechas. Una orden cancelada por Meli sale sola, sin ninguna escritura extra.
- **Regla de la fecha límite (`required_dispatch_date`).** Se calcula con el `logistic_type` y la hora argentina de `date_closed`, en días corridos (sin fines de semana ni feriados):
  - `self_service`: si la hora local es anterior a las 14:00, el mismo día; desde las 14:00 inclusive, el día siguiente.
  - `cross_docking` y `drop_off`: el día siguiente al día local del pago.
  - **La zona horaria importa.** Meli manda `-04:00`, no el offset argentino (`-03:00`). La 2000006523489 se pagó a las `13:05-04:00` (14:05 en Argentina): sale mañana. La 2000006523488 a las `12:50-04:00` (13:50 en Argentina): sale hoy. Leer la hora tal cual llega, o en UTC, da mal las dos. Lo mismo pasa con un pago a las 23:30 `-04:00`, que en Argentina ya es el día siguiente.
  - `required_dispatch_date` es un día del calendario argentino (`YYYY-MM-DD`), no un instante, y no se recalcula: se escribe una sola vez, así que una versión nueva de la orden no la mueve.
- **`dispatched` no es un status de orden.** El `status` es lo que informa Meli y nunca lo escribimos. Despachar cambia el envío en Meli, no la orden, y sacar una orden de la cola es una decisión del vendedor. Esos dos hechos son nuestros (`dispatched_at`, `dispatch_removed_at`) y el upsert no los toca, igual que `stock_status`: si llega una versión nueva de la orden como `paid`, no vuelve a la cola una orden despachada o sacada a mano.
- **`DELETE /dispatch/{id}` no toca el `status` ni el stock.** Solo marca `dispatch_removed_at`. Si después Meli cancela la orden, la cancelación llega por notificación y devuelve el stock como en la Etapa 2.
- **Qué entra a la cola y qué no.** Entra una orden `paid` que sale del depósito del vendedor (`self_service`, `cross_docking` o `drop_off`) y cuyo stock está resuelto (`deducted`, `untracked` o `counted_in_snapshot`).
  - No entran las de **fulfillment** (salen del depósito de Meli) ni las que no tienen **envío** (`logistic_type` vacío).
  - No entran las de **stock insuficiente**: ya tienen una alerta. Si una versión nueva de la orden encuentra stock, entra en ese momento, con la fecha calculada desde el pago (puede entrar ya vencida).
  - Una orden `confirmed` (pendiente de pago) no entra hasta que se paga.
- **Cancelar una orden ya despachada** devuelve el stock, igual que en la Etapa 2. `dispatched_at` queda como estaba.
- **Orden de la cola:** fecha límite, después `date_closed` más antigua y, por último, `id`, para que el orden sea determinista.
- **Concurrencia.** Despachar y sacar son `UPDATE`s condicionales con el mismo `WHERE` de la cola, dentro de una transacción. Si otra escritura sacó la orden de la cola entre la lectura y el `UPDATE`, el servicio relee una vez y reaplica las reglas (un `done` simultáneo termina en el camino idempotente).

**Complejidad** (con `n` órdenes en la cola):

| Operación | Costo | Por qué |
|---|---|---|
| `GET /dispatch/next` | O(log n) | Busca la primera entrada del índice; no ordena. |
| Encolar (`sync_order`) | O(log n) | `UPDATE` por PK más la inserción en el índice. |
| `done` / `DELETE` / cancelación de Meli | O(log n) | `UPDATE` por PK más el borrado en el índice. Sacar del medio cuesta lo mismo que sacar la primera. |
| Recorrer la cola en orden | O(log n + k) | Recorre el índice, que ya está ordenado (`k` = órdenes que se leen). |

**Alternativas comparadas** (`k` las que se leen):

| Estructura | `next` | Encolar | Sacar del medio | Recorrer en orden |
|---|---|---|---|---|
| **Índice parcial B-tree en SQLite (elegida)** | O(log n) | O(log n) | O(log n) | O(log n + k) |
| Heap binario (`heapq`) | O(1) | O(log n) | O(n): hay que buscarla | O(n log n): ordenar una copia |
| Heap + mapa de posiciones | O(1) | O(log n) | O(log n) | O(n log n) |
| Heap con borrado perezoso (lápidas) | O(log n) amortizado | O(log n) | O(1) marcar, y se paga al hacer `pop` | O(n log n) |
| Lista ordenada (`bisect`) | O(1) | O(n): desplaza | O(n) | O(k) |
| Árbol balanceado en memoria (`SortedList`) | O(log n) | O(log n) | O(log n) | O(log n + k) |
| `ORDER BY` sin índice | O(n log n) | O(1) | O(1) | O(n log n) |

- **El heap no sirve para esta cola.** Hay que sacar órdenes del medio (`DELETE` y cancelaciones) y el heap solo es eficiente con el mínimo. Con un mapa de posiciones se logra O(log n), y con lápidas la memoria crece con lo borrado. Además no recorre en orden, y un front necesita ver la cola ordenada.
- **El B-tree es un árbol balanceado:** la misma complejidad que un `SortedList` en memoria, con un factor de ramificación alto (con miles de órdenes, la búsqueda lee 2 o 3 páginas).
- **Lo que decide es la fuente de verdad.** Una estructura en memoria duplica el estado de SQLite: cada escritura tendría que actualizar las dos sin poder hacerlo atómico, habría que reconstruirla al arrancar (O(n log n)) y cada proceso tendría su copia. El índice lo mantiene SQLite en la misma transacción que la escritura.
- *Trade-off:* en las constantes, un heap en memoria es más rápido que ir a SQLite. Con el volumen de un vendedor la diferencia no importa; la consistencia sí. El costo de las escrituras incluye el mantenimiento del índice, que solo se actualiza para las filas que cumplen su `WHERE`.

## Qué está flojo

- **Las pausas no se sincronizan con Meli.** En producción, una publicación pausada acá seguiría activa en Meli. Falta el `PUT /items/{id}` (ver abajo).
- **Las notificaciones de `items` se ignoran.** Si el vendedor pausa o cierra una publicación desde Meli, no nos enteramos.
- **Si `apply_order` falla a mitad** (después de registrar la venta y antes de pausar o resolver la alerta), reprocesar la orden la ve "ya descontada" y no vuelve a pausar. Con un solo proceso no pasa, pero no es convergente.
- **El despacho no se informa a Meli.** En la API real, despachar es pasar el envío a `shipped`. Acá `dispatched_at` es solo nuestro, y los topics de `shipments` se ignoran.
- **La regla de fecha usa días corridos.** No hay fines de semana ni feriados: una orden pagada un viernes a la tarde vence el sábado.
- **No hay un listado de la cola.** Solo existe `GET /dispatch/next`, que devuelve la primera.
- **Una orden `insufficient` no vuelve a evaluarse sola cuando entra stock.** Entra a la cola solo si llega una versión nueva de la orden.
- **Una orden cancelada después de despachar devuelve el stock** (como en la Etapa 2), pero no hay un estado que distinga la devolución física de la lógica.
- **Un `ConflictError` que sobrevive a los reintentos deja la notificación `failed`.** La orden ya quedó guardada, así que un reintento automático la saltearía (`SKIPPED`) y el stock no se aplicaría nunca. `failed` al menos lo deja visible. Hoy no puede pasar, porque un solo worker escribe stock.

## Qué haría con un día más

- Sincronizar pausas y reactivaciones con Meli con un *outbox*: la base guarda el cambio y un worker lo empuja con reintentos.
- Procesar los topics `items` para reflejar cambios hechos en Meli.
- Hacer convergente `apply_order`: que los caminos "ya descontada" y "ya devuelta" vuelvan a pausar los SKUs en 0 y a resolver la alerta (las dos cosas son idempotentes).
- `GET /stock` con todos los SKUs, resolver alertas a mano desde la API, y reprocesar notificaciones `failed`.
- `GET /dispatch` paginado con toda la cola en orden, separada por fecha límite (lo pide el front de la Etapa 5).
- Informar el despacho a Meli (el envío pasa a `shipped`) y procesar el topic `shipments`.
- Días hábiles y feriados en la regla de fecha.
- Un `stock_status` para la devolución física de una orden cancelada después de despachar.
- Reevaluar las órdenes `insufficient` cuando entra stock, sin esperar a una versión nueva.
- Un test end-to-end que reproduzca `notifications.jsonl` contra los fixtures y verifique el estado final.

