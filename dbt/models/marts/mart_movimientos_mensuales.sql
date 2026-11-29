-- Tabla analítica unificada de todos los ingresos y egresos por mes.
-- Insumo directo para gráficos de gasto por categoría y para `mart_capacidad_ahorro`.

with ingresos as (
    select
        ('ingreso-' || ingreso_id::text)::varchar(100) as movimiento_key,
        mes,
        fecha,
        'ingreso'::varchar(20) as tipo_movimiento,
        'ingreso'::varchar(10) as direccion,
        null::varchar(50) as categoria_nombre,
        concepto,
        initcap(tipo)::varchar(50) as detalle,
        monto,
        monto as monto_con_signo,
        moneda
    from {{ ref('stg_ingresos') }}
),

gastos_fijos as (
    select
        ('gasto_fijo-' || gasto_fijo_mes_key)::varchar(100) as movimiento_key,
        mes,
        mes as fecha,
        'gasto_fijo'::varchar(20) as tipo_movimiento,
        'egreso'::varchar(10) as direccion,
        categoria_nombre,
        concepto,
        null::varchar(50) as detalle,
        monto,
        (-monto)::numeric(14, 2) as monto_con_signo,
        'ARS'::varchar(3) as moneda
    from {{ ref('int_gastos_fijos_mensuales') }}
),

gastos_variables as (
    select
        ('gasto_variable-' || gv.gasto_variable_id::text)::varchar(100) as movimiento_key,
        gv.mes,
        gv.fecha,
        'gasto_variable'::varchar(20) as tipo_movimiento,
        'egreso'::varchar(10) as direccion,
        cat.categoria_nombre,
        gv.concepto,
        null::varchar(50) as detalle,
        gv.monto,
        (-gv.monto)::numeric(14, 2) as monto_con_signo,
        'ARS'::varchar(3) as moneda
    from {{ ref('stg_gastos_variables') }} as gv
    inner join {{ ref('stg_categorias') }} as cat
        on gv.categoria_id = cat.categoria_id
),

cuotas as (
    select
        ('cuota-' || cuota_key)::varchar(100) as movimiento_key,
        mes_cuota as mes,
        mes_cuota as fecha,
        'cuota'::varchar(20) as tipo_movimiento,
        'egreso'::varchar(10) as direccion,
        categoria_nombre,
        concepto,
        etiqueta_cuota::varchar(50) as detalle,
        monto_cuota as monto,
        (-monto_cuota)::numeric(14, 2) as monto_con_signo,
        'ARS'::varchar(3) as moneda
    from {{ ref('int_cuotas_cronograma') }}
)

select * from ingresos
union all
select * from gastos_fijos
union all
select * from gastos_variables
union all
select * from cuotas
