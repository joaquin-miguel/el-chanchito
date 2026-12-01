# Fase 2 · Cotizaciones en tiempo real (`DolarAPI` + histórico diario)

Guía de lo implementado en el **Paso 12** (`feat/exchange-rates`): integración con DolarAPI sin
usar `float`, tabla histórica diaria en PostgreSQL, caché TTL de 5 minutos, fallback automático ante
caídas y valuación del sobrante mensual en USD.

---

## 1. Qué archivos se agregaron o actualizaron

| Capa | Archivo | Qué hace |
| --- | --- | --- |
| **Configuración** | `src/core/config.py`, `.env.example` | Agrega `DOLARAPI_BASE_URL` (default `https://dolarapi.com`) y `RATES_CACHE_TTL_SECONDS` (`300` s = 5 min) |
| **Excepciones y enums** | `src/core/exceptions.py`, `src/domain/enums.py` | `ExchangeRatesUnavailableError` (HTTP `503`), `ReferenceDollarType` (`mep`, `oficial`) y `QuoteCurrency` (`USD`; preparado para sumar otras monedas en Viajes) |
| **Base de datos** | `src/repositories/models.py`, `migrations/versions/20261129_0002_add_cotizaciones.py` | Tabla `negocio.cotizaciones` (`NUMERIC(12, 4)`) con unicidad por `(fecha, moneda, tipo)` y `CHECK` de valores positivos |
| **Repositorio** | `src/repositories/exchange_rates.py` | `upsert_daily_snapshots` (`ON CONFLICT DO UPDATE` para guardar una sola foto por día) y `list_latest` (`DISTINCT ON (moneda, tipo)`) |
| **Cliente externo** | `src/services/dolarapi_client.py` | Consulta `/v1/dolares` (solo **MEP** y **Oficial**) y `/v1/cotizaciones` (**EUR, BRL, CLP, UYU**) con `httpx2` y `json.loads(..., parse_float=Decimal)` para no tocar nunca `float` binario |
| **Servicio y caché** | `src/services/exchange_rates.py`, `src/services/settings.py` | Flujo `caché TTL -> DolarAPI + UPSERT diario -> fallback BD (is_stale=True) -> 503` y lectura/actualización de `cotizacion_referencia` en `negocio.configuracion` |
| **API FastAPI** | `src/api/routers/rates.py`, `src/api/routers/settings.py`, `src/api/errors.py`, `src/api/main.py` | `GET /api/v1/rates` (con `?refresh=true`), `GET /api/v1/settings/reference-rate` y `PUT /api/v1/settings/reference-rate` |
| **Streamlit UI** | `src/app/formatting.py`, `src/app/api_client.py`, `src/app/views/configuracion.py`, `src/app/views/inicio.py` | Selector de dólar de referencia + tabla de cotizaciones en **Configuración**, y equivalente en USD del sobrante mensual en **Inicio** |
| **Tests** | `tests/services/test_exchange_rates.py`, `tests/api/test_rates.py`, `tests/app/test_formatting.py`, `tests/conftest.py` | Tests con `httpx2.MockTransport` (sin internet): éxito, `UPSERT` diario, caché TTL, caída con fallback, caída sin histórico (`503`) y payload inválido |

---

## 2. Decisiones de diseño importantes

### 2.1. Cero `float` incluso contra APIs externas
DolarAPI responde números JSON (`1647.9`, `288.9051`). En lugar de usar `response.json()` (que
crea `float` binarios de Python), el cliente decodifica explícitamente con:

```python
json.loads(response.text, parse_float=Decimal, parse_int=Decimal)
```

Además valida que cada `venta` sea un `Decimal` finito mayor a cero antes de guardar nada, y
persiste los precios como `NUMERIC(12, 4)` (4 decimales cubren monedas regionales como BRL, CLP y
UYU sin perder precisión).

### 2.2. Foto diaria (`UPSERT`) + caché de 5 min + fallback
```text
GET /api/v1/rates
   │
   ├─ ¿Caché en memoria vigente (< 5 min) y refresh=false?
   │     └─ SÍ → responde inmediato (is_stale=false) sin pegarle a DolarAPI
   │
   └─ NO → consulta DolarAPI (/v1/dolares MEP/Oficial + /v1/cotizaciones EUR/BRL/CLP/UYU)
         ├─ ÉXITO → UPSERT en negocio.cotizaciones (1 fila por fecha/moneda/tipo)
         │          + actualiza caché → responde (is_stale=false)
         │
         └─ FALLO (timeout, 5xx, payload roto)
               ├─ ¿Hay fotos guardadas en negocio.cotizaciones?
               │     └─ SÍ → devuelve la última de cada moneda/tipo (is_stale=true)
               │              y Streamlit muestra un aviso en pantalla
               └─ NO  → responde HTTP 503 Service Unavailable
```

### 2.3. Valuación del sobrante mensual en USD
En **Inicio**, el sobrante en pesos (`balance_ars`) se divide por el precio de **venta** de la
cotización de referencia configurada (`MEP` por defecto, modificable en **Configuración**). Si
DolarAPI estuviera caída y todavía no existiera histórico en la BD, **Inicio** igual funciona y
simplemente oculta el equivalente en USD.

---

## 3. Comandos útiles

```bash
# Aplicar la migración 0002 (crea negocio.cotizaciones)
uv run alembic upgrade head
uv run alembic check

# Correr los tests nuevos de cotizaciones (sin conexión a internet)
uv run pytest -v tests/services/test_exchange_rates.py tests/api/test_rates.py tests/app/test_formatting.py

# Levantar API + Streamlit para probar en vivo
uv run uvicorn api.main:app --reload
uv run streamlit run src/app/main.py
```

### Probar los endpoints desde Swagger o `curl`
- `GET /api/v1/rates` — cotizaciones actuales (usa caché de 5 min).
- `GET /api/v1/rates?refresh=true` — saltea el caché y consulta DolarAPI en el momento.
- `GET /api/v1/settings/reference-rate` — consulta el dólar de referencia guardado (`mep` por defecto).
- `PUT /api/v1/settings/reference-rate` — cambia el dólar de referencia (`{"reference_type": "oficial"}`).

> **Nota sobre otras monedas (`EUR`, `BRL`, `CLP`, `UYU`):** la tabla `negocio.cotizaciones` ya
> está diseñada con `moneda CHAR(3)` y `NUMERIC(12, 4)` para soportarlas sin nuevas migraciones
> cuando implementemos el **Paso 13 (Módulo de Viajes)**.
