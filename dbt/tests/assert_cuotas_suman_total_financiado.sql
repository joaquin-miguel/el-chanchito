-- Test singular de dbt:
-- PASA si devuelve 0 filas. FALLA si alguna compra en cuotas tiene una suma de cuotas
-- distinta de su monto financiado total o una cantidad de cuotas distinta de `cant_cuotas`.

select
    compra_cuota_id,
    cant_cuotas,
    count(*) as cuotas_generadas,
    monto_financiado,
    sum(monto_cuota) as suma_cuotas,
    (sum(monto_cuota) - monto_financiado) as diferencia
from {{ ref('int_cuotas_cronograma') }}
group by compra_cuota_id, cant_cuotas, monto_financiado
having
    sum(monto_cuota) <> monto_financiado
    or count(*) <> cant_cuotas
