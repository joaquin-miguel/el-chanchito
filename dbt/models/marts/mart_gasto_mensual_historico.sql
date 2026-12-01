-- Serie histórica completa de gasto total mensual en ARS.
-- Combina los meses registrados en detalle en la app (`mart_capacidad_ahorro`, con prioridad)
-- con los totales históricos importados desde planillas previas (`stg_historico_gastos`),
-- sumando promedio móvil de 3 meses y variación porcentual mes a mes (MoM).

with app_meses as (
    select
        mes,
        egresos_totales as gasto_total,
        'app'::text as fuente
    from {{ ref('mart_capacidad_ahorro') }}
    where egresos_totales > 0
),

historico_solo as (
    select
        h.mes,
        h.gasto_total,
        'excel'::text as fuente
    from {{ ref('stg_historico_gastos') }} as h
    where not exists (
        select 1
        from app_meses as a
        where a.mes = h.mes
    )
),

unificado as (
    select mes, gasto_total, fuente from app_meses
    union all
    select mes, gasto_total, fuente from historico_solo
),

con_ventanas as (
    select
        mes,
        gasto_total::numeric(14, 2) as gasto_total,
        fuente,
        round(
            avg(gasto_total) over (
                order by mes
                rows between 2 preceding and current row
            ),
            2
        )::numeric(14, 2) as promedio_movil_3m,
        lag(gasto_total) over (order by mes) as gasto_mes_anterior
    from unificado
)

select
    mes,
    gasto_total,
    fuente,
    promedio_movil_3m,
    case
        when gasto_mes_anterior is not null and gasto_mes_anterior > 0 then round(
            (gasto_total - gasto_mes_anterior) * 100::numeric / gasto_mes_anterior,
            1
        )::numeric(7, 1)
        else null
    end as variacion_mom_pct
from con_ventanas
order by mes
