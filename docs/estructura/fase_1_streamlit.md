# Fase 1 · Paso 6: Interfaz en Streamlit (página "Hoy")

Guía de lo construido en la rama `feat/streamlit-hoy`: aplicación multipágina en Streamlit que
consume la API FastAPI con Bearer token, muestra indicadores en vivo del mes y permite cargar
gastos variables, ingresos y compras en cuotas.

---

## 1. Arquitectura desacoplada

`src/app/` **no importa** SQLAlchemy, ni `repositories`, ni `services`. Solo habla por HTTP con
tu FastAPI usando `API_BASE_URL` y `API_TOKEN` del `.env`.

```
src/app/
├── main.py          ← entrypoint: st.set_page_config() y st.navigation("Hoy", "Análisis")
├── api_client.py    ← cliente HTTP (httpx2) con Bearer token y traducción de errores
├── formatting.py    ← funciones puras: "$ 12.500,50", coma → punto, % usado (cero float)
└── views/
    ├── hoy.py       ← selector de mes, KPIs en vivo, barra de % usado y 3 pestañas de carga
    └── analisis.py  ← placeholder limpio para la Fase 2 (gráficos sobre marts de dbt)
```

---

## 2. Decisiones clave que conviene entender

1. **Cero `float` también en la interfaz:**
   - En Streamlit, `st.number_input` devuelve `float` de Python. Por eso los montos se cargan con
     `st.text_input` y pasan por `normalize_decimal_input()` (`"2500,50"` o `"$ 1.250,50"` →
     `"1250.50"`), viajando a FastAPI como string numérico exacto.
   - Incluso `st.progress(...)` recibe un entero `0..100` (`progress_percent()`), no un `float`.
2. **Actualización en vivo sin recargar a mano (`st.rerun()`):**
   - En Streamlit, cada interacción ejecuta el script de arriba hacia abajo. Como los indicadores
     del mes se dibujan *arriba* de los formularios, apenas se guarda un movimiento guardamos el
     mensaje de confirmación en `st.session_state["flash_success"]` y llamamos a `st.rerun()`.
   - Así, en el mismo instante se vuelve a consultar `GET /api/v1/summary`, se actualizan el
     sobrante y el `% usado`, se limpia el formulario (`clear_on_submit=True`) y aparece el banner
     verde arriba.
3. **Selector de modalidad de cuotas fuera de `st.form`:**
   - Dentro de un `st.form`, los widgets no re-renderizan hasta apretar el botón de envío. Al dejar
     el `st.radio("Modalidad de financiación")` justo arriba del formulario, cambiar entre *Sin
     interés*, *Con recargo (%)* y *Monto real por cuota* muestra u oculta el campo correspondiente
     al instante.
4. **Dependencia HTTP (`httpx2`) en `dependencies` principales:**
   - Antes `httpx2` estaba solo en el grupo `dev` (para `TestClient`). Lo promovimos a dependencias
     de producción en `pyproject.toml` para usarlo en `ChanchitoApiClient` sin sumar paquetes
     extra al `uv.lock`.

---

## 3. Cómo levantarlo en tu compu (2 terminales)

Con PostgreSQL corriendo en Docker (`docker compose up -d --wait`):

**Terminal 1 — API FastAPI:**
```bash
uv run uvicorn api.main:app --reload
```

**Terminal 2 — Interfaz Streamlit:**
```bash
uv run streamlit run src/app/main.py
```

Abrí **http://localhost:8501** en tu navegador:
- Cargá un ingreso (pestaña **Ingreso**) → vas a ver actualizarse al instante **Ingresos (ARS)**,
  **Sobrante** y la barra de **% usado**.
- Cargá un gasto variable (pestaña **Gasto variable**) → se recalcula el sobrante y el porcentaje
  en vivo.
- Cargá una compra en cuotas (pestaña **Compra en cuotas**) → si arranca este mes, aparece en
  **Cuotas del mes** y en el desplegable con su etiqueta (`1/3`, `1/6`, etc.).

> Si cerrás la Terminal 1 (la API), Streamlit no explota: te muestra un aviso claro indicando que
> no pudo conectarse a `API_BASE_URL` y qué comando correr.

---

## 4. Tests agregados (`tests/app/`)

Son 17 casos rápidos (0,07 s) sin necesidad de levantar uvicorn ni Postgres:
- [test_formatting.py](../../tests/app/test_formatting.py): formato de moneda argentina
  (`$ 1.234.567,89`, negativos, USD), normalización de comas/puntos, rechazo de texto inválido y
  cálculo de `% usado` (incluyendo ingresos en `0` y gastos > 100 %).
- [test_api_client.py](../../tests/app/test_api_client.py): usando `httpx2.MockTransport`,
  verifica que siempre viaja `Authorization: Bearer ...`, que el monto se manda como string, y
  que los errores `401`, `422` y API caída devuelven mensajes claros en español.

```bash
uv run pytest tests/app/ -v
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
