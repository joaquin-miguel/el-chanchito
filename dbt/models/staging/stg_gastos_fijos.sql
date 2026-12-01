-- Limpieza y tipado de gastos fijos con vigencias SCD Tipo 2.
with source as (
    select * from {{ source('negocio', 'gastos_fijos') }}
)

select
    id::bigint as gasto_fijo_id,
    trim(concepto)::varchar(200) as concepto,
    categoria_id::smallint as categoria_id,
    monto::numeric(14, 2) as monto,
    trim(moneda)::varchar(3) as moneda,
    vigente_desde::date as vigente_desde,
    vigente_hasta::date as vigente_hasta,
    (vigente_hasta is null) as sin_fecha_fin,
    creado_en
from source
