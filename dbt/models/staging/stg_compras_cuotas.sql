-- Limpieza y tipado de planes de compras en cuotas.
with source as (
    select * from {{ source('negocio', 'compras_cuotas') }}
)

select
    id::bigint as compra_cuota_id,
    trim(concepto)::varchar(200) as concepto,
    categoria_id::smallint as categoria_id,
    monto_total::numeric(14, 2) as monto_total,
    trim(moneda)::varchar(3) as moneda,
    cant_cuotas::smallint as cant_cuotas,
    mes_primera_cuota::date as mes_primera_cuota,
    tasa_interes_pct::numeric(7, 4) as tasa_interes_pct,
    monto_cuota_real::numeric(14, 2) as monto_cuota_real,
    fecha_compra::date as fecha_compra,
    creado_en
from source
