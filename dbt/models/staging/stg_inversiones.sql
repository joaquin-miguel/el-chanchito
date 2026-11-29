-- Limpieza y tipado de inversiones (compra/venta de dólares y otros).
with source as (
    select * from {{ source('negocio', 'inversiones') }}
)

select
    id::bigint as inversion_id,
    fecha::date as fecha,
    date_trunc('month', fecha)::date as mes,
    trim(tipo)::varchar(30) as tipo,
    monto_ars::numeric(14, 2) as monto_ars,
    monto_usd::numeric(14, 2) as monto_usd,
    cotizacion::numeric(12, 4) as cotizacion,
    creado_en
from source
