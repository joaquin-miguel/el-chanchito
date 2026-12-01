-- Expande las vigencias SCD Tipo 2 de `stg_gastos_fijos` en 1 fila por mes calendario.
--   * Las vigencias sin fecha de fin (vigente_hasta IS NULL) se expanden hasta el mes actual
--     en zona horaria America/Argentina/Buenos_Aires (o hasta su mes de inicio si es futuro).
--   * Si un mismo concepto cambió de precio a mitad de mes, `DISTINCT ON (concepto, mes)`
--     conserva únicamente el último monto vigente en ese mes (sin duplicar).

with horizonte as (
    select
        date_trunc('month', now() at time zone 'America/Argentina/Buenos_Aires')::date as mes_actual
),

tramos as (
    select
        gf.gasto_fijo_id,
        gf.concepto,
        gf.categoria_id,
        cat.categoria_nombre,
        gf.monto,
        gf.moneda,
        gf.vigente_desde,
        gf.vigente_hasta,
        date_trunc('month', gf.vigente_desde)::date as mes_inicio,
        case
            when gf.vigente_hasta is not null
                then date_trunc('month', gf.vigente_hasta)::date
            else greatest(h.mes_actual, date_trunc('month', gf.vigente_desde)::date)
        end as mes_fin
    from {{ ref('stg_gastos_fijos') }} as gf
    inner join {{ ref('stg_categorias') }} as cat
        on gf.categoria_id = cat.categoria_id
    cross join horizonte as h
),

expandidos as (
    select
        t.gasto_fijo_id,
        t.concepto,
        t.categoria_id,
        t.categoria_nombre,
        t.monto,
        t.moneda,
        t.vigente_desde,
        t.vigente_hasta,
        gs.mes_ts::date as mes
    from tramos as t
    cross join lateral generate_series(
        t.mes_inicio::timestamp,
        t.mes_fin::timestamp,
        interval '1 month'
    ) as gs(mes_ts)
)

select distinct on (concepto, mes)
    (concepto || '-' || to_char(mes, 'YYYY-MM')) as gasto_fijo_mes_key,
    gasto_fijo_id,
    concepto,
    categoria_id,
    categoria_nombre,
    mes,
    monto,
    moneda,
    vigente_desde,
    vigente_hasta
from expandidos
order by concepto, mes, vigente_desde desc, gasto_fijo_id desc
