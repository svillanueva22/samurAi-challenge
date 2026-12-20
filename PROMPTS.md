# Prompts

## Metodología de Trabajo

- Usé modelos de Claude desde T3 Code, para el armado de los planes de implementación, armado de estructura, implementación y tests. 
- En la Etapa 1, estuve más encima del agente implementador, revisando todos los archivos que proponía para commitear. Así pude detectar algunos errores y patrones incorrectos. A partir de esos comentarios y aclaraciones que le fui haciendo al agente, armé el AGENTS.md
- A partir de la Etapa 2, me concentré más en los planes y dejé la implementación para que la delegue un agente orquestador a otros agentes workers. Cuando termina un worker, tanto el orquestador como yo revisamos el código y el orquestador corré los tests.
- Documenté los planes de cada feature en el directorio `/docs/plans/{feature}`. Me sirve para yo saber lo que está hecho y como referencia para los agentes. El único cuidado que hay que tener con esto es que te puede quedar un plan desactualizado o deprecado y puede ser engañoso para los agentes.

## Prompt Inicial (estructura de proyecto)

### Mi prompt:
```
Lee ENUNCIADO.md
Mi idea es hacer el backend como una API REST con FastAPI, con la siguiente estructura
src
|-api
     |-routes
     |-middlewares
|-adapters
|    |-meli
|    |-sqlite
|-services
|-domain
     |-ports
     |-models
|-shared
|-config

qué te parece? Hacemos los llamados al mock_meli y a nuestra BD de Sqlite en adapters, desde el service a través de los ports. Las rutas llaman a los servicios, solo se encargan de la orquestación, sin lógica de negocio. Toda la lógica de negocio va en los servicios, los adapters solo saben de Cómo conseguir la información de las distintas fuentes e implementan los ports
```
### Resumen de la respuesta:
- Aprobó la estructura (programación contra interfaces, abstracción de proveedores, lógica de negocio en servicio)
- Propuso que `/shared` sea solo para "excepciones/errores comunes y tipos base agnósticos al dominio". Le di el OK
- Se confundió sobre las fuentes de los datos (archivos estáticos o mock_meli), le pregunté de donde había sacado e iteró de nuevo leyendo de nuevo el enunciado, esta vez correctamente
- Le hice algunas aclaraciones más, sobre todo aclarando que su tarea era solo armar el setup inicial, no hacer todo el proyecto y arrancó

## Etapa 1

### Mi prompt:

```
Vamos a implementar la etapa 1 de ENUNCIADO.md
Al finalzar, se espera tener implementadas las rutas
POST /webhooks/meli
GET /orders con query params status y logistic_type
Y para los adapters se desea poder guardar y obtener órdenes con ciertos parámetros de la base de datos de SQLite y poder obtener órdenes y sus items de meli.
Lee la etapa 1, consultame cualquier duda o conflicto que te surga y armá un plan de implementación
```

### Resumen de la respuesta: 
- En el plan inicial decidí hacer la BD para soportar muchos clients. El agente me preguntó como tratar eso en la ruta de nuestro GET /orders, y terminé decidiendo tomar el proyecto como una integración para un único usuario. Esto además porque todas las notifiaciones tienen el mismo user_id. 
- Se decidió por GET /orders es paginado. 
- Algunas preguntas más del agente y aclaraciones mias y armado de la primera versión del plan

## Etapa 2

### Mi prompt:

```
Vamos a hacer la etapa 2 de [ENUNCIADO.md](ENUNCIADO.md) . Para construir la relación SKU -> publicaciones/variaciones vamos a construir tres tablas. Las tablas publications, variations y otra items. variations tendrá una foreign key a items por SKU y publications una foreign_key a variations. De esta manera, una publicación puede tener asignadas variaciones de un SKU. El caso particular de un producto sin variaciones se toma como un SKU con una sola variación apuntandole y si una publicación tiene solo una variante lo mismo.
Debemos agregar las validaciones de stock al servicio de órdenes:

- Si una orden se pasa a paid y el stock quedaría negativo -> se pone la orden en status INVALID y se lanza el error correspondiente (409 tal vez?). Además, vamos a persistir esto en otra tabla 'alerts', que luego permitirá acceder a una lista de las órdenes que no se pudieron cumplir por falta de stock y requieren atención. La tabla debe tener un campo 'info' donde se tenga información del problema.
- Si el stock llega a 0, se llama al publication_service y se desactivan las publicaciones que tengan variantes de ese SKU
- Para el chequeo de devolver stock, vamos a necesitar una tabla order_status_history donde persistamos a que status pasó la orden con un timestamp. Luego si una order se está pasando a cancelled y en status_history está 'paid' devolvemos el stock a ese SKU.
- Las órdenes con logistic_type = fulfillment no tocan stock.

Entiendo que el caso de que una orden tenga dos ítems distintos con el mismo SKU está cubierto por el mapeo publicacion 1<->N variante N<->1 sku. Una publicación puede tener N variantes y esas N variantes ser las N variantes de un mismo sku.

No me queda claro que significa que un item no tenga SKU. ¿No tiene ningún producto asignado? ¿O en realidad si tiene un producto asignado pero de una manera distinta a SKU? En el último caso, podemos hacer la foreign key por indexes nuestros en la BD no?

Revisá el enunciado en profundidad. Cualquier conflicto, corrección o sugerencia sobre lo que te estoy diciendo me lo aclaras antes de armar el plan
```

### Resumen de la respuesta: 
- Armado de primera versión del plan. 
- Documentó los casos borde del fixture 
- Me corrigió algunas cosas, como: FK variations <-> products al revés, llamar la tabla `products` en vez de `items` porque meli llama items a las publicaciones, pausar por variaciones y no por publicación (una publicación se pausa recién cuando todas sus variaciones están pausadas), HTTP Status Codes, y algunas sugerencias de atomicidad.
- Analizó el fixture y respondió a mi pregunta sobre los items sin SKU
- Me preguntó mi decisión sobre:
1. De dónde cargar los datos al arrancar -> le dije cargar de los archivos 
2. Descontar stock a las órdenes pagadas antes del conteo -> le dije que no, esas órdenes no se descuentan
3. Pausar en MeLi -> no, porque no hay endpoint 
4. Propuso un esquema para la tabla alerts -> aceptado
5. Opciones para tratar las órdenes sin SKU -> se toma la orden y no se descuenta stock
6. SKUs que arrancan sin stock -> se cargan con stock 0 y arrancan pausados

## Etapa 3

### Mi prompt:
```
Vamos a planear la implementación de la etapa 3 de [ENUNCIADO.md](ENUNCIADO.md)
Hasta ahora ya tenemos las órdenes guardadas en la tabla orders. Debemos agregar una columna required_dispatch_date que el servicio de órdenes popule cada vez que se paga una orden. Según el logistic_type de la orden que está pasando a paid y del horario en ARGENTINA en el que se pagó (date_closed) va a depender que fecha se pone en required_dispatch_date. Como Meli devuelve fechas con offset, hay que normalizar a UTC todo. Los criterios más detallados están en Etapa 3 de ENUNCIADO.md
Tendremos que diseñar los siguitentes endpoints:

- GET /dispatch/next, que devolverá la orden con el required_dispatch_date más próximo y usando date_closed como desempate que no esté en status dispatched. (Este status no aparece en nuestro enum de OrderStatus, revisar si hay algún equivalente o proponer agregarlo. Hacelo mirando las acciones que envía el fire)
- POST /dispatch/{order_id}/done marca una orden como despachada, y eso saca de la cola a esta orden porque la cola tiene condición "WHERE status  == paid"
- DELETE /dispatch/{order_id} cancela una orden y la marca como status = cancelled, sacándola de la cola también. Este endpoint me suena a redundante, porque por el diseño que estamos tomando, donde la cola no es una estructura de por si, si no que es más bien una consulta armada dinámicamente sobre una tabla, ya con pasar una orden a status cancelled (como dice el punto 5 del enunciado de la etapa 3) ya se desencola automáticamente.

Hacer un análisis de mi propuesta, revisar contra el enunciado y el código y si ves alguna alternativa superadora en complejidad y en estructura de datos proponerla
```

### Resumen de la respuesta:

- Propuso calcular la fecha de despacho en una función encapsulada. `date_closed` se guarda en UTC, y `required_dispatch_date` queda como el día del calendario argentino (UTC-3) derivado de ese `date_closed`.
- Propuso que el despacho no escriba `dispatched` ni `cancelled` en `orders.status`, y que guarde hechos propios (`dispatched_at` y `dispatch_removed_at`) que los updates de Meli no pisan, igual que ya pasaba con `stock_status`. Además, demostró por qué el `DELETE` no era redundante.
- Propuso la estructura de la cola con un índice parcial sobre `orders` para que sea O(log n)
- Propuso una tabla `dispatches` nueva en el esquema, que duplicaba información de orders, solo para seguir el patrón del AGENTS.md que dice que un servicio solo puede llamar al adapter de su dominio, y si no debe llamar a otro servicio. Estaba creando un `DispatchService`, cuyo comportamiento le dije de meter dentro del `OrderService`. Tal vez si el comportamiento de los despachos sigue creciendo, un servicio aparte sería mejor, y la tabla despachos debería ser satélite a la tabla orders. El tema es que el índice estaría divido en dos tablas que no es ideal. O en realidad se podría tener un DispatchService con su propio port y listo.

## Etapa 4 - Revisión de Tests

### Mi Prompt:

```
Lee [ENUNCIADO.md](ENUNCIADO.md)
Las 3 etapas del flujo principal ya están implementadas. Ahora tenemos que hacer una revisión de los tests.
Usá la skill $testing
No te concentres en la cobertura de los tests, si no simplemente en que se pruben las reglas de negocio, los casos borde y los casos raros encontrados en el set de datos y mencionados en el enunciado.
```

### Resumen de la respuesta:

- Cruzó los casos borde del dataset contra los tests: casi todos ya estaban cubiertos.
- Detectó cinco huecos y los cubrió: desempate de la cola por fecha de pago, el `CHECK` de stock no negativo, offsets distintos entre órdenes y depósito, un SKU en varias publicaciones y la reactivación parcial.
- Verificó cada test nuevo rompiendo el código a propósito. Descartó uno que no detectaba nada.
