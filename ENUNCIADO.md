# Desafío técnico — Software Engineer Jr (Mini panel de vendedor Meli)

## Contexto

Somos integradores de Mercado Libre: nuestros clientes son vendedores que operan varias publicaciones y necesitan que su stock, sus órdenes y sus envíos estén sincronizados sin intervención manual. Este desafío es una versión mini de ese problema.

Vas a construir un servicio que recibe notificaciones de Mercado Libre, mantiene el estado de órdenes y stock, y decide qué pedido se prepara a continuación. No hace falta conectarse a la API real: te damos los payloads con el mismo formato que usa Mercado Libre.

## Reglas

- **Tiempo estimado: 4 horas** para las Etapas 1 a 4. No es un límite estricto, pero diseñamos el ejercicio para ese tiempo y lo evaluamos con esa expectativa. Preferimos tres etapas bien hechas que cuatro a medias. La Etapa 5 (front) es opcional y suma aparte: no la empieces si las anteriores no están firmes.
- **Usá IA.** Cursor, Claude Code, Copilot, ChatGPT, lo que uses normalmente. Queremos ver cómo trabajás con esas herramientas, no cómo trabajarías sin ellas. Vas a documentar su uso en `PROMPTS.md` (ver Etapa 4).
- **Commits frecuentes.** Mínimo un commit por etapa, idealmente varios. No hagas squash: el historial es parte de la entrega.
- **Lenguaje y framework a elección.** Podés exponer una API HTTP o una CLI; elegí lo que te permita avanzar más rápido.
- **Entrega:** link a un repo (GitHub, GitLab) dentro de los 5 días corridos de recibido el enunciado. En la llamada posterior te vamos a pedir que extiendas el código en vivo, así que dejalo en un estado que puedas retomar.

## Entregables

1. Código fuente con historial de git.
2. `README.md`: cómo correrlo, decisiones de diseño (con sus trade-offs) y qué dejarías para después.
3. `PROMPTS.md`: cómo usaste la IA (detalle en la Etapa 4).
4. Tests ejecutables con un solo comando.

## Etapa 1 — Ingesta de órdenes

Mercado Libre no te manda la orden completa: te manda una notificación con el recurso que cambió, y vos tenés que ir a buscarlo. Así:

```json
{
  "_id": "a1f3c9e2-4b7d-4e81-9c6f-2d5a8b1e7f90",
  "resource": "/orders/2000006523481",
  "user_id": 468424240,
  "topic": "orders_v2",
  "application_id": 5503910054141466,
  "attempts": 1,
  "sent": "2026-10-20T13:02:11.129Z",
  "received": "2026-10-20T13:02:11.106Z"
}
```

El zip incluye `mock_meli.py`, un servidor que imita la API de Meli (`GET /orders/{id}`, `GET /items/{id}`) y un comando que dispara las notificaciones a tu webhook, una por una, como lo haría Meli. Si preferís no levantar un servidor, los mismos datos están como archivos en `orders/` y `notifications.jsonl` (el `README.md` del zip explica cómo leerlos, incluidas las órdenes que cambian de estado en `orders/_versions/`).

Lo que tiene que hacer tu servicio:

1. Recibir notificaciones (`POST /webhooks/meli` o leer el archivo), ignorar las que no sean `orders_v2` y buscar la orden en la API mock.
2. Persistir las órdenes con sus ítems (la persistencia puede ser en memoria, SQLite o lo que quieras; aclaralo en el README).
3. Exponer un listado de órdenes filtrable por `status` y por `logistic_type` del envío.

Cosas que pasan en la vida real y pasan en los fixtures: Meli reintenta notificaciones, así que te pueden llegar repetidas. También pueden llegar desordenadas, y alguna puede apuntar a un recurso que devuelve 404. Tu servicio no se tiene que caer ni duplicar datos por eso.

## Etapa 2 — Stock compartido entre publicaciones

Un vendedor tiene un producto físico (identificado por SKU) publicado en varias publicaciones a la vez: una con envío gratis, otra en otra categoría, otra con variaciones de talle y color. En Meli, el SKU vive en `seller_custom_field` del ítem o de cada variación. El stock real está en `stock.json` (el depósito del vendedor), y `items.json` tiene las publicaciones.

Lo que tiene que hacer tu servicio:

1. Al arrancar, cargar `items.json` y `stock.json` y construir la relación SKU → publicaciones/variaciones.
2. Cuando una orden pasa a `paid`, descontar la cantidad vendida del stock del SKU. Si el stock llega a 0, marcar como `paused` todas las publicaciones (y variaciones) que vendan ese SKU. Si una orden pasa a `cancelled` después de haber estado paga, devolver el stock y reactivar lo que corresponda.
3. Exponer `GET /stock/{sku}` con la cantidad actual y la lista de publicaciones afectadas, y `GET /items` con el estado de cada publicación.

Pensá bien el modelo: una orden puede tener dos ítems distintos que en realidad son el mismo SKU. Una publicación puede tener variaciones con SKUs distintos. Y hay ítems sin SKU: decidí qué hacer con ellos y documentalo. Las órdenes con envío Full (`logistic_type: fulfillment`) se despachan desde el depósito de Meli, así que no descuentan stock del depósito del vendedor.

En esta etapa nos interesa la estructura de datos que elegís para la relación SKU ↔ publicaciones y cómo garantizás que el stock nunca quede negativo.

## Etapa 3 — Cola de despacho

Cada orden paga tiene un envío con un `logistic_type`, y cada tipo tiene reglas distintas de cuándo hay que tenerlo listo:

| `logistic_type` | Nombre en Meli | Regla de despacho |
| --- | --- | --- |
| `self_service` | Flex | Si se pagó antes de las 14:00 (hora Argentina), sale hoy. Si no, sale mañana. |
| `cross_docking` | Colecta | Sale al día siguiente del pago. |
| `drop_off` | Punto de despacho | Sale al día siguiente del pago. |
| `fulfillment` | Full | No entra en la cola: el stock está en el depósito de Meli. |

La fecha de pago es `date_closed` de la orden. Ojo con la zona horaria: Meli devuelve las fechas con offset, y no siempre es el de Argentina.

Lo que tiene que hacer tu servicio:

1. Mantener una cola de órdenes pendientes de preparar, ordenada por fecha límite de despacho y, a igual fecha, por fecha de pago más antigua.
2. `GET /dispatch/next`: devuelve la próxima orden a preparar sin sacarla de la cola.
3. `POST /dispatch/{order_id}/done`: la marca como despachada y la saca de la cola.
4. `DELETE /dispatch/{order_id}`: la saca de la cola (porque se canceló) aunque esté en el medio.
5. Si llega una cancelación de una orden que ya está en la cola, tiene que salir sola.

En esta etapa nos interesa la estructura de datos que elegís para la cola y la complejidad de cada operación. Mencioná la complejidad en el README.

## Etapa 4 — Tests, README y PROMPTS.md

**Tests.** Escribí los tests que vos considerás necesarios para confiar en que las etapas anteriores funcionan con los fixtures que te dimos. No pedimos cobertura; pedimos que los tests prueben las reglas de negocio y los casos raros que encontraste en los datos. Un solo comando los tiene que correr.

**README.md.** Cómo correr el servicio y los tests, qué decisiones tomaste y por qué, qué sabés que está flojo y qué harías con un día más.

**PROMPTS.md.** Queremos entender cómo trabajás con IA. Incluí:

- Qué herramientas usaste y para qué partes.
- Los 3 a 5 prompts más importantes que escribiste (copiados tal cual) y un resumen de qué te devolvieron.
- Al menos un caso de algo que la IA te generó y que rechazaste, corregiste o reescribiste, y por qué.
- Qué parte del código entendés menos.

Ser honesto acá suma. Decir "esta función la generó la IA y la revisé pero no la reescribiría igual" es una buena respuesta.

## Etapa 5 (opcional) — Front para el vendedor

Si te sobra tiempo, armá una interfaz web para que el vendedor opere sin usar curl. Tecnología a elección (una SPA, HTML renderizado en el servidor, lo que te haga avanzar más rápido). No evaluamos diseño visual: nos importa que sea usable y que esté bien conectada con tu servicio.

Lo que tiene que permitir:

1. **Cola de despacho:** ver las órdenes pendientes en el orden en que hay que prepararlas, separadas por fecha límite, y marcar una como despachada o sacarla de la cola. La lista se tiene que actualizar después de cada acción.
2. **Stock:** ver la cantidad actual de cada SKU y qué publicaciones o variaciones están pausadas.
3. **Órdenes:** ver el listado de órdenes y filtrarlo por `status` y por `logistic_type`.
4. **Alertas:** ver las órdenes que no se pudieron cumplir por falta de stock y requieren atención.

El front consume la API HTTP de tu servicio (si en las etapas anteriores elegiste CLI, para esta etapa necesitás exponer HTTP). Podés agregar los endpoints que te falten. Las reglas de negocio se quedan en el servicio: el front muestra y dispara acciones, no recalcula stock ni fechas de despacho.

Contá en el README cómo levantarlo.

## Los fixtures

Todo está en `meli-challenge-fixtures.zip`. El formato de los payloads sigue el de la API pública de Mercado Libre (`/orders`, `/items`, notificaciones), simplificado a los campos que importan para este ejercicio.

| Archivo | Qué es |
| --- | --- |
| `items.json` | 8 publicaciones del vendedor (MLA…), algunas con variaciones. El SKU está en `seller_custom_field`. |
| `stock.json` | Stock inicial por SKU en el depósito del vendedor. |
| `orders/{id}.json` | Detalle de cada orden, tal como lo devuelve `GET /orders/{id}`, en su estado final. |
| `orders/_versions/{id}/N.json` | Versiones sucesivas de las órdenes que cambian de estado entre notificaciones. |
| `notifications.jsonl` | Las notificaciones en el orden en que llegan, una por línea. |
| `mock_meli.py` | Servidor mock de la API + disparador de notificaciones. Python 3, sin dependencias. |
| `README.md` | Cómo usar todo esto. |

Uso del mock:

```bash
# Terminal 1: levanta la API mock en http://localhost:8080
python mock_meli.py serve

# Terminal 2: dispara las notificaciones contra tu webhook, una cada 200 ms
python mock_meli.py fire --url http://localhost:3000/webhooks/meli --delay 0.2
```

El mock responde `GET /orders/{id}` y `GET /items/{id}` leyendo los archivos, y devuelve 404 cuando no existe el recurso. Si no querés usarlo, podés leer los archivos directamente: el resultado esperado es el mismo.
