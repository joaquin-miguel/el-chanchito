# Gastos fijos y cuotas en USD + Monedas regionales en Configuración

Guía de lo implementado en la rama `feat/usd-expenses`: soporte para cargar **gastos fijos**
(suscripciones en dólares) y **compras en cuotas con tarjeta** en `ARS` o `USD` manteniendo ambas
monedas estrictamente separadas, más visibilidad de `EUR`, `BRL`, `CLP` y `UYU` en Configuración.

---

## 1. Qué se agregó o actualizó

| Capa | Archivos | Qué hace |
| --- | --- | --- |
| **Base de datos** | `src/repositories/models.py`, `migrations/versions/20261201_0005_add_moneda_fijos_cuotas.py` | Agrega columna `moneda CHAR(3) NOT NULL DEFAULT 'ARS'` (`CHECK IN ('ARS', 'USD')`) en `negocio.gastos_fijos` y `negocio.compras_cuotas` |
| **Esquemas y servicios** | `src/domain/schemas.py`, `src/repositories/fixed_expenses.py`, `src/services/fixed_expenses.py`, `src/repositories/movements.py`, `src/services/movements.py`, `src/services/summary.py` | Persiste `currency`, conserva la moneda en actualizaciones SCD2 de gastos fijos, y devuelve `fixed_expenses_usd` e `installments_usd` **separados** de `ARS` para no contaminar `balance_ars` ni la regla `50/30/20` |
| **Cotizaciones** | `src/services/dolarapi_client.py`, `src/services/exchange_rates.py`, `src/api/routers/rates.py`, `src/app/formatting.py` | Muestra en `Configuración` únicamente **Dólar MEP** y **Dólar Oficial** (para USD) junto con **Euro (EUR)**, **Real brasileño (BRL)**, **Peso chileno (CLP)** y **Peso uruguayo (UYU)**, unificando el caché con Viajes |
| **Streamlit y Bot** | `src/app/api_client.py`, `src/app/views/movimientos.py`, `src/app/views/fixed_expenses_tab.py`, `src/app/views/inicio.py`, `src/bot/parser.py`, `src/bot/handlers.py` | Selector `ARS / USD` en Gastos fijos y Compras en cuotas, cuotas en USD en el Bot (`300 usd 3c compras auriculares`), indicador `+ USD ...` en la tarjeta **Fijos + Cuotas** y formato correcto por moneda en *Cuotas facturadas este mes* |
| **dbt** | `stg_gastos_fijos`, `stg_compras_cuotas`, `int_gastos_fijos_mensuales`, `int_cuotas_cronograma`, `mart_movimientos_mensuales`, `mart_capacidad_ahorro`, `mart_cuotas_comprometidas` | Propaga `moneda` a toda la cadena analítica, agrega `gastos_fijos_usd`, `gastos_cuotas_usd` y `monto_comprometido_usd`, y filtra `moneda = 'ARS'` en el desglose por categoría en pesos |

---

## 2. Regla contable aplicada (Opción A: sin mezclar monedas)

- Tus **ingresos, gastos fijos y cuotas en USD** se acumulan por separado (`income_usd`,
  `fixed_expenses_usd`, `installments_usd`) porque en Argentina es habitual cancelar consumos de
  tarjeta en dólares desde una cuenta en USD.
- Tu **`Sobrante (ARS)`** y los semáforos de tu regla de presupuesto (`50 / 30 / 20`) siguen
  calculándose exclusivamente sobre tus flujos en pesos.
