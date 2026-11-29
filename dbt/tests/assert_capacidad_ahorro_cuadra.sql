-- Test singular de dbt:
-- PASA si devuelve 0 filas. Verifica la consistencia aritmética de cada mes en `mart_capacidad_ahorro`.

select
    mes,
    ingresos_ars,
    gastos_fijos,
    gastos_variables,
    gastos_cuotas,
    gastos_comprometidos,
    egresos_totales,
    capacidad_ahorro_ars
from {{ ref('mart_capacidad_ahorro') }}
where
    gastos_comprometidos <> (gastos_fijos + gastos_cuotas)
    or egresos_totales <> (gastos_fijos + gastos_variables + gastos_cuotas)
    or capacidad_ahorro_ars <> (ingresos_ars - egresos_totales)
