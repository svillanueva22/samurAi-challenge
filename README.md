# Mini panel de vendedor de Mercado Libre

Servicio que recibe notificaciones de Mercado Libre por webhook, mantiene el estado de las órdenes y su stock y arma una cola de despacho. Un panel web (`frontend/`) muestra la cola, el stock, las órdenes y las ventas sin stock. El enunciado completo está en [`ENUNCIADO.md`](ENUNCIADO.md).

Stack del servicio: Python 3.11+, FastAPI, Pydantic v2, SQLite (aiosqlite), httpx. Tests con pytest, pytest-asyncio y respx. Lint y formato con ruff.

Stack del panel: React 19, Vite 8, TypeScript estricto, React Router y TanStack Query. Tests con Vitest, Testing Library y MSW. Lint con oxlint y formato con Prettier.

## Cómo correrlo

### Requisitos

- Python 3.11 o superior (se desarrolló con 3.14).
- Node y npm, para el panel: Node 22.22 o superior dentro de la 22, la 24 o la 26 en adelante. Es lo que piden los `engines` de las dependencias (react-router pide `>=22.22.0` y Vitest `^22.12.0 || ^24.0.0 || >=26.0.0`). Se desarrolló y probó con Node 24.14.1 y npm 11.11.0.

### Instalación

#### Servicio

Desde `backend/`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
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

#### Panel

```bash
cd frontend && npm install
```

El panel no tiene `.env`. Llama a `/api/...` y el proxy de Vite le saca el prefijo y reenvía el request al servicio, así que no hace falta CORS. El proxy funciona igual en `npm run dev` y en `npm run preview`.

| Variable | Default | Para qué |
|---|---|---|
| `API_PROXY_TARGET` | `http://127.0.0.1:3000` | A dónde reenvía `/api` el proxy de Vite. Va `127.0.0.1` por lo mismo que `MELI_API_URL`: uvicorn solo escucha en IPv4. |

Para apuntar a otro servicio, por ejemplo uno en el puerto 3001:

```bash
API_PROXY_TARGET=http://127.0.0.1:3001 npm run dev          # bash
$env:API_PROXY_TARGET='http://127.0.0.1:3001'; npm run dev  # PowerShell
```

### Levantar todo

Hacen falta cuatro terminales, en este orden:

```bash
# Terminal 1: API mock de Meli en http://localhost:8080
python meli-challenge-fixtures/mock_meli.py serve

# Terminal 2: el servicio en http://127.0.0.1:3000 (desde backend/, con la venv activada)
# Al arrancar carga items.json y stock.json; si fallan (o el stock es de otro vendedor), no arranca.
uvicorn main:app --port 3000

# Terminal 3: el panel en http://localhost:5173 (desde frontend/)
npm run dev

# Terminal 4: dispara las notificaciones de los fixtures contra el webhook
python meli-challenge-fixtures/mock_meli.py fire --url http://127.0.0.1:3000/webhooks/meli --delay 0.2
```

Abrí **http://localhost:5173**. Antes de `fire` la cola y las órdenes están vacías y el stock ya está cargado. El panel vuelve a pedir los datos cada 10 segundos, así que las órdenes que llegan o se cancelan mientras corre `fire` aparecen solas.

Para empezar de cero, reiniciá el servicio (recrea la base) y volvé a correr `fire`.

### Problemas conocidos

- **El panel no abre en `127.0.0.1:5173`.** En Windows, Vite escucha solo en `localhost` (IPv6). Abrilo en `http://localhost:5173`.
- **El servicio no arranca: `seller_id Field required`.** Falta `backend/.env`. Pasa en un clone o en un worktree nuevo, porque `.env` no se versiona. Copiá `.env.example` como en [Instalación](#servicio).
- **El servicio no arranca: `[Errno 10048] error while attempting to bind on address ('127.0.0.1', 3000)`.** Hay otro proceso en el puerto 3000, en general un uvicorn anterior. Para ver cuál es, `netstat -ano | findstr :3000` muestra su PID en la última columna. Cerralo o levantá el servicio en otro puerto y apuntá el panel ahí con `API_PROXY_TARGET`.
- **Un segundo `npm run dev` falla con `Found another Vite dev process`.** Vite 8 no deja correr dos servidores de desarrollo del mismo proyecto. Usá el que ya está o, si necesitás dos (por ejemplo, contra servicios distintos), levantá el segundo desde `frontend/` con `npx vite --port 5174 --bypass-lock`.

### Tests

```bash
cd backend && pytest
```

Corren contra un SQLite real (un archivo temporal nuevo por test, creado con el `schema.sql` de producción) y contra la API de Meli simulada con respx. No hace falta levantar el mock.

```bash
cd frontend && npm test              # una corrida
cd frontend && npm run test:watch    # modo watch
```

Los del panel corren en jsdom y la API se simula con MSW, así que no hace falta levantar el servicio. Un request sin handler hace fallar el test.

### Lint y formato

```bash
cd backend && ruff check . && ruff format --check .   # verificar
cd backend && ruff check --fix . && ruff format .     # corregir
```

La configuración está en `backend/pyproject.toml` (`[tool.ruff]`): líneas de 100 caracteres y reglas de pycodestyle, pyflakes, isort, bugbear, pyupgrade, naming, datetimes sin zona, async y pytest, entre otras.

```bash
cd frontend && npm run typecheck && npm run lint && npm run format:check   # verificar
cd frontend && npm run format                                              # corregir el formato
```

### Build del panel

```bash
cd frontend && npm run build     # chequea tipos y genera frontend/dist
cd frontend && npm run preview   # sirve el build en http://localhost:4173, con el mismo proxy a /api
```

## API Doc

| Método | Ruta | Qué hace |
|---|---|---|
| `POST` | `/webhooks/meli` | Recibe una notificación de Meli, la encola y responde `200 {"result": "enqueued" \| "duplicate" \| "ignored"}`. Un body inválido da 422. |
| `GET` | `/orders` | Lista las órdenes, filtrables por `status` y `logistic_type`, de la más nueva a la más vieja, con sus ítems, su `stock_status`, sus campos de despacho (`required_dispatch_date`, `dispatched_at`, `dispatch_removed_at`) y un `fulfillment_status` que resume en qué quedó la orden en el depósito (en la cola, despachada, falta stock, etc.). |
| `GET` | `/orders/unfulfillable` | Las órdenes pagas con una alerta de stock abierta, con lo que falta por SKU y la fecha en que tendrían que haber salido según la regla de la cola. Esa fecha se calcula al leer y no se guarda, porque la orden nunca entró a la cola. |
| `GET` | `/stock` | Un registro por SKU con su stock y dónde se vende (publicación o variación y su estado), primero los de menos stock. |
| `GET` | `/stock/{sku}` | Stock actual del SKU y las publicaciones que lo venden, con todas sus variaciones. 404 si el SKU no existe. |
| `GET` | `/items` | Las publicaciones con su estado y el de sus variaciones, ordenadas por id. |
| `GET` | `/alerts` | Las órdenes pagas que no se pudieron cumplir por falta de stock, de la más nueva a la más vieja. Filtrable por `resolved`. |
| `GET` | `/dispatch` | La cola completa en orden de preparación, con un `due_status` por orden (`overdue`, `today`, `tomorrow` o `later`) calculado contra el día actual en hora argentina. Recorre el índice de la cola sin ordenar aparte. |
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

El panel:

```
frontend/src/
├── api/            # cliente HTTP, tipos del contrato y un hook de TanStack Query por recurso
├── ui/             # componentes compartidos del sistema de diseño
├── lib/            # formato de fechas, montos y textos; funciones puras
├── pages/          # una carpeta por vista: cola/, stock/, ordenes/ y alertas/
├── styles/         # CSS del sistema de diseño (design/) y ajustes propios
└── test/           # servidor MSW, builders de datos y render con router y query client
```

Qué consume el panel del servicio y cómo está en [`frontend/CONTRATO.md`](frontend/CONTRATO.md).

## Decisiones de diseño y trade-offs

El detalle de la implementación de cada feature está en los planes de [`docs/plans/{feature}`](docs/plans/). 

- Usé SQLite para recrear todas las estructuras como si estuvieran en una BD en producción. Me pareció lo más realista para un servicio en producción. Todas las estructuras fueron diseñadas como esquemas relacionales en la BD.
- Se recrea la BD y el servicio en cada arranque. No hay persistencia entre ejecuciones. Me pareció adecuado para los fines del challenge.
- Diseñé las tablas para soportar solo un vendedor. Las órdenes del dataset eran todas del mismo user_id. Entiendo que las integraciones se hacen por vendedor, por eso armé las tablas así. Si no, se agregaría una tabla users y una foreign key en todas las tablas para distinguir de qué vendedor es cada orden.
- Normalicé todas las fechas a UTC y para la dispatch date se calcula después el horario contra UTC-3
- El webhook encola la notificación y despierta a un worker asincrónico para hacer el fetch de la orden para responderle 200 rápido a Meli y que no reenvíe la notificación.
- Diagramé la relación SKU <-> variaciones <-> publicaciones como 3 tablas. Cada publicación puede tener N variaciones y un SKU N variaciones en distintas publicaciones.
- Todos los items tienen al menos una variación. Chequeos de stock no negativo en capa de servicios y con un CHECK en la BD (stock no negativo no me parece regla de negocio, es regla de integridad)
- Los ítems sin SKU no tienen stock que descontar: la orden se toma igual, queda con `stock_status = untracked` y entra a la cola de despacho.
- Las órdenes pagadas antes del conteo de `stock.json` (`as_of`) no descuentan stock, porque el conteo ya las incluye. Quedan `counted_in_snapshot` y entran a la cola.
- Las órdenes Full (`fulfillment`) no descuentan stock ni entran a la cola de nuestro warehouse.
- Si no alcanza el stock para cumplir una orden, la orden queda en `insufficient`, se crea una alerta y no entra a la cola porque no se puede despachar. El stock se asigna por orden de llegada, no por fecha de pago.
- La cola de despacho es un índice parcial sobre la tabla `orders`. Es un B-tree sobre `(required_dispatch_date, date_closed, id)` con un `WHERE` asegurando pertenencia a la cola, así que ordena con los criterios de la cola.
- Se separa el estado de una orden en Meli del estado de una orden en el warehouse. En Meli la orden puede estar paid, pero si en el warehouse no tiene stock no se pone en la cola porque no se podría despachar. El índice de la cola solo afecta a las órdenes cuyos estados de Meli y del warehouse sean aptos para despachar y luego ordena.
- No armé la cola en memoria porque no me pareció realista para producción y con un índice se puede pasar así como está a una BD de Postgres y estar apto para producción.


**Complejidad** (con `n` órdenes en la cola):

| Operación | Costo | Por qué |
|---|---|---|
| `GET /dispatch/next` | O(log n) | Busca la primera entrada del índice; no ordena. |
| Encolar (`sync_order`) | O(log n) | `UPDATE` por PK más la inserción en el índice. |
| `done` / `DELETE` / cancelación de Meli | O(log n) | `UPDATE` por PK más el borrado en el índice. Sacar del medio cuesta lo mismo que sacar la primera. |
| Recorrer la cola en orden | O(log n + k) | Recorre el índice, que ya está ordenado (`k` = órdenes que se leen). |

### Panel

El detalle está en [`docs/plans/frontend/plan.md`](docs/plans/frontend/plan.md).

- No hay estado global. Los datos del servidor viven en la caché de TanStack Query y los filtros de Órdenes en la URL (`?status=&logistic_type=`), así que un link filtrado se puede compartir.
- El panel vuelve a pedir los datos cada 10 segundos. Las órdenes llegan por webhook y no hay canal de push al navegador.
- Despachar o sacar una orden de la cola espera la respuesta del servicio y, salga bien o mal, vuelve a pedir la cola y las órdenes. No hay update optimista: la fuente de verdad es el servicio. Si falla, se avisa y la tabla muestra lo que diga el servicio. Un 404 o 409 se informa como "ya no estaba en la cola", porque en general es una cancelación que llegó por webhook.
- La cola, el stock y las alertas se piden enteros (`page_size=100` siguiendo `Link rel="next"`), porque la vista agrupa y cuenta sobre la lista completa. Órdenes crece sin límite, así que se pagina de a 50 con "Ver más" y el total sale de `X-Total-Count`.
- La cola usa el orden que devuelve `GET /dispatch` y no lo reordena. La "Próxima a preparar" es la primera de esa misma lista, así la ventana y la tabla no se desincronizan.
- Las ventas sin stock tienen su propio endpoint (`GET /orders/unfulfillable`) en vez de reutilizar `GET /alerts`. `/alerts` es el registro de alertas y no trae los datos de la orden que necesita la vista.


## Mejorable

- **La regla de fecha usa días corridos.** No hay fines de semana ni feriados: una orden pagada un sábado a la tarde tiene required_dispatch_date el domingo.
- **Una orden `insufficient` (sin stock) no vuelve a evaluarse sola cuando entra stock.** Entra a la cola solo si llega una versión nueva de la orden.
- **Una orden cancelada después de despachar devuelve el stock al instante**. Podría haber un estado awaiting_return para la transición desde que la orden es cancelada hasta que físicamente llega al warehouse.
- **"Ver más" en Órdenes pagina por offset.** Si llega una orden nueva entre una página y la siguiente, la lista puede repetir una orden o saltearse una. Se arregla con paginación por cursor en `GET /orders`.
- **"Pausamos N publicaciones" en Stock puede contar de más.** El modelo de publicación no guarda por qué está pausada, así que una que pausó el vendedor a mano se cuenta igual que una pausada por falta de stock.
- **El nombre de un SKU en Stock sale de su primera publicación.** No hay un nombre de producto propio: si el SKU se vende en varias publicaciones con títulos distintos, se muestra el de la primera.
- **La ventana "Próxima a preparar" no tiene botón para sacarla de la cola.** Hay que hacerlo desde su fila en la tabla.

## Qué haría con un día más

- Armaría un panel de información más sólido para el vendedor. Todos los datos que pueden haber en la BD no sirven si un vendedor no los puede ver y entender y sacarles provecho.
- Días hábiles y feriados en la regla de fecha.
- Un `stock_status` para la devolución física de una orden cancelada después de despachar.
- Reevaluar las órdenes `insufficient` cuando entra stock, sin esperar a una versión nueva.

