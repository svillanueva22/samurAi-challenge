# Prompt para el agente orquestador: front del mini panel de vendedor Meli

Sos el orquestador. Tenés que construir el front de la Etapa 5 del desafío y repartir las cuatro vistas entre subagentes que trabajan en paralelo. El back ya existe, en Python con FastAPI, y está en este repo. El diseño ya está cerrado: se implementa, no se rediseña.

## 1. Qué hay que lograr

Una SPA en `frontend/` con cuatro vistas conectadas al servicio:

| Ruta | Vista | Referencia |
|---|---|---|
| `/` | Cola de despacho | `design/vistas/Main.dc.html` |
| `/stock` | Stock | `design/vistas/Stock.dc.html` |
| `/ordenes` | Órdenes | `design/vistas/Ordenes.dc.html` |
| `/alertas` | Alertas | `design/vistas/Alertas.dc.html` |

Restricciones del enunciado:

- **Las reglas de negocio se quedan en el servicio.** El front muestra y dispara acciones. No calcula stock, fechas límite, orden de la cola ni si algo está atrasado.
- La lista se actualiza después de cada acción.
- Commits chicos y frecuentes, sin squash: el historial se evalúa.
- El autor va a extender este código en vivo en una entrevista. Elegí siempre la opción más simple de leer y explicar.

## 2. Stack

- React + Vite + TypeScript en modo `strict`, sin `any`.
- React Router para las rutas y TanStack Query para los datos del servidor.
- CSS del design system incluido en `design/`. Sin Tailwind ni librerías de componentes.
- Vitest, React Testing Library y MSW para los tests.
- Sin estado global: lo del servidor vive en TanStack Query, los filtros de Órdenes en la URL y el resto en `useState`.

No agregues otras dependencias sin justificarlo en el informe final.

## 3. Material de diseño

```
design/
  vistas/*.dc.html          las cuatro pantallas
  estilos/bundle.css        componentes del design system (clases sa-*)
  estilos/panel.css         variables de color, tabla, navegación y ajustes de la app
  componentes/index.jsx     código fuente de los componentes React del sistema
  componentes/index.d.ts    sus props
  tokens.json               tokens con la regla de uso de cada color
  README-design-system.md   voz, color, tipografía, foco
  assets/                   logo y fuentes Inter y Manrope
```

Cómo leer los `.dc.html`: son plantillas, no páginas que se abran en el navegador. El marcado y los estilos en línea son la referencia visual exacta.

- `{{x}}` es un valor que sale de `renderVals()`.
- `<sc-for list as>` es un `map` y `<sc-if value>` es un condicional.
- La clase `Component` del final trae **datos de ejemplo inventados** y la lógica de interacción. Sirve para entender el comportamiento. Los datos no van al código de producción, solo pueden inspirar mocks de tests.

Reglas visuales que más se rompen:

- Fondo de noche afuera, contenido en ventanas blancas (`sa-window`). Dentro de una ventana se usan los colores `window-*` y `*-ink` sobre `*-soft`.
- El amarillo `meli` solo pinta las palabras "Mercado Libre" y solo sobre fondo oscuro.
- Los colores `mod-*` no se usan.
- Ningún estado depende solo del color: siempre lleva palabra.
- Textos en voseo, sin emojis ni signos de exclamación. Copiá los de las vistas tal cual.
- La navegación no lleva fecha ni hora.

## 4. Contrato de la API

**Antes de escribir código, leé los routers y modelos reales del back.** La tabla sale del enunciado y de lo que necesita el diseño, no del código. Si el back ya expone algo equivalente con otro nombre o forma, manda el back.

| Método y ruta | Uso | Origen |
|---|---|---|
| `GET /orders?status=&logistic_type=` | Órdenes | Enunciado, etapa 1 |
| `GET /items` | Publicaciones, incluidas las que no tienen SKU | Enunciado, etapa 2 |
| `GET /stock/{sku}` | Detalle de un SKU | Enunciado, etapa 2 |
| `GET /dispatch/next` | Próxima orden | Enunciado, etapa 3 |
| `POST /dispatch/{order_id}/done` | Despachar | Enunciado, etapa 3 |
| `DELETE /dispatch/{order_id}` | Sacar de la cola | Enunciado, etapa 3 |
| `GET /dispatch` | Cola completa, ya ordenada | Probablemente falte |
| `GET /stock` | Todos los SKU con sus publicaciones | Probablemente falte |
| `GET /alerts` | Órdenes pagas sin stock | Probablemente falte |

Formas de referencia para lo que haya que crear:

```ts
type LogisticType = 'self_service' | 'cross_docking' | 'drop_off' | 'fulfillment'

interface OrderLine { title: string; sku: string | null; quantity: number }

// GET /dispatch → DispatchEntry[], en el orden de preparación
interface DispatchEntry {
  order_id: number
  logistic_type: LogisticType
  date_closed: string                        // ISO con offset
  due_date: string                           // YYYY-MM-DD, hora argentina
  due_status: 'overdue' | 'today' | 'tomorrow' // lo decide el servicio
  items: OrderLine[]
}

// GET /stock → StockEntry[]
interface StockEntry {
  sku: string
  quantity: number
  listings: {
    item_id: string
    variation_id: number | null
    title: string
    variation_label: string | null           // "Negro / M"
    status: 'active' | 'paused'
  }[]
}

// GET /alerts → StockAlert[]
interface StockAlert {
  order_id: number
  logistic_type: LogisticType
  date_closed: string
  due_date: string
  due_status: 'overdue' | 'today' | 'tomorrow'
  lines: { title: string; sku: string; requested: number; available: number; missing: number }[]
}
```

Para Órdenes, cada orden necesita además `total_amount`, `date_closed` (puede ser `null`) y una situación de despacho: en la cola, despachada, falta stock, la despacha Full, espera el pago o cancelada. Si el back no la expone, agregala como `fulfillment_status`. No la deduzcas en el front.

Si algo del back contradice una pantalla (por ejemplo, si las órdenes sin stock sí entran en la cola), no lo tapes en el front: frená ese punto y reportalo.

## 5. Plan de ejecución

### Fase 0: base (secuencial, la hacés vos)

Nadie arranca una vista hasta que esta fase esté commiteada.

1. Leé el back y escribí `frontend/CONTRATO.md` con las rutas y formas reales, y la lista de lo que falta.
2. Creá en el back los endpoints de lectura que falten, reutilizando la lógica existente y siguiendo el estilo del repo. Un test por endpoint. No cambies reglas de negocio. Los tests que ya había siguen pasando.
3. Armá el proyecto en `frontend/`. En desarrollo, usá el proxy de Vite de `/api` al puerto del servicio, así no hace falta CORS.
4. Traé estilos, fuentes y logo. Declará los dos `@font-face` (`Inter` 100–900, `Manrope` 200–800).
5. Escribí lo compartido:
   - `src/api/`: cliente `fetch` con errores tipados, tipos y un hook por endpoint, incluidas las dos mutaciones.
   - `src/ui/`: `Button`, `IconButton`, `Icon`, `StatusPill`, `Callout`, `FilterGroup`, `PageHeader`, `EmptyState`, `ErrorState`, `LoadingState` y `AppNav`. Los cinco primeros salen de portar `design/componentes/index.jsx` a TSX.
   - `src/lib/format.ts`: fecha y hora con `timeZone: 'America/Argentina/Buenos_Aires'`, montos como `$ 28.400`, nombre de cada envío y plurales.
   - Rutas con las cuatro páginas vacías y los handlers base de MSW.
6. Verificá que compile, commiteá y **congelá** `src/api`, `src/ui` y `src/lib`.

Detalles que ya sabemos:

- `FilterGroup` son botones con `aria-pressed` dentro de un `role="group"`. `bundle.css` solo pinta el activo con `aria-selected`: agregá la regla para `.sa-tab[aria-pressed=true]`.
- El nombre de cada envío: `self_service` Flex, `cross_docking` Colecta, `drop_off` Punto de despacho, `fulfillment` Full.
- `AppNav` muestra la cantidad de la cola y de alertas con datos reales y marca la ruta activa con `aria-current="page"`.
- Las órdenes llegan por webhook, así que las consultas se refrescan solas cada 10 segundos.
- Después de despachar o sacar una orden, invalidá la cola y las órdenes. Si el back también mueve stock o alertas en esa acción, invalidá esas consultas.

### Fase 1: vistas (cuatro subagentes en paralelo)

Lanzá los cuatro juntos, cada uno en su rama y su worktree, desde el commit de la Fase 0. A cada uno pasale la sección 6, su bloque de la sección 7, `CONTRATO.md` y la carpeta `design/`.

| Subagente | Rama | Única carpeta que puede tocar |
|---|---|---|
| A | `feat/vista-cola` | `frontend/src/pages/cola/` |
| B | `feat/vista-stock` | `frontend/src/pages/stock/` |
| C | `feat/vista-ordenes` | `frontend/src/pages/ordenes/` |
| D | `feat/vista-alertas` | `frontend/src/pages/alertas/` |

### Fase 2: integración (secuencial, la hacés vos)

1. Integrá las cuatro ramas con merge, sin squash.
2. Resolvé los pedidos de cambio sobre código compartido. Si dos vistas repiten algo, unificalo solo si simplifica.
3. Corré tipos, lint, tests y build.
4. Levantá el mock, el servicio y el front, dispará las notificaciones y recorré las cuatro vistas. Compará cada una con su referencia.
5. Actualizá el `README.md` del repo: cómo levantar el front, cómo correr sus tests, decisiones con sus trade-offs y qué queda flojo.
6. Pasale al autor un resumen para su `PROMPTS.md`: qué se delegó, qué corregiste de lo que devolvieron los subagentes y por qué, y qué parte conviene que revise. No inventes nada ni escribas en su nombre.

## 6. Reglas para todos los subagentes

- Trabajá solo en tu carpeta. Si necesitás cambiar `api`, `ui` o `lib`, no lo hagas: dejalo como pedido en tu informe y resolvé localmente mientras tanto.
- Usá los hooks y componentes compartidos. No llames a `fetch` desde una vista.
- Cubrí los cuatro estados: cargando, error con "Reintentar", vacío y con datos. Si falla un refresco de fondo, dejá a la vista los datos que ya había.
- HTML semántico: `table` con `th scope`, `button` para acciones, `Link` para navegar, foco visible, `aria-label` en botones de solo ícono y `role="status"` para avisar el resultado de una acción.
- Objetivos táctiles de 44px. Tiene que funcionar a 390px de ancho: la navegación y los filtros bajan de línea, y las tablas se desplazan dentro de su caja.
- Tests de comportamiento con MSW, no de implementación. Pocos y útiles.
- Un componente por archivo, sin abstracciones para un solo uso. Comentarios solo para explicar un porqué.
- Al menos dos commits con mensajes claros.
- Terminá con tipos, lint y tests de tu carpeta en verde, e informá: qué hiciste, qué dudas quedaron y qué cambios pedís sobre lo compartido. No digas que algo funciona si no lo corriste.

## 7. Encargo de cada vista

### A. Cola de despacho (`/`)

**Objetivo:** que el vendedor sepa qué preparar ahora y lo marque como hecho.

- Título: "Te quedan N órdenes por preparar", con singular. Debajo, el resumen: "Una ya tendría que haber salido y 4 salen hoy."
- Ventana "Próxima a preparar" con la primera de la cola: número, envío, estado, ítems con cantidad grande y SKU, fecha de pago y "Marcar como despachada".
- Debajo, un grupo por `due_status`: Atrasadas, Salen hoy, Salen mañana. No se muestran grupos vacíos. El turno es corrido entre grupos.
- Respetá el orden en que llega la lista. No la reordenes.
- "Despachada" ejecuta directo. La X cambia los botones de esa fila por "Sí, sacar" y "Dejarla", porque no hay forma de volver a encolar.
- Mientras la acción está en curso, deshabilitá los botones de esa orden. Si el servicio responde que ya no está en la cola, avisá y refrescá.
- Después de cada acción, anunciá el resultado y llevá el foco a un lugar lógico: la fila desaparece.
- Vacío: "Estás al día".

**Tests:** orden y grupos según lo que devuelve la API; despachar saca la fila y actualiza la próxima; sacar pide confirmación y "Dejarla" no llama a la API; un error al despachar deja la orden en la lista.

### B. Stock (`/stock`)

**Objetivo:** ver cuánto queda de cada SKU y qué se pausó.

- Título según los datos: "Te quedaste sin stock de N SKU" o, si no falta nada, "Tenés stock de todo".
- Bajada: cantidad de publicaciones y variaciones pausadas. Contá cada publicación y cada variación una sola vez. Si no hay ninguna pausada, no la muestres.
- Filtros Todos, Sin stock y Con stock, cada uno con su cantidad. Filtran en el cliente.
- Tabla: SKU y producto, cantidad con "Sin stock" si es 0, y dónde se vende, con el estado de cada publicación o variación. Primero los que están en 0.
- El estado Activa o Pausada viene de la API. No lo deduzcas de la cantidad.
- Aviso final con las publicaciones sin SKU, solo si hay.

**Tests:** un SKU vendido en varias publicaciones; una publicación con una variación pausada y otra activa; los filtros; el aviso de ítems sin SKU aparece solo si corresponde.

### C. Órdenes (`/ordenes`)

**Objetivo:** encontrar una orden y saber en qué está.

- Dos grupos de filtros, Estado y Envío, que se combinan. Viven en la URL (`?status=paid&logistic_type=self_service`) y **los resuelve el servicio** con sus query params.
- Estados: Todas, Pagadas, Confirmadas y Canceladas. Si el back devuelve otros, mostralos con un nombre legible y nunca rompas la vista.
- Cantidad de resultados en `role="status"`.
- Tabla: orden, pagada, ítems, envío, total a la derecha, y estado con la situación de despacho debajo. "Falta stock" va resaltado en `danger-ink`.
- Al cambiar de filtro, conservá la tabla anterior hasta que llegue la nueva.
- Sin resultados: "No hay órdenes con esos filtros" y "Ver todas".

**Tests:** cada filtro manda el parámetro correcto; los dos combinados; entrar con filtros en la URL; sin resultados y volver a ver todas.

### D. Alertas (`/alertas`)

**Objetivo:** ver qué ventas no se pueden cumplir y qué hacer.

- Título: "Vendiste N órdenes que no podés cumplir", con singular.
- Bajada: explica que están pagas, que no entraron en la cola y que hay que reponer o cancelar en Mercado Libre. Confirmá contra el back que de verdad no entran en la cola.
- Una ventana por orden: número, "Falta N", envío, fecha de pago y cuándo tiene que salir. Adentro, una fila por cada SKU con faltante: vendidas, en depósito y "Ver stock".
- Una orden puede tener varias líneas con faltante. El diseño muestra una sola: repetí la fila.
- No agregues acciones que el servicio no tiene.
- Vacío: "No tenés ventas en riesgo".

**Tests:** una orden con una línea; una con varias; vacío; el enlace lleva a Stock.

## 8. Terminado significa

- Las cuatro vistas muestran datos reales del servicio con los fixtures cargados.
- Despachar y sacar actualizan la lista y los contadores sin recargar.
- Cancelar una orden por webhook la saca de la cola en pantalla sin intervención.
- No hay reglas de negocio en el front ni datos de ejemplo en el código de producción.
- Tipos, lint, tests y build del front en verde, y los tests del back también.
- El README alcanza para levantar todo desde cero.

## 9. Cómo empezar

Leé el back y `design/`, y mostrame en pocas líneas: el contrato real, los endpoints que vas a agregar y cualquier contradicción con este prompt. Si no hay contradicciones que cambien el alcance, seguí con la Fase 0 sin esperar respuesta.
