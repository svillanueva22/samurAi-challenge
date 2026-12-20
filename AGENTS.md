# AGENTS.md

Guía para agentes que trabajan en este repo. Leela entera antes de tocar código.

## Proyecto

Desafío técnico de `ENUNCIADO.md`: un mini panel de vendedor de Mercado Libre. Recibe notificaciones de Meli por webhook, mantiene órdenes y stock, y arma una cola de despacho.

- `backend/`: Python 3.11+, FastAPI, Pydantic v2, aiosqlite, httpx.
- `frontend/`: panel web del vendedor. React 19, Vite, TypeScript estricto, React Router y TanStack Query. Ver [Frontend](#frontend).
- `design/`: referencias visuales y CSS del sistema de diseño que usa el panel.
- `meli-challenge-fixtures/`: fixtures y `mock_meli.py`, que imita la API de Meli y dispara las notificaciones.
- `docs/plans/{feature}/plan.md`: un plan por feature. **Leé el plan de la feature antes de implementar.** 

## Comandos

```bash
./test.sh                               # todos los tests, del servicio y del panel, desde la raíz
cd backend && pytest                    # solo los del servicio; la venv está en backend/.venv
cd backend && ruff check --fix . && ruff format .   # lint y formato; tienen que quedar limpios
cd backend && uvicorn main:app --port 3000
python meli-challenge-fixtures/mock_meli.py serve
cd frontend && npm run dev              # panel en http://localhost:5173; necesita el servicio en el 3000
cd frontend && npm test                 # solo los del panel
cd frontend && npm run format && npm run lint && npm run typecheck   # tienen que quedar limpios
```

## Criterio general

**Todo se construye como producción.** No se aceptan simplificaciones del tipo "para el challenge alcanza, lo documento como trade-off". Si una decisión production-grade no está clara, preguntale al usuario en vez de elegir la salida más corta.

## Arquitectura (ports & adapters)

```
backend/src/
├── api/routes/     # valida el input y delega en un servicio; sin lógica de negocio
├── services/       # toda la lógica de negocio
├── domain/
│   ├── models/     # modelos Pydantic inmutables
│   └── ports/      # interfaces ABC
├── adapters/       # implementan los ports: sqlite/, meli/ y files/
├── workers/        # tareas asyncio que se arrancan y se detienen en el lifespan
├── shared/         # agnóstico al dominio: excepciones base, Page[T], helpers puros
└── config/         # settings y dependencias de FastAPI
```

- Los **adapters** solo saben *cómo* conseguir o guardar los datos. No toman decisiones de negocio.
- **Un servicio solo usa los ports de su propia entidad de dominio.** Las llamadas entre dominios van de servicio a servicio, y cada servicio después baja directo a sus adapters.
  - Ejemplo: `NotificationsService` no puede usar `MarketplaceOrdersPort` ni `OrdersPort`. Tiene que llamar a `OrdersService`, que es el dueño de esos ports.

### Naming de ports

- Los ports van por **entidad de dominio**, nunca por proveedor. El archivo es `<entidad>_port.py` y la clase `<Entidad>Port`.
- Si hay dos ports de la misma entidad, el rol los distingue: `OrdersPort` es nuestra base y `MarketplaceOrdersPort` es el marketplace remoto. "Marketplace" nombra el rol, no a Meli. Los otros ports actuales son `MarketplacePublicationsPort`, `NotificationsPort`, `StockPort`, `WarehouseStockPort`, `PublicationsPort` y `AlertsPort`.
- El proveedor solo aparece en los adapters: `MeliOrdersAdapter`, `SqliteOrdersAdapter`, `SqliteNotificationsAdapter`.
- La abstracción alcanza **solo al naming y a los modelos de dominio**:
  - "Meli" no aparece en ports ni en modelos (por ejemplo, `MarketplaceNotification`).
  - El adapter traduce la forma de la respuesta HTTP (`order_items`, `shipping_details`, `seller_custom_field`) a los modelos de dominio.
- **Las reglas de negocio que dependen de Meli se quedan en los servicios, no en los adapters.** Por ejemplo, qué `topic` interesa o cómo se parsea `resource` (`/orders/{id}`). El negocio está basado en Meli, así que no muevas esa lógica al adapter para hacerlo "agnóstico". 
- Los ids externos siguen siendo `int`. Es una decisión consciente.

## Dominio y datos

- **Hay un solo vendedor.** No hay `seller_id` en las tablas ni filtros por vendedor en los endpoints. El id del vendedor está en settings (`SELLER_ID`) y solo se usa para ignorar notificaciones de otro `user_id`.
- **SQLite se recrea en cada arranque** (`reset_database` en el `lifespan`). No hay migraciones ni hace falta sobrevivir reinicios. Lo que sí importa:
  - el estado se mantiene mientras corre el proceso,
  - las escrituras concurrentes no se pisan. Para eso se usan transacciones `BEGIN IMMEDIATE` (`transaction()`), chequeo de versión con `last_updated` y `read_transaction()` para lecturas consistentes.
- Las fechas se guardan como TEXT, en UTC y con formato fijo (`to_db_datetime` / `from_db_datetime`). Rechazan fechas sin zona horaria.
- Los montos son `Decimal` en el dominio y TEXT en la base.
- **Webhook de Meli:** valida la notificación, la persiste en la cola de SQLite (`notifications`) y responde 200 enseguida. Un worker la procesa: busca la orden y la guarda. Si falla, reintenta con backoff exponencial. El detalle de estados y errores está en `docs/plans/orders_ingestion/plan.md`.
- `now` llega por parámetro (o un `clock` inyectado), así los tests no dependen del reloj.

## Convención de API: paginación

- Query params: `?page=&page_size=`. `page` empieza en 1.
- El body es un **array JSON plano**. La metadata va en headers:
  - `X-Total-Count`,
  - `Link` (RFC 8288) con `first`, `prev`, `next` y `last`. Las URLs son relativas y conservan los filtros.
- **Clamp:** si se pide una página mayor que la última, se devuelve la última con su contenido. Nunca una página vacía ni un error. Los links se calculan con la página efectiva.
- Un array sin paginar solo se usa para conjuntos acotados por naturaleza.
- El dominio y los ports usan `Page[T]`. El cálculo vive en funciones puras de `src/shared/pagination.py`, y `src/api/pagination.py` solo lee el request y escribe los headers.

## Frontend

- **Leé `frontend/CONTRATO.md` antes de tocar el panel:** qué endpoints consume, con qué tipos y cómo pagina. Si cambiás un endpoint que usa el panel, actualizalo.
- **Las reglas de negocio se quedan en el servicio.** El panel muestra datos y dispara acciones: no calcula stock, fechas de despacho ni el orden de la cola.
- Las vistas están en `src/pages/`, una carpeta por vista. No llaman a `fetch`: usan los hooks de `src/api/`.
- No hay estado global. Los datos del servidor viven en TanStack Query y los filtros de Órdenes en la URL.
- Los componentes compartidos están en `src/ui/` y las funciones de formato en `src/lib/`.
- Los tests usan Vitest, Testing Library y MSW, y van al lado de lo que prueban (`ColaPage.test.tsx`). La skill de testing es solo para el backend.

## Tests

**Seguí la skill `.claude/skills/testing/SKILL.md`** al crear, modificar o revisar cualquier test. En resumen:

- Estructura AAA con los comentarios exactos.
- Los tests van solo en `tests/adapters/` y `tests/services/`. La excepción es `tests/shared/`, acotada a funciones puras.
- No hay `assert_called*` ni tests de rutas o modelos.

La skill se escribió para otro proyecto (Postgres/Supabase). Acá, su parte de base de datos se aplica así:

- La base de test es un SQLite real, en un archivo temporal nuevo por test, creado con el `schema.sql` de producción.
- El dataset fijo está en `tests/adapters/sqlite/fixtures/initial-test-data.sql`.
- `count_rows_where` está en `tests/adapters/sqlite/conftest.py`.

Se corren con un solo comando: `cd backend && pytest`. Para correrlos junto con los del panel, `./test.sh` desde la raíz.

## Forma de trabajo

- **Commits:** no commitees por tu cuenta. El usuario revisa cada paso y commitea, o te pide explícitamente que commitees un lote puntual. Cuando lo hagas:
  - usá conventional commits en inglés (`feat:`, `test:`, `docs:`),
  - separá los commits por unidad lógica.
- **Planes:** cada feature tiene su plan en `docs/plans/{feature}/plan.md`. Actualizalo mientras implementás: marcá con ✅ los pasos hechos y corregí cualquier desviación. Un plan desactualizado engaña a los próximos agentes.
- **Idioma:**
  - los docs y docstrings van en español,
  - el código, comentarios y los identificadores van en inglés.
- **Conflictos:** si el pedido del usuario choca con la skill de testing o con alguna convención de este archivo, avisá y proponé una salida. No lo resuelvas en silencio.
