# Dashboard `Análisis` (estilo Tableau en 1 pantalla) + Histórico Excel

Guía de lo implementado en la rama `feat/analisis-dashboard-historico`: tabla para totales
históricos previos a la app (`negocio.historico_gastos_mensuales`), nuevo mart en `dbt` y rediseño
interactivo sin scroll de la página **`📊 Análisis`** con switch dinámico `ARS / USD`.

---

## 1. Qué se agregó o modificó

| Capa | Archivos | Qué hace |
| --- | --- | --- |
| **Base de datos** | `src/repositories/models.py`, `migrations/versions/20261201_0004_add_historico_gastos.py` | Crea `negocio.historico_gastos_mensuales` (`mes PK`, `gasto_total NUMERIC(14,2)`, `fuente`), aislada de las tablas operativas para no distorsionar categorías ni ahorro |
| **dbt** | `dbt/models/staging/stg_historico_gastos.sql`, `dbt/models/marts/mart_gasto_mensual_historico.sql`, `_sources.yml`, `_stg_models.yml`, `_marts_models.yml` | Une meses detallados de la app (prioritarios) con meses planos del Excel, calculando **promedio móvil 3M** y **variación mes a mes (`MoM %`)** |
| **API + Cliente** | `src/domain/schemas.py`, `src/repositories/analytics.py`, `src/services/analytics.py`, `src/api/routers/analytics.py`, `src/app/api_client.py` | Expone `GET /api/v1/analytics/monthly-expenses-history` con filtros `year` e `include_excel` |
| **Dashboard UI** | `src/app/views/analisis.py` | Layout de 1 pantalla sin scroll estilo Tableau: slicers clicables (`Año`, `6M/12M/Todo`, `ARS/USD`, toggle `Histórico Excel`), 4 KPIs compactos, panel protagonista con 3 vistas (`Gasto histórico`, `Ahorro mensual`, `Composición Monto/%`) y 2 paneles laterales (`Categorías` y `Cuotas`) |

---

## 2. Cómo funciona la integración del histórico (`data/private/historico.csv`)

- Tus 10 meses históricos de planilla ya quedaron cargados directamente en tu PostgreSQL local
  (`negocio.historico_gastos_mensuales`) sin dejar scripts descartables en el repositorio, y el
  archivo CSV permanece en `data/private/` fuera de git.
- Como el backup diario (`docker/backup/backup.sh`) respalda todo el esquema `negocio`, esta tabla
  ya queda protegida automáticamente en tus backups diarios.
- Si cargás movimientos reales de un mes que ya existía en el Excel, `mart_gasto_mensual_historico`
  prioriza automáticamente el total calculado desde la app (`fuente = 'app'`) sin duplicar meses.
- Cada vez que cargues movimientos nuevos en la app, refrescá los marts de `Análisis` con:

```bash
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt
```
