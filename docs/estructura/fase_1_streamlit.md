# Fase 1 · Paso 6: Interfaz en Streamlit (página "Inicio")

Guía de lo construido en la rama `feat/streamlit-hoy`: aplicación multipágina en Streamlit
(`layout="wide"`) que consume la API FastAPI con Bearer token, muestra indicadores en vivo con
regla 50/30/20 y permite cargar gastos variables, ingresos y compras en cuotas.

---

## 1. Arquitectura desacoplada

`src/app/` **no importa** SQLAlchemy, ni `repositories`, ni `services`. Solo habla por HTTP con
tu FastAPI usando `API_BASE_URL` y `API_TOKEN` del `.env`.

```
src/app/
├── main.py          ← entrypoint: layout="wide" y st.navigation("Inicio", "Análisis")
├── api_client.py    ← cliente HTTP (httpx2) con Bearer token y traducción de errores
├── formatting.py    ← funciones puras: "$ 12.500,50", coma → punto, regla 50/30/20 (cero float)
└── views/
    ├── inicio.py    ← selector de mes (año actual fijo), tarjetas 50/30/20 y 3 pestañas de carga
    └── analisis.py  ← placeholder limpio para la Fase 2 (gráficos sobre marts de dbt y otros años)
```

---

## 2. Decisiones clave y mejoras aplicadas

1. **Cero `float` también en la interfaz:**
   - En Streamlit, `st.number_input` devuelve `float` de Python. Por eso los montos se cargan con
     `st.text_input` y pasan por `normalize_decimal_input()` (`"2500,50"` o `"$ 1.250,50"` →
     `"1250.50"`), viajando a FastAPI como string numérico exacto.
   - Incluso `st.progress(...)` recibe un entero `0..100` (`progress_percent()`), no un `float`.
2. **`layout="wide"` + tarjetas con borde (números sin recortes):**
   - `st.metric` en `layout="centered"` recortaba montos de 6+ dígitos con `...`.
   - Con `layout="wide"` y tarjetas `st.container(border=True)`, los números completos
     (`$ 1.250.000,00`) se ven enteros y pueden colorearse directamente en rojo o verde.
3. **Regla 50 / 30 / 20 en vivo (`evaluate_budget_health`):**
   - **Fijos + Cuotas > 50 %** del ingreso → tarjeta en **ROJO** + mensaje de alerta.
   - **Variables > 30 %** del ingreso → tarjeta en **ROJO** + mensaje de alerta.
   - **Sobrante ≥ 20 %** del ingreso → tarjeta en **VERDE** + mensaje positivo.
   - Si todavía no hay ingresos en ARS ese mes, no dispara falsas alertas.
4. **Año fijo en `Inicio`:**
   - El selector superior elige solo el **mes** del año actual (ver otros años queda para
     **Análisis**). En el formulario de cuotas sí podés elegir mes y año para la primera cuota,
     porque una compra en diciembre impacta en enero del año siguiente.
5. **Compra en cuotas en 2 pasos (`index=None`):**
   - `st.radio(..., index=None)` arranca sin selección previa: primero elegís *Sin interés*,
     *Con recargo (%)* o *Monto real por cuota* y recién ahí se despliega el formulario adaptado.
6. **Actualización en vivo sin recargar a mano (`st.rerun()`):**
   - Apenas se guarda un movimiento, guardamos el mensaje en `st.session_state["flash_success"]`
     y llamamos a `st.rerun()` para recalcular al instante las tarjetas de arriba.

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

Abrí **http://localhost:8501** en tu navegador. Si cerrás la Terminal 1 (la API), Streamlit no
explota: muestra un aviso claro indicando que no pudo conectarse a `API_BASE_URL`.

---

## 4. Tests agregados (`tests/app/`)

Son 20 casos rápidos (0,06 s) sin necesidad de levantar uvicorn ni Postgres:
- [test_formatting.py](../../tests/app/test_formatting.py): formato de moneda argentina,
  normalización de comas/puntos, cálculo de `% usado` y los bordes exactos de la regla 50/30/20
  (0 ingresos, 50/30/20 exacto y exceso en rojo).
- [test_api_client.py](../../tests/app/test_api_client.py): usando `httpx2.MockTransport`,
  verifica Bearer token, envío de montos como string y traducción de errores `401`, `422` y
  conexión caída.

```bash
uv run pytest tests/app/ -v
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
