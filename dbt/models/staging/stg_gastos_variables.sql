-- Limpieza y tipado de gastos variables diarios.
with source as (
    select * from {{ source('negocio', 'gastos_variables') }}
)

select
    id::bigint as gasto_variable_id,
    fecha::date as fecha,
    date_trunc('month', fecha)::date as mes,
    nullif(trim(concepto), '')::varchar(200) as concepto,
    categoria_id::smallint as categoria_id,
    monto::numeric(14, 2) as monto,
    creado_en
from source
