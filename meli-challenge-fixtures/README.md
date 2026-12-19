# Fixtures — Desafío técnico (mini panel de vendedor Meli)

Estos archivos imitan lo que devuelve la API de Mercado Libre. El formato sigue el de la API pública
(`/orders/{id}`, `/items/{id}`, notificaciones) simplificado a los campos que importan para el ejercicio.
No necesitás credenciales ni cuenta de test.

| Archivo | Qué es |
| --- | --- |
| `items.json` | Las 8 publicaciones del vendedor. El SKU está en `seller_custom_field` del ítem o de cada variación (también en el atributo `SELLER_SKU`). |
| `stock.json` | Stock inicial por SKU en el depósito del vendedor. Es la fuente de verdad del stock. |
| `orders/{id}.json` | Detalle de cada orden, como lo devuelve `GET /orders/{id}`, en su estado final. El envío viene embebido en `shipping_details` (en la API real se pide aparte con `GET /shipments/{id}`). |
| `orders/_versions/{id}/N.json` | Para las órdenes que cambian de estado (por ejemplo: paga y después cancelada), cada versión en orden. El mock las usa para responder con el estado vigente en cada momento. |
| `notifications.jsonl` | Las notificaciones en el orden en que llegan, una por línea. |
| `mock_meli.py` | Servidor mock + disparador de notificaciones. Python 3.8+, sin dependencias. |

## Uso del mock

```bash
# Terminal 1: API mock en http://localhost:8080
python mock_meli.py serve

# Terminal 2: dispara las notificaciones contra tu webhook, una cada 200 ms
python mock_meli.py fire --url http://localhost:3000/webhooks/meli --delay 0.2
```

Endpoints del mock:

- `GET /orders/{id}` → `orders/{id}.json`, o 404 si no existe.
- `GET /items/{id}` → el ítem, o 404.
- `GET /items` → todas las publicaciones.
- `GET /stock` → `stock.json`.

**Las órdenes cambian con el tiempo, como en la API real.** Cuando `fire` dispara una notificación, el mock
responde `GET /orders/{id}` con la versión de la orden vigente en ese momento (la última de
`orders/_versions/{id}/` cuyo `last_updated` es anterior al `sent` de la notificación). Una orden puede
venir `paid` en la primera consulta y `cancelled` en la segunda. Fuera de `fire`, el mock devuelve el estado final.

Si preferís no levantar el servidor, leé los archivos directamente: `notifications.jsonl` en orden y, para
cada recurso, `orders/{id}.json` o, si existe `orders/_versions/{id}/`, la versión vigente al `sent` de la
notificación. El resultado esperado es el mismo.

## Campos que importan

**Notificación** (`topic` puede ser `orders_v2`, `items` o `questions`; solo `orders_v2` interesa):

```json
{"_id": "…", "resource": "/orders/2000006523481", "user_id": 468424240, "topic": "orders_v2",
 "application_id": 5503910054141466, "attempts": 1, "sent": "2026-10-20T12:15:02.129Z", "received": "…"}
```

**Orden**: `id`, `status` (`paid` / `confirmed` = pendiente de pago / `cancelled`), `date_closed` (fecha de pago),
`order_items[].item.id`, `order_items[].item.variation_id`, `order_items[].item.seller_custom_field` (SKU),
`order_items[].quantity`, `order_items[].listing_type_id`, `shipping_details.logistic_type`, `payments[].status`.

**Ítem**: `id`, `status`, `seller_custom_field` (SKU, puede ser `null`), `listing_type_id`,
`variations[].id`, `variations[].seller_custom_field`, `variations[].available_quantity`.

Las fechas de las órdenes vienen con el offset que usa Mercado Libre. Fijate cuál es.
