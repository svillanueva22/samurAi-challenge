# Prompts

## Metodología de Trabajo

- Usé modelos de Claude desde T3 Code, para el armado de los planes de implementación, armado de estructura, y tests. 
- La implementación hice las partes de dominio y lógica de negocio parte a mano y parte con agentes, y la implementación de rutas, adapters y tests con agentes.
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
- A