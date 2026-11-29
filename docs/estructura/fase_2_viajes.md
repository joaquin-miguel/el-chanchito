# Fase 2 · Módulo de Viajes (`viajes` y `viaje_items`)

Guía de lo implementado en el **Paso 13** (`feat/trips`): planificador de viajes multimoneda,
totalmente separado de los gastos personales mensuales, con conversión automática vía DolarAPI (o
tipo de cambio manual) y cálculo del ahorro mensual necesario frente a tu sobrante actual.

---

## 1. Qué archivos se agregaron o actualizaron

| Capa | Archivo | Qué hace |
| --- | --- | --- |
| **Dominio** | `src/domain/enums.py`, `src/domain/money.py`, `src/domain/trips.py`, `src/domain/schemas.py` | 11 categorías de viaje, 6 monedas (`ARS/USD/EUR/BRL/CLP/UYU`), 3 estados (`estimado/reservado/pagado`), tipo `PositiveExchangeRate` y motor puro `compute_trip_savings_plan` (100 % `Decimal`) |
| **Base de datos** | `src/repositories/models.py`, `migrations/versions/20261129_0003_add_viajes.py` | Tablas `negocio.viajes` y `negocio.viaje_items` (`ON DELETE CASCADE`, `CHECK` de montos/fechas/estados/categorías/monedas) |
| **Cotizaciones regionales** | `src/services/dolarapi_client.py`, `src/services/exchange_rates.py` | `fetch_regional_currencies()` (`/v1/cotizaciones` para `EUR`, `BRL`, `CLP`, `UYU`) y `get_travel_currency_rates()` con caché de 5 min y fallback a `negocio.cotizaciones`, **sin modificar** la vista de Configuración (que sigue mostrando solo MEP y Oficial) |
| **Repositorio y servicio** | `src/repositories/trips.py`, `src/services/trips.py` | CRUD de viajes e ítems, conversión a ARS (priorizando `tipo_cambio_manual` sobre DolarAPI), desglose por categoría y comparación contra el sobrante del mes actual |
| **API FastAPI** | `src/api/routers/trips.py`, `src/api/main.py` | `/api/v1/trips` (`GET`, `POST`, `DELETE`), `/api/v1/trips/{id}/summary`, `/api/v1/trips/{id}/items` (`POST`, `DELETE`) y `PATCH .../status` |
| **Streamlit UI** | `src/app/views/viajes.py`, `src/app/main.py`, `src/app/api_client.py`, `src/app/formatting.py` | Nueva página `✈️ Viajes` con 4 KPIs, barra de avance pagado, semáforo de ahorro mensual, gráfico horizontal por categoría y gestión interactiva de ítems |
| **Tests** | `tests/domain/test_trips.py`, `tests/services/test_trips.py`, `tests/api/test_trips.py` | 10 tests: cálculo mensual, casos borde (`pagado`, `0 meses`, déficit), aislamiento del resumen personal, fallback offline y validación HTTP |

---

## 2. Reglas de negocio clave

### 2.1. Categorías propias de viaje (11)
`Vuelos` · `Bus` · `Tren` · `Transporte local` · `Alojamiento` · `Comida` · `Excursiones` ·
`Actividades` *(museos, entradas, shows)* · `Seguro` · `Compras` · `Otros`.

### 2.2. Conversión a pesos (`resolve_item_ars`)
1. Si la moneda es **`ARS`**: se toma el monto directo (`TC = 1`).
2. Si el ítem tiene **`tipo_cambio_manual`**: siempre prevalece sobre la cotización de mercado
   (útil cuando ya pagaste con tarjeta a un tipo de cambio exacto).
3. Si no tiene TC manual:
   - **`USD`** usa el precio de **venta** de tu dólar de referencia (`MEP` u `Oficial`).
   - **`EUR`, `BRL`, `CLP`, `UYU`** usan `/v1/cotizaciones` de DolarAPI (cacheadas 5 min y guardadas
     en `negocio.cotizaciones` como foto diaria para tener fallback offline).
4. Si DolarAPI está caída y no existe histórico para una moneda puntual, la pantalla sigue
   funcionando y avisa qué moneda quedó sin cotizar.

### 2.3. Cálculo de ahorro mensual (`compute_trip_savings_plan`)
- `falta_juntar = reservado + estimado` (`total - pagado`).
- `meses_restantes` = meses calendario completos entre el mes actual y `fecha_inicio` del viaje
  (mínimo `0`).
- `ahorro_mensual_necesario = falta_juntar / meses_restantes` (si `meses_restantes == 0`, equivale
  a todo lo pendiente).
- Se compara contra tu **sobrante del mes actual** (`balance_ars`) para mostrar el semáforo
  (margen o faltante mensual) y cuántos meses estimados tardarías al ritmo actual.

---

## 3. Comandos útiles

```bash
# Aplicar migración 0003 (crea negocio.viajes y negocio.viaje_items)
uv run alembic upgrade head
uv run alembic check

# Correr los tests de Viajes
uv run pytest -v tests/domain/test_trips.py tests/services/test_trips.py tests/api/test_trips.py
```

---

## 4. Roadmap futuro · Fase 4: Ciencia de Datos y Forecasting

Hoy la comparación del plan de ahorro de un viaje usa el **sobrante del mes actual** (simple, en
vivo y sin requerir historial previo). Cuando acumules varios meses de datos reales en los marts
de `dbt` (`analytics.mart_capacidad_ahorro` y `analytics.mart_movimientos_mensuales`), queda
anotada como **Fase 4** la incorporación de modelos de **Ciencia de Datos** sobre el warehouse:

- **Tendencia real de ahorro:** media móvil ponderada / suavizado exponencial sobre la serie
  mensual de `mart_capacidad_ahorro` en lugar de depender de un solo mes.
- **Estacionalidad:** modelar meses atípicos (aguinaldos de junio/diciembre, picos de servicios en
  invierno/verano, vacaciones).
- **Proyección probabilística para viajes:** estimar intervalos de confianza o simulación Monte
  Carlo sobre tu ahorro futuro (*"con 80 % de probabilidad llegás al presupuesto de tu viaje para
  marzo"*).
- **Detección de anomalías:** alertar cuando una categoría de gasto variable se desvía
  significativamente de su comportamiento histórico.
