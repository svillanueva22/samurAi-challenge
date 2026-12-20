# Prompts

## Metodología de Trabajo

- Usé Claude Code en VSCode para el armado de estructura inicial y algunos planes de implementación. También usé modelos de Claude desde T3 Code, para lanzar agentes a revisar tests y código.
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
### Resumen de la Respuesta:
- Aprobó la estructura (programación contra interfaces, abstracción de proveedores, lógica de negocio en servicio)
- Propuso que `/shared` sea solo para "excepciones/errores comunes y tipos base agnósticos al dominio". Le di el OK
- Se confundió sobre las fuentes de los datos (archivos estáticos o mock_meli), le pregunté de donde había sacado e iteró de nuevo leyendo de nuevo el enunciado, esta vez correctamente
- Le hice algunas aclaraciones más, sobre todo aclarando que su tarea era solo armar el setup inicial, no hacer todo el proyecto y arrancó
