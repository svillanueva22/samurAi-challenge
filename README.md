# Mini panel de vendedor de Mercado Libre

Servicio que recibe notificaciones de Mercado Libre por webhook, mantiene el estado de las órdenes y su stock y arma una cola de despacho. El enunciado completo está en [`ENUNCIADO.md`](ENUNCIADO.md).

| Etapa | Estado |
|---|---|
| 1. Ingesta de órdenes | ✅ Hecha |
| 2. Stock compartido entre publicaciones | En curso |
| 3. Cola de despacho | Pendiente |
| 4. Tests, README y `PROMPTS.md` | Este README y los tests crecen con cada etapa |
| 5. Front (opcional) | Pendiente |

Stack: Python 3.11+, FastAPI, Pydantic v2, SQLite (aiosqlite), httpx. Tests con pytest, pytest-asyncio y respx.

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
| `MELI_API_URL` | `http://localhost:8080` | La API de Meli (el mock). |
| `MELI_TIMEOUT_SECONDS` | `5` | Timeout de cada request a Meli. |
| `DB_PATH` | `meli.db` | Archivo SQLite. Se recrea en cada arranque. |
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
uvicorn main:app --port 3000

# Terminal 3: dispara las notificaciones de los fixtures contra el webhook
python meli-challenge-fixtures/mock_meli.py fire --url http://127.0.0.1:3000/webhooks/meli --delay 0.2
```

### Tests

```bash
cd backend && pytest
```

Corren contra un SQLite real (un archivo temporal nuevo por test, creado con el `schema.sql` de producción) y contra la API de Meli simulada con respx. No hace falta levantar el mock.

## API

| Método | Ruta | Qué hace |
|---|---|---|
| `POST` | `/webhooks/meli` | Recibe una notificación de Meli, la encola y responde `200 {"result": "enqueued" \| "duplicate" \| "ignored"}`. Un body inválido da 422. |
| `GET` | `/orders` | Lista las órdenes, filtrables por `status` y `logistic_type`, de la más nueva a la más vieja, con sus ítems. |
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
├── adapters/       # implementan los ports: sqlite/ y meli/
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

## Qué está flojo

## Qué haría con un día más

