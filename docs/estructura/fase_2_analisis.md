# Fase 2 · Paso 10: Página "Análisis" en Streamlit con Plotly (sobre los marts de dbt)

Guía de lo construido en la rama `feat/streamlit-analisis`: lectura de los 3 marts precalculados
por dbt desde FastAPI con mínimo privilegio, 3 gráficos interactivos en Plotly con filtro de año y
mes, y manejo claro de `503` si todavía no se corrió `dbt build`.

---

## 1. Cómo se conectan dbt, Postgres, FastAPI y Streamlit

```
1. Batch (cuando querés actualizar gráficos):
   dbt build (como chanchito_dbt) ──► crea tablas analytics.mart_* en Postgres ──► dbt se apaga

2. En vivo (cuando abrís "Análisis"):
   Streamlit ──(HTTP + Bearer)──► FastAPI (como chanchito_app, solo SELECT) ──► analytics.mart_*
```

- **Mínimo privilegio intacto:** `chanchito_app` ahora tiene `USAGE` y `SELECT` sobre `analytics`
  (actualizado también en `docker/postgres/initdb/sql/01_roles_and_schemas.sql` para cualquier
  instalación nueva). Puede leer los marts, pero **nunca** crear ni modificar tablas en `analytics`.
- **Si alguien todavía no corrió `dbt build`:** `repositories/analytics.py` captura
  `UndefinedTable` y lanza `AnalyticsNotReadyError` → FastAPI responde **`503`** con el comando
  exacto para construir los marts y Streamlit muestra un aviso claro.

---

## 2. Qué se construyó

| Capa | Archivo | Qué hace |
| --- | --- | --- |
| Infra DB | `docker/postgres/initdb/sql/01_roles_and_schemas.sql` | `GRANT USAGE` + `ALTER DEFAULT PRIVILEGES ... GRANT SELECT` en `analytics` para `chanchito_app` |
| Dominio / Errores | `src/core/exceptions.py`, `src/domain/schemas.py` | `AnalyticsNotReadyError` + `SavingsEvolutionRow`, `CategoryExpenseRow`, `CommittedInstallmentRow` |
| Repositorio | `src/repositories/analytics.py` | Lectura parametrizada de `mart_capacidad_ahorro`, `mart_movimientos_mensuales` y `mart_cuotas_comprometidas` |
| Servicio + API | `src/services/analytics.py`, `src/api/routers/analytics.py`, `errors.py`, `main.py` | `GET /api/v1/analytics/savings-evolution`, `/expenses-by-category`, `/committed-installments` + handler `503` |
| Interfaz | `src/app/api_client.py`, `src/app/views/analisis.py` | Selector de **Año** (todos los años o uno puntual), 4 KPIs del período y 3 gráficos interactivos en Plotly |
| Tests | `tests/api/test_analytics.py` | 3 tests end-to-end verificando los 3 endpoints y filtros por año/mes (`200` y `422`) |

---

## 3. Los 3 gráficos de **Análisis**

1. ***"¿Cuánto pude ahorrar mes a mes?"*** (`mart_capacidad_ahorro`): barras agrupadas de
   Ingresos vs. Egresos y línea de Capacidad de ahorro.
2. ***"¿En qué categorías se me va la plata?"*** (`mart_movimientos_mensuales`): barras
   horizontales ordenadas de mayor a menor, con filtro adicional para ver todo el período o un mes
   puntual.
3. ***"¿Cuánto tengo comprometido en cuotas a futuro?"*** (`mart_cuotas_comprometidas`): barras
   coloreadas por estado (azul = mes actual, naranja = futuro, gris = pasado) + tabla detallada.

*(Nota técnica: todos los cálculos monetarios siguen ocurriendo en PostgreSQL `NUMERIC(14,2)` y
Python `Decimal`; solo se pasa el número ya calculado a Plotly en el último paso para dibujar las
barras, manteniendo los tooltips formateados desde `Decimal` con `format_ars`).*

---

## 4. Cómo verlo en pantalla

1. Asegurate de tener los marts actualizados:
   ```bash
   uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt
   ```
2. Con `uvicorn` y `streamlit` corriendo, abrí **Análisis** en la barra lateral de
   http://localhost:8501.

### Comandos de verificación

```bash
uv run pytest tests/api/test_analytics.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
