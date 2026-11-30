# Guía rápida de tests y calidad (`pytest`, `ruff`, `mypy`)

Todos los comandos se corren con **`uv run`** desde la raíz del proyecto: así usan el entorno
virtual `.venv` con Python 3.12 y las versiones fijadas en `uv.lock`.

> No hace falta `pip install pytest` ni `pip install pytest-cov`: ya están instalados en el grupo
> `dev` de `pyproject.toml` (se instalan con `uv sync`).

---

## 1. Estructura de los tests

```
tests/
├── conftest.py                            ← fixture db_session (transacción real con rollback automático)
├── api/
│   ├── conftest.py                        ← fixtures client (autenticado) y unauthenticated_client
│   ├── test_analytics.py                  ← endpoints /api/v1/analytics/* sobre los marts de dbt
│   ├── test_api.py                        ← endpoints HTTP, códigos 201/404/422, CORS, /health y /docs
│   ├── test_auth.py                       ← Bearer token (401 sin token / inválido, 200 válido, /health público)
│   ├── test_fixed_expenses.py             ← ciclo completo de gastos fijos (/api/v1/expenses/fixed)
│   ├── test_rates.py                      ← cotizaciones (/api/v1/rates) y dólar de referencia (/api/v1/settings/reference-rate)
│   ├── test_settings.py                   ← regla de presupuesto (/api/v1/settings/budget-rule)
│   └── test_trips.py                      ← CRUD de viajes e ítems (/api/v1/trips) y aislamiento de /api/v1/rates
├── app/
│   ├── test_api_client.py                 ← cliente HTTP (MockTransport): Bearer header y errores 401/422/conexión
│   └── test_formatting.py                 ← formato ARS/USD, conversión ARS→USD, normalización decimal y regla 50/30/20
├── bot/
│   ├── test_handlers.py                   ← filtro por chat_id, botones inline, confirmación de 1 línea y TelegramClient
│   └── test_parser.py                     ← parser puro de mensajes (gastos, +, cuotas, /saldo, atajos, sin float)
├── core/
│   ├── test_alerts.py                     ← alertas operativas por Telegram (HTTPS simulado, sin token, sin fuga)
│   └── test_clock.py                      ← zona horaria única (Buenos Aires) y fechas naive
├── domain/
│   ├── test_money_and_months.py           ← centavos, redondeo HALF_UP y suma/resta de meses
│   ├── test_schemas.py                    ← validación de esquemas Pydantic de entrada
│   ├── test_trips.py                      ← conversión multimoneda y cálculo mensual de ahorro para Viajes
│   └── installments/                      ← suite del motor de cuotas (dividida por tema)
│       ├── helpers.py                     ← make_plan(), amounts(), months()
│       ├── test_validation.py             ← reglas de entrada (rechazo de float, rangos, etc.)
│       ├── test_calculations.py           ← sin interés, recargo, monto real e invariante de redondeo
│       └── test_schedule.py               ← cronograma, cambio de año, cuota del mes y progreso
├── repositories/
│   └── test_models_metadata.py            ← guardas sobre el ORM (sin Float, NUMERIC(14,2), TZ)
└── services/
    ├── test_demo_seed.py                  ← datos sintéticos de ejemplo (6 meses) y protección contra BD no vacía
    ├── test_exchange_rates.py             ← DolarAPI client, caché TTL, UPSERT diario, fallback a BD y payload inválido
    ├── test_fixed_expenses.py             ← gastos fijos SCD Tipo 2 (alta, solapamiento, cambio de precio, baja)
    ├── test_movements.py                  ← registro de gastos, ingresos y cuotas contra Postgres
    ├── test_settings.py                   ← preferencias de regla 50/30/20 con UPSERT en negocio.configuracion
    ├── test_summary.py                    ← resumen mensual (fijos con vigencia, variables, cuotas, sobrante)
    └── test_trips.py                      ← viajes multimoneda, cambio de estado, fallback offline y aislamiento personal
```

> **Dato útil sobre `conftest.py`:** si alguna vez necesitás compartir *fixtures* entre varios
> archivos de una carpeta, el archivo especial que pytest reconoce automáticamente se llama
> exactamente **`conftest.py`** (sin `i`). Para funciones comunes sin fixtures, un `helpers.py`
> normal (como el que tenemos) es lo más claro.

---

## 2. Correr tests

| Qué querés hacer | Comando |
| --- | --- |
| Correr **todos** los tests del proyecto | `uv run pytest` |
| Correr una carpeta completa | `uv run pytest tests/domain/installments/` |
| Correr un archivo | `uv run pytest tests/domain/installments/test_calculations.py` |
| Correr una **clase** | `uv run pytest tests/domain/installments/test_calculations.py::TestSurcharge` |
| Correr **un test** específico | `uv run pytest tests/domain/installments/test_calculations.py::TestSurcharge::test_fractional_rate` |
| Un test parametrizado | `uv run pytest "tests/domain/installments/test_validation.py::TestPlanValidation::test_rejects_non_positive_total"` |

Pytest descubre automáticamente los archivos `test_*.py`, las funciones `test_*` y las clases `Test*`.

---

## 3. Filtrar por nombre (`-k`)

```bash
uv run pytest -k "surcharge"                 # tests cuyo nombre contenga "surcharge"
uv run pytest -k "TestSplitAmount"           # por nombre de clase
uv run pytest -k "rounding and not 120"      # combinar con and / or / not
uv run pytest -k "rejects"                   # todos los tests de validación que rechazan algo
```

---

## 4. Controlar la salida

```bash
uv run pytest -v               # verboso: muestra el nombre de cada test y PASSED/FAILED
uv run pytest -q               # silencioso: solo puntitos y resumen
uv run pytest -s               # muestra los print() (desactiva la captura de salida)
uv run pytest -rs              # muestra el motivo de los tests saltados (skipped)
uv run pytest -ra              # resumen de todo (ya viene activado en pyproject.toml)
uv run pytest --durations=10   # los 10 tests más lentos
```

---

## 5. Cuando algo falla

```bash
uv run pytest -x               # se detiene en el PRIMER fallo
uv run pytest --maxfail=3      # se detiene tras 3 fallos
uv run pytest --lf             # re-corre solo los que fallaron la última vez (last-failed)
uv run pytest --ff             # corre primero los que fallaron, luego el resto
uv run pytest --tb=short       # traceback corto (ideal para leer rápido)
uv run pytest --tb=no          # sin traceback
uv run pytest --pdb            # abre el debugger (pdb) en el punto del fallo
```

Combo muy útil mientras desarrollás:

```bash
uv run pytest --lf -x -v --tb=short
```

---

## 6. Explorar sin ejecutar

```bash
uv run pytest --collect-only          # lista los tests que encontraría, sin correrlos
uv run pytest --collect-only -q       # versión compacta
uv run pytest --fixtures              # lista los fixtures disponibles
```

En `TestRoundingInvariant`, `ROUNDING_CASES` define 8 casos borde con nombres legibles
(`classic-100-in-3`, `prime-11-high-precision-rate`, `max-numeric-14-2-and-120`, etc.), así cada
caso recolectado es claro y mantiene el 100% de cobertura sobre `domain/installments.py`.

---

## 7. Cobertura (`pytest-cov`)

`pytest-cov` ya está instalado y configurado en `pyproject.toml` con `source = ["src"]` y
`branch = true`:

```bash
uv run pytest --cov                                # cobertura de todo src/
uv run pytest --cov=domain --cov-report=term-missing  # muestra qué líneas faltan cubrir
uv run pytest --cov=domain --cov-report=html       # genera reporte en htmlcov/index.html (ignorado por git)
```

---

## 8. Por qué no tenés `ModuleNotFoundError`

El proyecto usa layout `src/` y ya está configurado en `pyproject.toml`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
addopts = ["-ra", "--strict-markers", "--strict-config"]
filterwarnings = ["error"]
```

- `pythonpath = ["src"]` hace que `from domain.installments import ...` funcione siempre.
- `filterwarnings = ["error"]` convierte cualquier advertencia en fallo, para no acumular deuda técnica.

---

## 9. Cómo leer el resultado

```
tests/domain/installments/test_validation.py .......................     [ 95%]
```

| Símbolo | Significado |
| --- | --- |
| `.` | pasó |
| `F` | falló (`assert` incorrecto o excepción inesperada) |
| `E` | error (falló el setup, un fixture o un import) |
| `s` | saltado (`pytest.skip`) |
| `x` | falla esperada (`xfail`) |

---

## 10. Las otras dos verificaciones de calidad (antes de cada commit)

En este repo, un cambio está listo cuando pasan las **tres** herramientas:

```bash
# 1. Linter y formato (ruff)
uv run ruff check .
uv run ruff format --check .       # para formatear automáticamente: uv run ruff format .

# 2. Tipado estático estricto (mypy)
uv run mypy src tests scripts

# 3. Suite de tests (pytest)
uv run pytest
```

Todo junto en una línea:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
