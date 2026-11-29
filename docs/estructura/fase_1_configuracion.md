# Fase 1 · Configuración de la regla de presupuesto (50 / 30 / 20)

Guía de lo construido en la rama `feat/budget-settings`: persistencia de porcentajes
personalizables en `negocio.configuracion` (sin migración nueva), `UPSERT` idempotente en
PostgreSQL, endpoints `GET/PUT` en FastAPI y página **Configuración** en Streamlit conectada en
vivo con **Inicio**.

---

## 1. Concepto clave: `UPSERT` idempotente en PostgreSQL

En lugar de hacer "primero miro si existe y después decido si hago `INSERT` o `UPDATE`",
PostgreSQL ofrece **`INSERT ... ON CONFLICT (clave) DO UPDATE`** (conocido como **UPSERT**):

- Si la clave `regla_fijos_pct` no existe en `negocio.configuracion` → la **inserta**.
- Si ya existe → **actualiza** `valor`, `descripcion` y `actualizado_en = now()` en una sola
  operación atómica.
- Es **idempotente**: podés guardar los mismos valores 1 o 100 veces sin errores de clave
  duplicada.

Si el usuario nunca cambió la configuración (las 3 claves no existen en la tabla), el servicio
devuelve automáticamente el valor por defecto **`50 / 30 / 20`**.

---

## 2. Archivos creados / actualizados

| Capa | Archivo | Qué hace |
| --- | --- | --- |
| Dominio | `src/domain/schemas.py` | `BudgetRule` (3 enteros `0..100` que deben sumar exactamente `100 %`) y `DEFAULT_BUDGET_RULE` |
| Repositorio | `src/repositories/settings.py` | `get_many` y `upsert_many` con `pg_insert(...).on_conflict_do_update(...)` |
| Servicio | `src/services/settings.py` | `get_budget_rule` (con fallback a `50/30/20`) y `update_budget_rule` |
| API | `src/api/routers/settings.py` + `main.py` | `GET /api/v1/settings/budget-rule` y `PUT /api/v1/settings/budget-rule` |
| Interfaz | `src/app/views/configuracion.py`, `inicio.py`, `formatting.py`, `api_client.py`, `main.py` | Página **Configuración** en la barra lateral con suma en vivo, guardar y restaurar `50/30/20`; `Inicio` lee tu regla real para los colores y textos |
| Tests | `tests/services/test_settings.py`, `tests/api/test_settings.py`, `tests/app/test_formatting.py`, `tests/conftest.py` | 9 casos cubriendo default, `UPSERT` repetido, rechazo cuando la suma != 100 y evaluación en `Inicio` con regla personalizada |

---

## 3. Cómo probarlo

Con `uvicorn` y `streamlit` corriendo:
1. Abrí **Configuración** en la barra lateral de http://localhost:8501.
2. Probá cambiar los porcentajes (por ejemplo `60 / 25 / 15`) → vas a ver el indicador verde
   `Suma total: 100 % ✓` (si no suma 100, se pone en rojo y deshabilita el botón **Guardar regla**).
3. Guardá, volvé a **Inicio** y comprobá que los subtítulos (`tope 60 %`, `tope 25 %`,
   `meta ≥ 15 %`) y los colores rojo/verde reflejan tu nueva regla.
4. En **Configuración** también tenés el botón **Restaurar 50 / 30 / 20**.

### Comandos de verificación

```bash
uv run pytest tests/services/test_settings.py tests/api/test_settings.py tests/app/test_formatting.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
