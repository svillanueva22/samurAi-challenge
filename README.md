# Mini panel de vendedor de Mercado Libre

Servicio que recibe notificaciones de Mercado Libre por webhook, mantiene el estado de las órdenes y su stock y arma una cola de despacho. El enunciado completo está en [`ENUNCIADO.md`](ENUNCIADO.md).

| Etapa | Estado |
|---|---|
| 1. Ingesta de órdenes | ✅ Hecha |
| 2. Stock compartido entre publicaciones | ✅ Hecha |
| 3. Cola de despacho | Pendiente |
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
| `GET` | `/orders` | Lista las órdenes, filtrables por `status` y `logistic_type`, de la más nueva a la más vieja, con sus ítems y su `stock_status`. |
| `GET` | `/stock/{sku}` | Stock actual del SKU y las publicaciones que lo venden, con todas sus variaciones. 404 si el SKU no existe. |
| `GET` | `/items` | Las publicaciones con su estado y el de sus variaciones, ordenadas por id. |
| `GET` | `/alerts` | Las órdenes pagas que no se pudieron cumplir por falta de stock, de la más nueva a la más vieja. Filtrable por `resolved`. |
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

## Qué está flojo

- **Las pausas no se sincronizan con Meli.** En producción, una publicación pausada acá seguiría activa en Meli. Falta el `PUT /items/{id}` (ver abajo).
- **Las notificaciones de `items` se ignoran.** Si el vendedor pausa o cierra una publicación desde Meli, no nos enteramos.
- **Si `apply_order` falla a mitad** (después de registrar la venta y antes de pausar o resolver la alerta), reprocesar la orden la ve "ya descontada" y no vuelve a pausar. Con un solo proceso no pasa, pero no es convergente.
- **Un `ConflictError` que sobrevive a los reintentos deja la notificación `failed`.** La orden ya quedó guardada, así que un reintento automático la saltearía (`SKIPPED`) y el stock no se aplicaría nunca. `failed` al menos lo deja visible. Hoy no puede pasar, porque un solo worker escribe stock.

## Qué haría con un día más

- Sincronizar pausas y reactivaciones con Meli con un *outbox*: la base guarda el cambio y un worker lo empuja con reintentos.
- Procesar los topics `items` para reflejar cambios hechos en Meli.
- Hacer convergente `apply_order`: que los caminos "ya descontada" y "ya devuelta" vuelvan a pausar los SKUs en 0 y a resolver la alerta (las dos cosas son idempotentes).
- `GET /stock` con todos los SKUs, resolver alertas a mano desde la API, y reprocesar notificaciones `failed`.
- Un test end-to-end que reproduzca `notifications.jsonl` contra los fixtures y verifique el estado final.

