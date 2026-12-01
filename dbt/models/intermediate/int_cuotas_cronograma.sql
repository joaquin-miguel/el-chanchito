-- Explota cada plan de compras en cuotas en 1 fila por cuota futura.
-- Replica exactamente el motor puro de Python (`src/domain/installments.py`):
--   1. Prioridad de precio: monto_cuota_real > recargo porcentual total > sin interés.
--   2. Reparto exacto en centavos enteros asignando el resto (+0,01) a las primeras cuotas.
--   3. Cambio de año automático con `make_interval(months => nro_cuota - 1)`.

with compras as (
    select
        c.compra_cuota_id,
        c.concepto,
        c.categoria_id,
        cat.categoria_nombre,
        c.monto_total,
        c.moneda,
        c.cant_cuotas,
        c.mes_primera_cuota,
        c.tasa_interes_pct,
        c.monto_cuota_real,
        c.fecha_compra,
        case
            when c.monto_cuota_real is not null then 'monto_real_por_cuota'
            when c.tasa_interes_pct > 0 then 'recargo_porcentual'
            else 'sin_interes'
        end as modo_precio,
        case
            when c.monto_cuota_real is not null
                then (c.monto_cuota_real * c.cant_cuotas)::numeric(14, 2)
            when c.tasa_interes_pct > 0
                then round(c.monto_total * (1 + c.tasa_interes_pct / 100::numeric), 2)::numeric(14, 2)
            else c.monto_total
        end as monto_financiado
    from {{ ref('stg_compras_cuotas') }} as c
    inner join {{ ref('stg_categorias') }} as cat
        on c.categoria_id = cat.categoria_id
),

con_centavos as (
    select
        *,
        (monto_financiado * 100)::bigint as total_centavos,
        ((monto_financiado * 100)::bigint / cant_cuotas) as centavos_base,
        ((monto_financiado * 100)::bigint % cant_cuotas) as resto_centavos
    from compras
)

select
    (c.compra_cuota_id::text || '-' || gs.nro_cuota::text) as cuota_key,
    c.compra_cuota_id,
    c.concepto,
    c.categoria_id,
    c.categoria_nombre,
    gs.nro_cuota::smallint as nro_cuota,
    c.cant_cuotas,
    (gs.nro_cuota::text || '/' || c.cant_cuotas::text) as etiqueta_cuota,
    (c.mes_primera_cuota + make_interval(months => gs.nro_cuota - 1))::date as mes_cuota,
    case
        when c.monto_cuota_real is not null then c.monto_cuota_real
        else (
            (c.centavos_base + case when gs.nro_cuota <= c.resto_centavos then 1 else 0 end)::numeric
            / 100
        )::numeric(14, 2)
    end as monto_cuota,
    c.monto_total,
    c.moneda,
    c.monto_financiado,
    c.modo_precio,
    c.fecha_compra
from con_centavos as c
cross join lateral generate_series(1, c.cant_cuotas) as gs(nro_cuota)
