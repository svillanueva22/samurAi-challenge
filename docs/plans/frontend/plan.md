# Plan: front del vendedor (Etapa 5)

El encargo completo está en `PROMPT.md`, en esta carpeta, y el contrato con el back está en `frontend/CONTRATO.md`. Este plan registra qué se hizo y en qué se desvió del prompt.

## Decisiones

- **Stack:** React 19, Vite 8, TypeScript 7 en modo `strict`, React Router 8 y TanStack Query 5. Los tests usan Vitest, Testing Library y MSW 3. El lint es oxlint, que es el que trae la plantilla de Vite.
- **Paginación:**
  - Cola, Stock, Alertas e Items siguen `Link rel="next"` con `page_size=100`.
  - Órdenes usa `useInfiniteQuery` con "Ver más", y la cantidad sale de `X-Total-Count`.
- **Alertas:** el endpoint es el nuevo `GET /orders/unfulfillable`.
  - `GET /alerts` no traía los datos de la orden, y `AlertsService` no puede depender de `OrdersService`, porque se armaría un ciclo (orders → stock → alerts). Por eso la composición vive en `OrdersService`.
  - La fecha límite de una orden sin stock se calcula al leer, con la misma regla de la cola. No se guarda, porque la orden nunca entró a la cola.
- **`due_status`** incluye `later` para que el valor siempre esté definido.
- **`fulfillment_status`** suma `removed` y `stock_returned` a las situaciones que listaba el prompt.
- **`Variation.label`** sale de `attribute_combinations`, así Stock puede mostrar "Negro / M".
- **Tests del back:** la skill prohíbe tests de rutas. Por eso, en vez de "un test por endpoint", se testean los métodos nuevos de adapter (SQLite real, con los escenarios de paginación) y de servicio.

## Fase 0: base

1. ✅ Commitear `design/` y `PROMPT.md`.
2. ✅ Leer el back y escribir `frontend/CONTRATO.md`.
3. ✅ Endpoints del back:
   - `GET /dispatch`, `GET /stock` y `GET /orders/unfulfillable`;
   - `fulfillment_status` en `GET /orders`;
   - `Variation.label`;
   - tests de adapter y de servicio.
4. ✅ Proyecto Vite en `frontend/`, con un proxy `/api` configurable por `API_PROXY_TARGET`.
5. ✅ Estilos, fuentes (`@font-face` de Inter 100–900 y Manrope 200–800) y logo. Además, la regla de `.sa-tab[aria-pressed=true]`.
6. ✅ Código compartido:
   - `src/api`: cliente, tipos y hooks;
   - `src/ui`: los once componentes;
   - `src/lib/format.ts`;
   - rutas con las páginas vacías y MSW base.
7. ✅ Verificar tipos, lint, tests y build, commitear y congelar. También: pytest con 277 tests en verde, ruff limpio y un smoke real del servicio con los fixtures.

## Fase 1: vistas (cuatro subagentes en paralelo)

Se lanzaron juntos desde `11fe703`: Sonnet, un worktree por vista, cada uno con su rama.

| Vista | Rama | Carpeta |
|---|---|---|
| Cola | `feat/vista-cola` | `frontend/src/pages/cola/` |
| Stock | `feat/vista-stock` | `frontend/src/pages/stock/` |
| Órdenes | `feat/vista-ordenes` | `frontend/src/pages/ordenes/` |
| Alertas | `feat/vista-alertas` | `frontend/src/pages/alertas/` |

## Fase 2: integración

1. ✅ Merge de las cuatro ramas en `feat/frontend`, sin squash. Los worktrees de los subagentes arrancaron en `44902f5`; los cuatro rehicieron su rama desde `11fe703`.
2. ✅ Resolver los pedidos de cambio sobre el código compartido:
   - `Button` con `to` ahora pasa sus props al `Link`, como pedían Cola y Alertas.
   - Se corrigió el "y 0 salen hoy" del resumen de la cola.
   - Cola guarda el destino del foco en un ref, por el warning `set-state-in-effect`.
   - Se agregó prettier, porque las vistas llegaron con dos estilos distintos.
3. ✅ Correr tipos, lint, formato, tests (34) y build del front, y también pytest (277) y ruff del back.
4. ✅ Prueba de punta a punta con mock (8081), servicio (3001), front (5182) y `fire`, en el navegador:
   - una cancelación por webhook saca la orden de la cola sola, sin recargar;
   - despachar y sacar de la cola (con "Dejarla" y "Sí, sacar") actualizan la cola y el contador del menú, y al despachar el foco pasa a la orden siguiente;
   - los filtros de Órdenes quedan en la URL y el total coincide;
   - Stock muestra lo pausado y la publicación sin SKU, y Alertas la venta sin stock con su link a Stock;
   - a 390 px ninguna vista desborda la página: el menú se acomoda en dos filas y las tablas se desplazan dentro de su caja.
5. ✅ README: requisitos, instalación y variable del panel, orden de arranque con puertos, comandos, problemas conocidos, decisiones y qué queda flojo. Solo lo que se corrió y verificó.
6. ✅ Resumen para el `PROMPTS.md` del autor, entregado en el chat.

## Después de la integración

- ✅ La ventana "Próxima a preparar" ahora también saca la orden de la cola, a pedido del autor. La referencia de diseño no tenía esa acción. Se resolvió con la misma confirmación de la fila ("Sí, sacar" y "Dejarla"):
  - al abrirla, el foco va a "Dejarla", y al cerrarla vuelve a "Sacar de la cola";
  - la confirmación recuerda si se pidió desde la ventana o desde la fila, y solo aparece en ese lugar.
