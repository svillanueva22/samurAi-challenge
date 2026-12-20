# Contrato entre el front y el servicio

Este documento resume lo que el front consume del back, tal como está implementado. Los tipos exactos están en `src/api/types.ts`, y si algo de acá no coincide con el back, manda el back.

## Conexión

- El front llama a `/api/...`.
  - En desarrollo, el proxy de Vite le saca el prefijo y reenvía el request a `API_PROXY_TARGET`, que por defecto es `http://127.0.0.1:3000`. Por eso no hace falta CORS.
  - Usá `127.0.0.1` y no `localhost`, porque en Windows `localhost` prueba IPv6 primero.
- Las fechas llegan en ISO con offset. Los días (`required_dispatch_date`) llegan como `YYYY-MM-DD` y representan el día calendario argentino. Los montos llegan como string decimal exacto.
- Errores: el body es `{"detail": "..."}`. El cliente los convierte en dos tipos:
  - `ApiError`, con `status` y `message`, cuando el servicio responde con un error;
  - `NetworkError`, cuando no se puede llegar al servicio.

## Paginación

Todos los listados del back están paginados con la convención del repo:

- query params `page` y `page_size` (máximo 100);
- body con un array JSON plano;
- headers `X-Total-Count` y `Link` (`first`, `prev`, `next` y `last`);
- si se pide una página mayor que la última, se devuelve la última (clamp).

Cómo los consume el front:

| Listado | Cómo | Por qué |
|---|---|---|
| Cola, Stock, Alertas, Items | `getAllPages`: pide `page_size=100` y sigue `Link rel="next"` hasta el final | La vista necesita la lista entera para agrupar, filtrar en el cliente y contar |
| Órdenes | `useInfiniteQuery` con `page_size=50` y "Ver más" (`fetchNextPage`) | Crece sin límite. La cantidad total sale de `X-Total-Count` |

`Page<T>` en el front es `{ items, total, nextPath }`. `total` sale de `X-Total-Count`.

## Endpoints

| Método y ruta | Hook | Devuelve |
|---|---|---|
| `GET /dispatch` | `useDispatchQueue()` | `Page<QueuedOrder>`, ya en orden de preparación |
| `POST /dispatch/{order_id}/done` | `useMarkDispatched()` | 200 con la orden. 404 si nunca entró a la cola; 409 si se sacó o ya no está paga |
| `DELETE /dispatch/{order_id}` | `useRemoveFromDispatch()` | 204. 404 si nunca entró a la cola; 409 si ya se despachó |
| `GET /orders?status=&logistic_type=` | `useOrders(filters)` | páginas de `ListedOrder`, filtradas por el servicio |
| `GET /orders/unfulfillable` | `useUnfulfillableOrders()` | `Page<UnfulfillableOrder>` |
| `GET /stock` | `useStock()` | `Page<StockEntry>`, primero los SKU con menos stock |
| `GET /stock/{sku}` | `useSkuStock(sku)` | `SkuStock` |
| `GET /items` | `useItems()` | `Page<Publication>` |

Hay tres endpoints que las vistas no usan:

- `GET /dispatch/next`: la próxima orden es la primera de `GET /dispatch`, y tomarla de la misma lista evita que la ventana y la tabla queden desincronizadas.
- `GET /alerts`: es el registro genérico de alertas y no trae los datos de la orden. Ver "Alertas".
- `GET /stock/{sku}`: `GET /stock` ya trae cada SKU con sus publicaciones. El hook `useSkuStock` existe, pero ninguna vista lo llama.

### Cola: `QueuedOrder`

Es la `Order` completa (`id`, `logistic_type`, `date_closed`, `items[{title, sku, quantity, ...}]` y `required_dispatch_date`) más `due_status`.

- `due_status`: `overdue | today | tomorrow | later`. Lo calcula el servicio comparando `required_dispatch_date` con el día actual en hora argentina.
  - En la práctica no debería aparecer `later`, porque la fecha límite es como mucho el día siguiente al pago. Existe para que el valor siempre esté definido si `date_closed` llega en el futuro. Si aparece, la vista lo muestra como un grupo más.
- El orden de la lista es el de preparación: fecha límite, fecha de pago e id. El front no lo reordena.
- Las órdenes sin stock (`insufficient`) no entran a la cola. Eso está confirmado en el back (`_QUEUEABLE_STOCK_STATUSES`).

### Órdenes: `ListedOrder`

Es la `Order` más `fulfillment_status`, que calcula el servicio:

| `fulfillment_status` | Significado |
|---|---|
| `queued` | En la cola |
| `dispatched` | Despachada |
| `removed` | El vendedor la sacó de la cola |
| `insufficient_stock` | Paga, pero falta stock: no entró a la cola |
| `fulfillment` | La despacha Full |
| `awaiting_payment` | Espera el pago |
| `stock_returned` | Cancelada después de descontar stock: el stock se devolvió |
| `cancelled` | Cancelada sin haber descontado |
| `none` | Sin situación de despacho, por ejemplo una orden paga sin envío |

`status` puede traer cualquier valor de Mercado Libre. La vista muestra uno legible para cada valor conocido y, si llega uno desconocido, lo muestra igual sin romperse.

### Alertas: `UnfulfillableOrder`

Son las órdenes con una alerta abierta de stock insuficiente: están pagas, no hay stock y no entraron a la cola. Se ordenan por la alerta más reciente primero.

- `order_id`, `alert_id`, `alerted_at`, `logistic_type` y `date_closed`.
- `required_dispatch_date` y `due_status`: cuándo tendría que salir según la misma regla de la cola. El servicio lo calcula al leer y no lo guarda, porque la orden nunca entró a la cola. Los dos son `null` si la orden no tiene envío o no tiene fecha de pago.
- `lines[]`: una línea por SKU que no alcanzó, con `sku`, `title` (puede ser `null`), `requested`, `available` y `missing`. `available` es el stock que había cuando se detectó la falta.

### Stock: `StockEntry` y `Publication`

- `StockEntry` trae `sku`, `stock`, `counted_at` y `listings[]`.
  - Cada listing es una publicación (`variation_id: null`) o una variación de una publicación que vende ese SKU.
  - Campos de cada listing: `publication_id`, `variation_id`, `title`, `variation_label` (por ejemplo, "Negro / M") y `status`.
  - `status` lo decide el servicio: si la publicación no está activa, vale el estado de la publicación; si está activa, el de la variación. Puede ser `active`, `paused`, `closed`, `under_review` o `inactive`.
- `GET /items` sirve para encontrar las publicaciones sin SKU: son las que tienen alguna variación con `sku: null`.

## Datos del servidor en el front

- Las consultas se refrescan solas cada 10 segundos (`createQueryClient`), porque las órdenes llegan por webhook.
- Si un refresco de fondo falla, TanStack Query conserva los datos anteriores. Cada vista decide qué mostrar en este orden:
  1. si hay `data`, la muestra;
  2. si no hay datos y hay `isError`, muestra `ErrorState` con "Reintentar" (`refetch`);
  3. si no, muestra `LoadingState`.
- Después de despachar o de sacar una orden de la cola (incluso si falla, porque un 409 significa que la orden ya salió por otro lado), se invalidan `dispatch` y `orders`. Esas acciones no mueven stock ni alertas, así que esas consultas no se invalidan.

## Código compartido (congelado desde la Fase 0)

- `src/api/`: el cliente (`getPage`, `getAllPages`, `post`, `del`, `ApiError`, `NetworkError`), los tipos y los hooks.
- `src/ui/`: `Button` (con `to` funciona como `Link`), `IconButton`, `Icon`, `StatusPill`, `Callout`, `FilterGroup`, `PageHeader`, `EmptyState`, `ErrorState`, `LoadingState` y `AppNav`.
- `src/lib/format.ts`: `formatDateTime`, `formatLongDate`, `formatAmount`, `logisticLabel`, `plural` y `capitalize`.
- `src/test/`:
  - `renderApp(path)` renderiza la app con su router;
  - `server`, `API`, `pageResponse` y `errorResponse` son los helpers de MSW;
  - los builders `make*` están en `data.ts`.

Las vistas no llaman a `fetch` directamente. Si una vista necesita un cambio en el código compartido, lo pide en su informe.
