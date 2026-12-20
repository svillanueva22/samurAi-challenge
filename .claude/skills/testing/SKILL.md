---
name: "testing"
description: "Cómo escribir tests en la API de 5411 (pytest, AsyncMock, respx, Postgres local): dónde viven, estructura AAA, fixtures, paginación y qué no hacer. Usar al crear, modificar o revisar cualquier test."
---

# API Testing

Cómo se testea la API de 5411 (Python 3.12, FastAPI, Pydantic v2, ports & adapters, Supabase vía PostgREST, httpx). Se testea **comportamiento observable**: el valor que devuelve un método o el estado que quedó persistido. Nunca cómo se llegó a eso.

## 1. Dónde viven los tests

Los tests **solo** pueden existir en estos lugares:

- `tests/adapters/` — tests de adapters:
  - `tests/adapters/supabase/` contra un Postgres local con dataset fijo.
  - `tests/adapters/<proveedor>/` (Mintsoft, UPS, …) con `respx`.
- `tests/services/` — tests de services con `AsyncMock` sobre los ports.
- `tests/shared/` — **excepción acotada:** solo funciones puras de `src/shared/` con lógica propia (por ejemplo, armar el header `Link` de paginación). Sin mocks ni I/O: input → output.

**Nunca** crear tests de rutas (`src/api/`), de modelos (`src/domain/models/`) ni de `config/`. Si existen, se eliminan. Las rutas solo validan input y delegan: su lógica vive en el service, que es donde se testea.

## 2. General

- **pytest** + **pytest-asyncio** (`asyncio_mode = "auto"`), **respx** para httpx, `unittest.mock.AsyncMock` para los ports.
- Todo test sigue la estructura **AAA** con estos comentarios exactos:
  ```python
  # 1. Arrange
  # 2. Act
  # 3. Assert
  ```
- Nombre: `test_<metodo>_when_<condicion>_returns_<resultado>`, en snake_case.
  - `test_find_by_id_when_user_exists_returns_user`
  - `test_find_by_id_when_user_does_not_exist_returns_none`
  - `test_create_when_email_is_taken_raises_conflict_error`
- **Unitario:** cada test ejercita exactamente un método público de la clase bajo test, una sola vez. No se llama a otro método del mismo adapter o service para preparar datos ni para verificar el resultado.
- El resultado del Act se guarda en `result` y no se reasigna. Los inputs van como constantes en MAYÚSCULAS, en el test o en el módulo.
- Ningún test sin asserts: el Act termina en uno o más `assert` o dentro de `pytest.raises(...)`.

## 3. Tests de adapters de Supabase

### Base de datos de test

- Postgres local levantado con `supabase start` (incluye PostgREST). URLs por variables de entorno: `TEST_SUPABASE_URL` y `TEST_DATABASE_URL`.
- La fixture de conexión aborta si la URL no apunta a `localhost` o `127.0.0.1`. Nunca se corre contra el proyecto real.
- **Paridad de schema:** la base de test se construye con las mismas migraciones (`supabase/migrations/`) que producción. No existe un schema escrito a mano para tests: si una migración cambia estructura o constraints, la base de test cambia sola.
- **Aislamiento:** PostgREST confirma cada request en su propia transacción, así que no hay rollback por test. Una fixture `autouse` hace `TRUNCATE ... RESTART IDENTITY CASCADE` de todas las tablas y vuelve a cargar `tests/adapters/supabase/fixtures/initial-test-data.sql` antes de cada test. Ningún test deja estado para el siguiente.

### Helpers (en `tests/adapters/supabase/conftest.py`)

```python
def count_rows(db, table: str) -> int: ...
def count_rows_where(db, table: str, condition: str, params: tuple = ()) -> int: ...
```

`db` es una conexión psycopg directa a la base de test, usada **solo** en Assert.

### Estructura AAA

1. `# 1. Arrange` — inputs como constantes. Los textos usan placeholders entre corchetes (`"[NAME]"`, `"[PASSWORD]"`). Los emails son la excepción: minúscula y realistas, sin corchetes (`"new-user@example.com"`).
2. `# 2. Act` — la llamada al método del adapter, con `await`, guardada en `result`.
3. `# 3. Assert` — `assert` sobre el valor devuelto. Para escrituras, `count_rows_where(...)` contra la base.

### Límites del test

- En Act solo se llama al método del adapter bajo test.
- No usar otro método del mismo adapter en Arrange ni en Assert. Un test de `update` no llama a `find_by_id` para verificar.
- **Todo test de escritura valida que la base cambió:** después de `create`, `update` o `delete` va siempre un `count_rows_where(...)` con la condición exacta. Un test de escritura sin esa verificación pasa siempre y no testea nada.
- Si el método escribe varias columnas, el Assert verifica **todas** en la misma condición. No se reparte en varios tests que llaman al mismo método.
- La condición compara contra los valores exactos declarados en Arrange. `IS NOT NULL` solo para valores que el método genera de forma impredecible (id, timestamps, hashes).
- Una escritura se verifica como "hay exactamente una fila con este estado": `assert count_rows_where(...) == 1`. Nada de `SELECT` para leer el valor y compararlo.
- Los valores van **siempre como parámetros** (`"email = %s AND role = %s"`, `(EMAIL, ROLE)`). Nunca se concatenan strings con comillas en la condición.
- Los nombres de tabla son constantes del módulo (`USERS_TABLE = "users"`) y se reutilizan.
- Todo valor que se pasa al método en Act se declara en Arrange, incluidos los negativos (id inexistente, email que no existe, token inválido).
- Para cada `find_by_...` con casos positivo y negativo, primero va el test `when_exists` y justo debajo el `when_not_exists`.
- Si el método devuelve una colección o un dict completo, se declara el valor esperado completo en Arrange y se compara exacto (`assert result == EXPECTED`). Nunca solo `len()` más `in`: eso no detecta elementos de más o de menos.

### Dataset fijo (`initial-test-data.sql`)

- **Todos** los tests (lectura y escritura) usan exclusivamente los datos de `tests/adapters/supabase/fixtures/initial-test-data.sql`. Cada fila, estado, token, timestamp y relación que el escenario necesita, incluidas las precondiciones de las escrituras, ya está ahí.
- **Nunca** insertar ni actualizar en Arrange: nada de `INSERT`, helpers como `insert_user()` ni llamadas a la API de Supabase para preparar datos. Si falta un dato, se agrega a `initial-test-data.sql` y el test lo referencia por id.
- La única escritura de un test es la llamada al método bajo test, en Act.
- Los ids del dataset se declaran como constantes con nombre en el test (`EXISTING_USER_ID = 1`).
- Si una fixture nueva para una escritura alteraría conteos o paginación de otros tests, se la deja invisible para esas consultas (por ejemplo, una fila con soft delete). Para setear una columna extra sin tocar el `INSERT` compartido, se agrega un `UPDATE ... WHERE id = ...` justo después de esa fila.
- Si una migración agrega una columna `NOT NULL`, en el mismo cambio se actualiza `initial-test-data.sql` para que las filas existentes sigan siendo válidas.

### Paginación

- Constante del módulo `PAGE_SIZE = 2`, usada en Arrange, Act y Assert. Nunca un número suelto.
- Los métodos paginados del port reciben `page` (desde 1) y `page_size`, y devuelven un `Page[T]` con `items`, `total`, `page` y `page_size`. La conversión a offset o rango la hace el adapter.
- **Clamp:** una `page` mayor que la última se ajusta a la última y devuelve su contenido, nunca una página vacía fantasma. El clamp vive en un solo lugar, el adapter, que es quien conoce el total. El `Page[T]` devuelve la página efectiva. El service nunca vuelve a consultar.
- Ocho escenarios por método paginado:
  1. Primera página, sin filtros, sin resultados: contenido vacío.
  2. Primera página, sin filtros, con resultados: el contenido que corresponde.
  3. Segunda página, sin filtros, con más de `PAGE_SIZE` resultados: el resto.
  4. Segunda página, sin filtros, con `PAGE_SIZE` resultados o menos (fuera de rango): **clamp** a la última página, con contenido.
  5. Primera página, con filtros, sin resultados: contenido vacío.
  6. Primera página, con filtros, con resultados: el contenido filtrado.
  7. Segunda página, con filtros, con más de `PAGE_SIZE` resultados filtrados: el resto.
  8. Segunda página, con filtros, con `PAGE_SIZE` resultados filtrados o menos (fuera de rango): **clamp** a la última página, con contenido.
- En todos se verifican `total`, `page`, `page_size` y los ids exactos y en orden. En los escenarios 4 y 8, la `page` esperada es la última, no la pedida.

## 4. Tests de adapters de proveedores (respx)

- Las respuestas del proveedor son fixtures JSON en `tests/adapters/<proveedor>/fixtures/`. Nada de armar payloads dentro del test.
- **Lectura:** se verifica que el adapter devuelve la entidad de dominio esperada completa (`assert result == EXPECTED`). Esto prueba el mapper.
- **Escritura:** el proveedor es el "estado persistido". Se verifica el request que llegó al borde: método, path y body exactos (`route.calls`). Es la única forma de ver el efecto, igual que `count_rows_where` en la base.
- **Errores:** un test por respuesta de error relevante (4xx, 5xx, timeout), verificando la subclase de `AppError` con `pytest.raises`.
- Si un adapter orquesta varias llamadas (por ejemplo, el diff de ítems de Mintsoft), un test por escenario: sin cambios, solo altas, solo bajas, mixto, y fallo a mitad de camino con compensación.

## 5. Tests de services

- En `tests/services/`. Sin app de FastAPI, sin settings, sin `.env`: si un service necesita configuración, se la pasa por constructor.
- Los ports se mockean con `AsyncMock(spec=OrdersPort)` (o `create_autospec`), así un método inexistente o mal escrito falla.
- El service se construye en una fixture con los mocks inyectados. Toda dependencia del constructor tiene su mock: nada queda en `None`.

```python
@pytest.fixture
def orders_port() -> AsyncMock:
    return AsyncMock(spec=OrdersPort)

@pytest.fixture
def service(orders_port: AsyncMock) -> OrdersService:
    return OrdersService(orders_port=orders_port)

async def test_update_items_when_order_is_not_pending_raises_conflict_error(service, orders_port):
    # 1. Arrange
    ORDER_ID = 10
    orders_port.find_by_id.return_value = make_order(id=ORDER_ID, status=OrderStatus.DESPACHADA)
    ITEMS = [OrderItemInput(style_id=1, quantity=2)]

    # 2. Act / 3. Assert
    with pytest.raises(ConflictError):
        await service.update_items(ORDER_ID, ITEMS)
```

### Estructura AAA

1. `# 1. Arrange` — se configuran los mocks con `return_value` (o `side_effect` para excepciones y secuencias).
2. `# 2. Act` — se llama al método bajo test y se guarda en `result`.
3. `# 3. Assert` — `assert` sobre `result`, o `pytest.raises(...)`.

### Reglas

- **Nunca** `assert_called*`, `assert_awaited*`, `call_args`, `mock_calls` ni `wraps=`.
- Un mock que devuelve vacío devuelve lo que devolvería el port real (`None`, `[]`, `Page` vacío), no un `MagicMock`.
- Cada stub configurado se usa en el test. Si sobra, se borra: un stub muerto esconde código viejo.
- Para argumentos que no importan, `unittest.mock.ANY`.
- No mezclar en un mismo test mocks con adapters reales.
- Los modelos Pydantic y los dataclasses se comparan por valor: `assert result == expected` es válido. Para clases propias, implementar `__eq__` o verificar campo por campo.

### Qué se testea en services

- **Solo los métodos con lógica propia:** validación, branching, mapeo, orquestación de varios ports, reglas de permisos (scope de marcas de los AM). Esos se testean a fondo.
- Si un método solo delega (`return await self._port.find_by_id(id)`), **no** se testea en el service: ya lo cubre el test del adapter.

### Cobertura requerida

Todo flujo que toca la base o un proveedor tiene tests de happy path **y** unhappy paths. Por cada método de service que modifica estado:

- un test del happy path,
- un test por cada regla de negocio que puede rechazar el input (validación, estado inválido, recurso de otro usuario o de otra marca, duplicado), verificando la subclase de `AppError` con `pytest.raises`.

## 6. Por qué no verificar llamadas a mocks

Verificar que se llamó un método con ciertos argumentos testea la **implementación**, no el **comportamiento**. Si el service cambia de forma (cachea, agrupa llamadas, delega en un helper), el test rompe aunque el resultado sea el mismo. Lo correcto es verificar el **valor de retorno** del service o el **estado persistido**.

```python
# MAL: testea la implementación
mail_port.send_invite.assert_awaited_once()

# BIEN: testea el comportamiento observable
result = await service.invite_user(EMAIL, ROLE)
assert result.email == EMAIL
assert result.status == InvitationStatus.PENDING
```

**Métodos que devuelven `None`:** son los más difíciles de testear. Antes de recurrir a `assert_awaited`, preguntarse si tiene sentido que no devuelvan nada. Casi siempre conviene devolver la entidad creada o actualizada, o un resultado más rico, y verificar eso.

## 7. Anti-patrones

- Test de escritura de un adapter sin `count_rows_where(...)` contra la base.
- Test de service sin mocks, que termina pegándole a algo real o fallando con `AttributeError`.
- Precondiciones creadas con el mismo adapter que se está testeando.
- `SELECT` para leer un valor y compararlo, en vez de `count_rows_where(...) == 1`.
- Helpers como `insert_user()` en tests de lectura.
- Más de una llamada al método bajo test en un mismo test.
- Estado mutable compartido entre tests (variables de módulo que se modifican, fixtures con `scope` mayor a `function` que guardan datos).
- Tamaños de página escritos a mano en vez de `PAGE_SIZE`.
- `len(result) == 2 and X in result` en vez de comparar la colección completa.
- Tests de rutas, de modelos o de configuración.

## Checklist antes de entregar

1. ¿Los tests están solo en `tests/adapters/`, `tests/services/` o, si son funciones puras de `src/shared/`, en `tests/shared/`?
2. ¿Cada test tiene `# 1. Arrange`, `# 2. Act` y `# 3. Assert`, un solo Act y al menos un assert?
3. ¿El nombre sigue `test_<metodo>_when_<condicion>_returns_<resultado>`?
4. ¿Cada escritura de adapter verifica la base con `count_rows_where` y todas las columnas escritas?
5. ¿Todos los datos salen de `initial-test-data.sql` o de fixtures JSON, sin escrituras en Arrange?
6. ¿Los métodos paginados tienen los 8 escenarios, con `PAGE_SIZE` y clamp?
7. ¿Ningún `assert_called*`, `assert_awaited*`, `call_args` ni `wraps=`?
8. ¿Se testean solo los métodos de service con lógica, con happy path y un unhappy path por regla?