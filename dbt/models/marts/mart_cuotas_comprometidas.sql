-- Calendario mensual de cuotas comprometidas (actuales, pasadas y futuras).
-- Permite proyectar cuánto dinero ya está comprometido en tarjeta cada mes.

with horizonte as (
    select
        date_trunc('month', now() at time zone 'America/Argentina/Buenos_Aires')::date as mes_actual
)

select
    c.mes_cuota as mes,
    count(*)::integer as cantidad_cuotas,
    count(distinct c.compra_cuota_id)::integer as cantidad_compras,
    sum(c.monto_cuota)::numeric(14, 2) as monto_comprometido,
    (c.mes_cuota = h.mes_actual) as es_mes_actual,
    (c.mes_cuota > h.mes_actual) as es_mes_futuro
from {{ ref('int_cuotas_cronograma') }} as c
cross join horizonte as h
group by c.mes_cuota, h.mes_actual
order by c.mes_cuota
