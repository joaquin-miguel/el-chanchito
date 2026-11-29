-- Limpieza y tipado de ingresos. trim(moneda) quita espacios del tipo CHAR(3).
with source as (
    select * from {{ source('negocio', 'ingresos') }}
)

select
    id::bigint as ingreso_id,
    fecha::date as fecha,
    date_trunc('month', fecha)::date as mes,
    trim(concepto)::varchar(200) as concepto,
    trim(tipo)::varchar(20) as tipo,
    monto::numeric(14, 2) as monto,
    trim(moneda)::varchar(3) as moneda,
    creado_en
from source
