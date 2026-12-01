-- Totales mensuales de gasto histórico previos a la app (planillas Excel).

select
    date_trunc('month', mes)::date as mes,
    gasto_total::numeric(14, 2) as gasto_total,
    trim(fuente) as fuente,
    creado_en
from {{ source('negocio', 'historico_gastos_mensuales') }}
