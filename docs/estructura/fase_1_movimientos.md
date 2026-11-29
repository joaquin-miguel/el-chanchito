# Fase 1 · Últimos movimientos del mes y eliminación

Guía de lo construido en la rama `feat/recent-movements`: listado unificado de gastos variables,
ingresos y compras en cuotas del mes seleccionado, endpoints `DELETE` con `204 No Content`, y un
desplegable colapsado en **Inicio** con botón rojo `🗑️` y confirmación en modal.

---

## 1. Qué se construyó

| Capa | Archivo | Qué hace |
| --- | --- | --- |
| Dominio | `src/domain/schemas.py` | `MovementKind` y `MovementItem` (vista unificada para el listado mensual) |
| Repositorio | `src/repositories/movements.py` | Consultas por mes (`list_variable_expenses_for_month`, `list_incomes_for_month`, `list_installment_purchases_for_month`) y bajas por id (`delete_*`) |
| Servicio | `src/services/movements.py` | `list_movements_for_month` (combina los 3 tipos, ordena del más nuevo al más viejo y corta en `limit`) y `delete_*` (lanzan `NotFoundError` si el id no existe) |
| API | `src/api/dependencies.py`, `routers/movements.py`, `routers/summary.py`, `main.py` | `parse_month_query` compartido, `GET /api/v1/movements`, 3 `DELETE` devolviendo `204 No Content` (o `404`), y `"DELETE"` habilitado en CORS |
| Interfaz | `src/app/api_client.py`, `views/movements_history.py`, `views/inicio.py` | Manejo de `204` sin parsear JSON vacío; desplegable colapsado `Últimos movimientos de <Mes> (N)` con botón rojo `🗑️` por fila y modal `@st.dialog("Eliminar movimiento")` |
| Tests | `tests/services/test_movements.py`, `tests/api/test_api.py`, `tests/app/test_api_client.py` | 5 tests nuevos cubriendo ordenamiento, borrado de los 3 tipos (`204`/`404`) y respuesta vacía `204` en el cliente HTTP |

---

## 2. Dos detalles útiles para recordar

1. **HTTP `204 No Content` en `DELETE`:** cuando eliminás un recurso, la convención REST es
   responder `204` sin cuerpo JSON. En `ChanchitoApiClient._request()` revisamos
   `response.status_code == 204` antes de llamar a `response.json()` para evitar errores de JSON
   vacío.
2. **Compras en cuotas visibles tanto en el mes de compra como en el de la primera cuota:** si en
   noviembre cargás por error una compra cuya primera cuota arranca en diciembre, aparece igual en
   el listado de noviembre para que puedas borrarla sin cambiar de mes.

---

## 3. Verificaciones

```bash
uv run pytest tests/services/test_movements.py tests/api/test_api.py tests/app/test_api_client.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
