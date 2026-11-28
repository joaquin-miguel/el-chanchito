# Fase 1 · Gastos fijos y suscripciones (SCD Tipo 2)

Guía de lo construido en la rama `feat/fixed-expenses`: alta, listado, actualización de precio
con historial automático y baja de gastos fijos/suscripciones de punta a punta (dominio,
repositorio, servicio, API FastAPI y 4ª pestaña en Streamlit).

---

## 1. El concepto de Ingeniería de Datos: SCD Tipo 2

Una **Slowly Changing Dimension Tipo 2** guarda la historia de los cambios de valor sin pisar los
registros anteriores. En `negocio.gastos_fijos`, cada fila representa un tramo de vigencia
`[vigente_desde, vigente_hasta]`:

- **`vigente_hasta = NULL`** significa "sigue vigente indefinidamente" (ideal para Spotify, plan
  de celular, Internet o alquiler).
- **Cuando cambia el precio** *(por ejemplo, sube el celular de \$ 15.000 a \$ 18.500 desde el
  01/12/2026)*:
  1. Se cierra la fila actual poniendo `vigente_hasta = fecha_cambio - 1 día` (`30/11/2026`) y se
     hace `session.flush()` para que Postgres valide la restricción anti-solapamiento (GiST).
  2. Se inserta la fila nueva con el nuevo monto, `vigente_desde = 01/12/2026` y `vigente_hasta = NULL`.
  3. Todo ocurre dentro de la **misma transacción**: si algo falla, se deshace entero.
- **Corrección el mismo día:** si actualizás el precio con la misma fecha `vigente_desde`, corrige
  `monto` en esa misma fila en vez de crear un rango inválido.
- **Dar de baja:** simplemente completa `vigente_hasta`. Los meses previos conservan su cálculo y
  desde el mes siguiente deja de contarse.

---

## 2. Archivos creados / actualizados

| Capa | Archivo | Qué hace |
| --- | --- | --- |
| Dominio | `src/domain/schemas.py` | `FixedExpenseCreate`, `FixedExpenseUpdateAmount`, `FixedExpenseClose`, `FixedExpenseRead` |
| Repositorio | `src/repositories/fixed_expenses.py` | `list_active`, `get_by_id_with_category`, `has_overlapping_range`, `create` |
| Servicio | `src/services/fixed_expenses.py` | `list_active_fixed_expenses`, `register_fixed_expense`, `update_fixed_expense_amount` (SCD2), `close_fixed_expense` |
| API | `src/api/routers/fixed_expenses.py` + `main.py` | `GET/POST /api/v1/expenses/fixed`, `PUT /{id}/amount`, `PATCH /{id}/close` + métodos `PUT`/`PATCH` en CORS |
| Interfaz | `.streamlit/config.toml` + `src/app/main.py` + `api_client.py` + `views/fixed_expenses_tab.py` | Tema azul (`#1F6FEB`) para Guardar/Actualizar, botones rojos (`danger_*`) para Dar de baja, y 4ª pestaña **Gastos fijos** con botón `+ Nuevo gasto fijo` arriba, botones `✏️` y `🗑️` por fila y modales `@st.dialog` |
| Tests | `tests/services/test_fixed_expenses.py` + `tests/api/test_fixed_expenses.py` | 10 tests cubriendo SCD2, mes anterior intacto, corrección el mismo día, solapamiento (`422`), baja y `404` |

---

## 3. Endpoints nuevos en Swagger (`/docs`)

| Método y ruta | Uso | Código éxito |
| --- | --- | :---: |
| `GET /api/v1/expenses/fixed` | Lista gastos fijos vigentes hoy | `200` |
| `POST /api/v1/expenses/fixed` | Crea un gasto fijo nuevo | `201` |
| `PUT /api/v1/expenses/fixed/{id}/amount` | Actualiza monto preservando historial (SCD2) | `200` |
| `PATCH /api/v1/expenses/fixed/{id}/close` | Da de baja cerrando `vigente_hasta` | `200` |

---

## 4. Cómo probarlo

Con `uvicorn` y `streamlit` corriendo:
1. Entrá a la pestaña **Gastos fijos** en http://localhost:8501.
2. Cargá una suscripción (ej. `Plan celular`, `Servicios`, `15000`, sin fecha fin) → vas a ver
   subir al instante la tarjeta **Fijos + Cuotas** arriba.
3. Probalo en **Actualizar precio** cambiando a `18500` con fecha del mes que viene → si alternás
   el selector de mes arriba, el mes actual conserva `15000` y el siguiente muestra `18500`.

### Comandos de verificación

```bash
uv run pytest tests/services/test_fixed_expenses.py tests/api/test_fixed_expenses.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
