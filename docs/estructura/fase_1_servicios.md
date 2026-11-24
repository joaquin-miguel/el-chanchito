# Fase 1 · Paso 4: Repositorios y capa de servicio

Guía de lo construido en la rama `feat/service-layer`: modelos Pydantic de entrada/salida,
repositorios con SQLAlchemy 2.0, casos de uso (`register_*` y `get_monthly_summary`) y tests
reales contra PostgreSQL sin ensuciar la base.

---

## 1. Arquitectura de lo que construimos

```
FastAPI / Streamlit / Bot (clientes)
              │  envían un Pydantic *Create y reciben un *Read
              ▼
    src/services/          ← casos de uso: resuelven categoría, llaman al dominio, arman resumen
       ├──► src/domain/    ← reglas puras (schemas.py + installments.py)
       └──► src/repositories/ ← único lugar que habla SQL (SQLAlchemy 2.0)
                  │
                  ▼
            PostgreSQL (esquema negocio)
```

**Regla central:** ningún endpoint ni pantalla contiene reglas de negocio ni escribe SQL. Todas
las puertas de entrada llaman a las mismas funciones en `src/services/`.

---

## 2. Qué hace cada archivo nuevo

### `src/domain/schemas.py` — Contratos de entrada y salida (Pydantic)
Centraliza todas las validaciones en un solo lugar:
- **Entradas (`*Create`, inmutables y `extra="forbid"`):**
  - `VariableExpenseCreate`: pide solo `amount` y `category`. `occurred_on` usa `today()` (hora de
    Buenos Aires) por defecto y `concept` es opcional (si viene en blanco `"   "`, pasa a `None`).
  - `IncomeCreate`: `amount`, `concept`, `kind` (`sueldo`/`bono`/`otro`), `currency` (`ARS` por
    defecto, o `USD`) y `occurred_on` (hoy por defecto).
  - `InstallmentPurchaseCreate`: normaliza `first_installment_month` al día 1, valida el plan
    delegando a `InstallmentPlan` (misma fuente de verdad) y verifica que `purchase_date` no sea
    posterior al mes de la primera cuota.
- **Salidas (`*Read` y `MonthlySummary`):**
  - `CategoryRead`, `VariableExpenseRead`, `IncomeRead`, `InstallmentPurchaseRead`.
  - `MonthlyInstallmentItem` y `MonthlySummary`: trae `income_ars`, `income_usd` (separado para no
    mezclar monedas sin tipo de cambio), `fixed_expenses`, `variable_expenses`, `installments`,
    `total_expenses`, `balance_ars` y el detalle de cuotas facturadas ese mes.

> **Qué aprendimos con `OptionalConcept`:** si ponés `Field(max_length=200)` sobre una unión
> `str | None`, Pydantic intenta hacer `len(None)` cuando el campo queda vacío. La forma correcta
> en Pydantic v2 es aplicar `max_length` solo a la rama `str`:
> `Annotated[Annotated[str, Field(max_length=200)] | None, BeforeValidator(...)]`.

---

### `src/repositories/` — Acceso a datos (SQLAlchemy 2.0)

- **[categories.py](../../src/repositories/categories.py):**
  - `list_all(session)`: todas las categorías ordenadas por `id`.
  - `get_by_name(session, name)`: búsqueda *case-insensitive* (`LOWER(nombre) = LOWER(:name)`).
    Como la tabla tiene 10 filas, tarda ~0,05 ms y evita que los clientes tengan que saber IDs.
    Adentro de la base se guarda siempre `categoria_id` (entero de 2 bytes con índice y FK).
- **[movements.py](../../src/repositories/movements.py):**
  - Escrituras: `create_variable_expense`, `create_income`, `create_installment_purchase`.
  - Lecturas mensuales: `sum_incomes_by_currency_for_month`, `sum_variable_expenses_for_month`,
    `sum_fixed_expenses_for_month`, `list_installment_purchases_up_to_month`.

**Tres buenas prácticas clave en los repositorios:**
1. **Nunca llaman a `session.commit()`:** usan `session.flush()` para que Postgres asigne `id` y
   `creado_en` dentro de la transacción activa. Quien abre la transacción (`session_scope()`,
   FastAPI o el test) decide si hace `commit` o `rollback`.
2. **Intervalos semiabiertos `[inicio_mes, inicio_mes_siguiente)`:** filtrar
   `fecha >= '2026-11-01' AND fecha < '2026-12-01'` en vez de `EXTRACT(MONTH FROM fecha)` permite
   que Postgres use el índice B-tree de `fecha` y evita bugs con meses de 28/29/30/31 días.
3. **`DISTINCT ON (concepto)` en gastos fijos:** si un gasto fijo cambia de monto a mitad de mes
   (por ejemplo, el alquiler sube el día 15), `ORDER BY concepto, vigente_desde DESC` toma solo el
   último monto vigente en ese mes y evita sumarlo dos veces.

---

### `src/services/` — Casos de uso

- **[movements.py](../../src/services/movements.py):**
  - `list_categories(session)`
  - `register_variable_expense(session, data)`
  - `register_income(session, data)`
  - `register_installment_purchase(session, data)`
  - Si la categoría no existe, lanzan `NotFoundError` (que en el Paso 5 FastAPI traducirá a HTTP
    `404`).
- **[summary.py](../../src/services/summary.py):**
  - `get_monthly_summary(session, month=None)`: consulta liviana sin dbt. Si no se pasa `month`,
    usa `current_month()` en hora de Buenos Aires. Las cuotas del mes se calculan pasando las
    compras activas por `domain.installments.installment_for_month()`, manteniendo la lógica de
    redondeo en un solo lugar.
  - Cuando en la Fase 2 sumemos DolarAPI y la tabla `cotizaciones`, este servicio leerá la
    cotización de referencia de `negocio.configuracion` para ofrecer también los montos convertidos.

---

## 3. Cómo funcionan los tests contra Postgres sin ensuciar la base

En [tests/conftest.py](../../tests/conftest.py) definimos la fixture `db_session` usando el patrón
de **transacción externa con savepoints**:

1. Al arrancar cada test se abre una conexión real como `chanchito_app` y empieza una transacción.
2. Dentro de esa transacción se limpian las tablas de movimientos (nunca se borran categorías y
   nunca se hace commit) para que el test sea determinista incluso cuando ya tengas datos reales.
3. Corre el test (inserta, consulta, verifica restricciones reales de Postgres).
4. Al terminar el test se ejecuta `rollback()`: **la base queda exactamente como estaba antes**.

### Tests agregados (29 casos nuevos → 480 en total)

| Archivo | Qué prueba |
| --- | --- |
| `tests/domain/test_schemas.py` | Validación pura (sin DB): defaults de fecha/moneda, limpieza de espacios, rechazo de `float`, `datetime`, `purchase_date` posterior y conceptos > 200 caracteres. |
| `tests/services/test_movements.py` | Inserción real en Postgres de gastos variables, ingresos (ARS/USD), compras en cuotas (recargo y monto real), resolución *case-insensitive* de categoría y `NotFoundError`. |
| `tests/services/test_summary.py` | Mes vacío en ceros, agregación completa (ignorando otros meses, fijos vencidos y cuotas terminadas/futuras), cambio de gasto fijo a mitad de mes sin duplicar, y cuotas cruzando de año. |

---

## 4. Comandos de verificación

```bash
# Correr solo los tests nuevos de la capa de servicio y schemas
uv run pytest tests/domain/test_schemas.py tests/services/ -v

# Suite completa + lint + formato + tipado estático
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
