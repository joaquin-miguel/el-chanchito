-- Vista 1:1 sobre el catálogo operativo de categorías.
with source as (
    select * from {{ source('negocio', 'categorias') }}
)

select
    id::smallint as categoria_id,
    trim(nombre)::varchar(50) as categoria_nombre,
    creado_en
from source
