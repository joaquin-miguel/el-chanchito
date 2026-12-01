-- Evolución mensual de ingresos, egresos y capacidad de ahorro (1 fila por mes).
-- Usa agregación condicional con `FILTER (WHERE ...)` sobre `mart_movimientos_mensuales`
-- para mantener una única fuente de verdad.

with por_mes as (
    select
        mes,
        coalesce(
            sum(monto) filter (where tipo_movimiento = 'ingreso' and moneda = 'ARS'),
            0
        )::numeric(14, 2) as ingresos_ars,
        coalesce(
            sum(monto) filter (where tipo_movimiento = 'ingreso' and moneda = 'USD'),
            0
        )::numeric(14, 2) as ingresos_usd,
        coalesce(
            sum(monto) filter (where tipo_movimiento = 'gasto_fijo' and moneda = 'ARS'),
            0
        )::numeric(14, 2) as gastos_fijos,
        coalesce(
            sum(monto) filter (where tipo_movimiento = 'gasto_fijo' and moneda = 'USD'),
            0
        )::numeric(14, 2) as gastos_fijos_usd,
        coalesce(
            sum(monto) filter (where tipo_movimiento = 'gasto_variable' and moneda = 'ARS'),
            0
        )::numeric(14, 2) as gastos_variables,
        coalesce(
            sum(monto) filter (where tipo_movimiento = 'cuota' and moneda = 'ARS'),
            0
        )::numeric(14, 2) as gastos_cuotas,
        coalesce(
            sum(monto) filter (where tipo_movimiento = 'cuota' and moneda = 'USD'),
            0
        )::numeric(14, 2) as gastos_cuotas_usd
    from {{ ref('mart_movimientos_mensuales') }}
    group by mes
)

select
    mes,
    ingresos_ars,
    ingresos_usd,
    gastos_fijos,
    gastos_fijos_usd,
    gastos_variables,
    gastos_cuotas,
    gastos_cuotas_usd,
    (gastos_fijos + gastos_cuotas)::numeric(14, 2) as gastos_comprometidos,
    (gastos_fijos + gastos_variables + gastos_cuotas)::numeric(14, 2) as egresos_totales,
    (ingresos_ars - (gastos_fijos + gastos_variables + gastos_cuotas))::numeric(14, 2)
        as capacidad_ahorro_ars,
    case
        when ingresos_ars > 0 then round(
            (ingresos_ars - (gastos_fijos + gastos_variables + gastos_cuotas))
            * 100::numeric / ingresos_ars,
            1
        )::numeric(7, 1)
        else null
    end as tasa_ahorro_pct
from por_mes
order by mes
