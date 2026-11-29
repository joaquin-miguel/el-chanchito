# Fase 1 · Paso 9: Capa `marts`, documentación y linaje (`dbt docs`)

Guía del cierre de la **Fase 1** (rama `feat/dbt-marts`): los 3 marts materializados como tablas
en `analytics`, el test singular de cuadre aritmético y la generación del catálogo y mapa de
linaje interactivo de dbt.

---

## 1. Linaje completo de datos en `el-chanchito`

```
negocio.categorias ────► stg_categorias ─────┐
negocio.ingresos ──────► stg_ingresos ───────┼──► mart_movimientos_mensuales ──► mart_capacidad_ahorro
negocio.gastos_fijos ──► stg_gastos_fijos ───► int_gastos_fijos_mensuales ──┘
negocio.gastos_variables ► stg_gastos_variables ────────────────────────────┘
negocio.compras_cuotas ► stg_compras_cuotas ─► int_cuotas_cronograma ───────┴──► mart_cuotas_comprometidas
negocio.inversiones ───► stg_inversiones
```

- **`staging` (6 vistas):** 1:1 con `negocio.*`, limpieza y tipado explícito (`NUMERIC(14,2)`).
- **`intermediate` (2 vistas):** expansión fila por fila con `generate_series` (`int_cuotas_cronograma`
  con centavos exactos e `int_gastos_fijos_mensuales` con `DISTINCT ON`).
- **`marts` (3 tablas):** listas para que la página **Análisis** de Streamlit (Fase 2) lea gráficos
  instantáneamente sin recalcular joins ni series.

---

## 2. Los 3 marts construidos (`dbt/models/marts/`)

| Tabla en `analytics` | Granularidad | Qué pregunta responde |
| --- | --- | --- |
| `mart_movimientos_mensuales` | 1 fila por movimiento (`ingreso`, `gasto_fijo`, `gasto_variable`, `cuota`) | *¿En qué categorías gasté este mes y cuál es el detalle completo?* |
| `mart_capacidad_ahorro` | 1 fila por mes | *¿Cuánto ingresó, cuánto gasté (comprometido vs. variable) y cuánto pude ahorrar cada mes?* |
| `mart_cuotas_comprometidas` | 1 fila por mes con cuotas | *¿Cuántas cuotas y cuánta plata ya tengo comprometida en meses futuros?* |

### Dos patrones de SQL que aprendimos en estos marts

1. **Agregación condicional con `FILTER (WHERE ...)`** en `mart_capacidad_ahorro.sql`:
   ```sql
   coalesce(sum(monto) filter (where tipo_movimiento = 'gasto_fijo'), 0)::numeric(14, 2)
   ```
   Es más limpio y legible que el viejo `SUM(CASE WHEN ... THEN monto ELSE 0 END)`.
2. **Test singular de cuadre** (`dbt/tests/assert_capacidad_ahorro_cuadra.sql`):
   verifica que en cada mes `egresos_totales = gastos_fijos + gastos_variables + gastos_cuotas` y
   `capacidad_ahorro_ars = ingresos_ars - egresos_totales`. Además comprobamos que los números de
   `mart_capacidad_ahorro` coinciden **al centavo** con `services.summary.get_monthly_summary()`.

---

## 3. Cómo ver la documentación y el grafo de linaje en el navegador

Toda la documentación de tablas y columnas vive en `_sources.yml`, `_seeds.yml`, `_stg_models.yml`,
`_int_models.yml` y `_marts_models.yml`. Para explorar el catálogo web interactivo:

```bash
# 1. Construir y testear todo el pipeline (132/132 en verde)
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt

# 2. Generar el catálogo de documentación y linaje
uv run --env-file .env dbt docs generate --project-dir dbt --profiles-dir dbt

# 3. Abrir el sitio interactivo en el navegador (http://localhost:8080)
uv run --env-file .env dbt docs serve --project-dir dbt --profiles-dir dbt --port 8080
```

En la esquina inferior derecha del sitio vas a ver el botón azul **View Lineage Graph**: hacé clic
para ver visualmente todo el flujo desde `negocio.*` hasta tus 3 marts.

> **Tip importante sobre `uv run --env-file .env`:** usá `--env-file .env` para **dbt** (porque
> `DBT_DB_USER`, `DBT_DB_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` y `POSTGRES_DB` son valores
> directos). Para los comandos de **Python** (`uvicorn`, `streamlit`, `pytest`, `alembic`), corré
> `uv run ...` **sin** `--env-file`, para que `pydantic-settings` expanda `${APP_DB_PASSWORD}`
> dentro de `DATABASE_URL`.
