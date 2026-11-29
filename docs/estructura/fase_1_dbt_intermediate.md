# Fase 1 · Paso 8: Capa `intermediate` en dbt (cuotas y gastos fijos)

Guía de lo construido en la rama `feat/dbt-intermediate`: las dos vistas analíticas que expanden
los planes de cuotas y las vigencias SCD Tipo 2 de gastos fijos fila por fila, más el test
singular que garantiza el redondeo exacto al centavo.

---

## 1. Los dos modelos de `dbt/models/intermediate/`

### `int_cuotas_cronograma.sql` — 1 fila por cuota futura
Toma cada plan de `stg_compras_cuotas`, le suma el nombre de categoría (`stg_categorias`) y lo
despliega en un cronograma mensual idéntico al motor de Python (`src/domain/installments.py`):

1. **Prioridad de precio:** `monto_cuota_real` > `tasa_interes_pct > 0` > `sin_interes`.
   - En PostgreSQL, `round(valor, 2)` sobre tipo `NUMERIC` redondea mitad-hacia-arriba
     (`10,045` → `10,05`), exactamente igual que `ROUND_HALF_UP` en Python.
2. **Explosión en filas (`CROSS JOIN LATERAL generate_series`):**
   ```sql
   cross join lateral generate_series(1, c.cant_cuotas) as gs(nro_cuota)
   ```
   `LATERAL` permite que `generate_series` lea la columna `c.cant_cuotas` de cada fila de la tabla
   de la izquierda: una compra en 3 cuotas produce 3 filas (`1, 2, 3`) y una en 12 produce 12.
3. **Cambio de año limpio (`make_interval`):**
   ```sql
   (c.mes_primera_cuota + make_interval(months => gs.nro_cuota - 1))::date as mes_cuota
   ```
   Sumar 2 meses a `2026-11-01` da automáticamente `2027-01-01`.
4. **Reparto exacto a centavos enteros:**
   - Convierte `monto_financiado` a centavos enteros (`bigint`), calcula `centavos_base` (`/`) y
     `resto_centavos` (`%`), y suma `+1` centavo a las primeras cuotas
     (`case when nro_cuota <= resto_centavos then 1 else 0 end`).
   - Así `$100,00` en 3 cuotas genera `33,34`, `33,33` y `33,33` (suma exacta `100,00`).

### `int_gastos_fijos_mensuales.sql` — 1 fila por concepto y mes
Toma los tramos SCD Tipo 2 `[vigente_desde, vigente_hasta]` de `stg_gastos_fijos` y los expande
mes a mes con `generate_series(mes_inicio, mes_fin, interval '1 month')`:

- **Vigencias abiertas (`vigente_hasta IS NULL`):** se expanden hasta el **mes actual** en hora de
  Buenos Aires (`now() at time zone 'America/Argentina/Buenos_Aires'`), o hasta `mes_inicio` si el
  gasto arranca en un mes futuro.
- **Sin duplicados ante cambios a mitad de mes (`DISTINCT ON`):**
  ```sql
  select distinct on (concepto, mes) ...
  order by concepto, mes, vigente_desde desc, gasto_fijo_id desc
  ```
  Si un servicio subió el día 15, conserva solo el último monto vigente de ese mes. La clave
  `gasto_fijo_mes_key = concepto || '-' || YYYY-MM` tiene test `unique` para blindarlo.

---

## 2. Test singular propio: `dbt/tests/assert_cuotas_suman_total_financiado.sql`

A diferencia de los tests genéricos en YAML (`not_null`, `unique`), un **test singular** es un
archivo `.sql` que busca **filas inválidas**:

```sql
select compra_cuota_id, sum(monto_cuota), monto_financiado
from {{ ref('int_cuotas_cronograma') }}
group by compra_cuota_id, cant_cuotas, monto_financiado
having sum(monto_cuota) <> monto_financiado or count(*) <> cant_cuotas
```

- Si devuelve **0 filas** → el test **PASA**.
- Si devuelve **1 o más filas** → **FALLA** `dbt build` y detiene el pipeline antes de construir
  los marts.

---

## 3. Comandos de verificación

```bash
# Construye y testea todo (2 seeds, 8 vistas, 89 tests — 99/99 en verde)
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt

# Correr solo la capa intermediate y sus tests (el + a la izquierda incluye los padres de staging)
uv run --env-file .env dbt build --select +path:models/intermediate --project-dir dbt --profiles-dir dbt

# Correr únicamente el test singular de cuotas
uv run --env-file .env dbt test --select assert_cuotas_suman_total_financiado --project-dir dbt --profiles-dir dbt
```
