"""Read-only PostgreSQL analytics queries backed by `negocio.v_cuotas_mensuales` and CTEs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from core.money import DollarRateType, to_money
from core.months import add_months


@dataclass(frozen=True, slots=True)
class MonthlyFlowRow:
    """Raw monthly cashflow aggregates and optional same-month closing USD `venta` rate."""

    mes: date
    ingresos_ars: Decimal
    ingresos_usd: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    gastos_variables_ars: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    cotizacion_usd: Decimal | None


@dataclass(frozen=True, slots=True)
class CategoryExpenseRow:
    """Category expense totals across a month range, with per-month USD valuation."""

    categoria_id: int
    categoria_nombre: str
    gastos_variables_ars: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_ars_eq: Decimal | None


@dataclass(frozen=True, slots=True)
class CommittedInstallmentRow:
    """Raw monthly committed installment totals from `negocio.v_cuotas_mensuales`."""

    mes: date
    total_ars: Decimal
    total_usd: Decimal
    cantidad_cuotas: int


# Shared CTE fragments avoid duplicating calendar generation, SCD2 deduplication, and FX lookups.
_MONTHS_CTE = """
    meses AS (
        SELECT gs::date AS mes
        FROM generate_series(
            CAST(:start_month AS date),
            CAST(:end_month AS date),
            INTERVAL '1 month'
        ) AS gs
    )
"""

# Must stay in parity with `modules/fixed_expenses/repository.py` intra-month SCD2 deduplication.
_EFFECTIVE_FIXED_EXPENSES_CTE = """
    fijos_efectivos AS (
        SELECT DISTINCT ON (m.mes, lower(gf.concepto))
            m.mes,
            gf.categoria_id,
            gf.moneda,
            gf.monto
        FROM meses AS m
        JOIN negocio.gastos_fijos AS gf
          ON gf.vigente_desde < (m.mes + INTERVAL '1 month')::date
         AND (gf.vigente_hasta IS NULL OR gf.vigente_hasta >= m.mes)
        ORDER BY m.mes, lower(gf.concepto), gf.vigente_desde DESC, gf.id_gasto_fijo DESC
    )
"""

# Strictly same-month closing snapshot (`>= m.mes AND < next_month`) so past months never
# silently inherit stale snapshots from earlier months.
_SAME_MONTH_CLOSING_RATE_LATERAL = """
    LEFT JOIN LATERAL (
        SELECT c.venta
        FROM negocio.cotizaciones AS c
        WHERE c.moneda = 'USD'
          AND c.tipo = :rate_type
          AND c.fecha >= m.mes
          AND c.fecha < (m.mes + INTERVAL '1 month')::date
        ORDER BY c.fecha DESC
        LIMIT 1
    ) AS cot ON TRUE
"""

_MONTHLY_FLOWS_SQL = text(
    f"""
    WITH {_MONTHS_CTE},
    ingresos_mes AS (
        SELECT
            date_trunc('month', i.fecha)::date AS mes,
            COALESCE(SUM(i.monto) FILTER (WHERE i.moneda = 'ARS'), 0) AS ingresos_ars,
            COALESCE(SUM(i.monto) FILTER (WHERE i.moneda = 'USD'), 0) AS ingresos_usd
        FROM negocio.ingresos AS i
        WHERE i.fecha >= :start_month
          AND i.fecha < :next_after_end
        GROUP BY 1
    ),
    {_EFFECTIVE_FIXED_EXPENSES_CTE},
    fijos_mes AS (
        SELECT
            fe.mes,
            COALESCE(SUM(fe.monto) FILTER (WHERE fe.moneda = 'ARS'), 0) AS gastos_fijos_ars,
            COALESCE(SUM(fe.monto) FILTER (WHERE fe.moneda = 'USD'), 0) AS gastos_fijos_usd
        FROM fijos_efectivos AS fe
        GROUP BY fe.mes
    ),
    variables_mes AS (
        SELECT
            date_trunc('month', gv.fecha)::date AS mes,
            COALESCE(SUM(gv.monto), 0) AS gastos_variables_ars
        FROM negocio.gastos_variables AS gv
        WHERE gv.fecha >= :start_month
          AND gv.fecha < :next_after_end
        GROUP BY 1
    ),
    cuotas_mes AS (
        SELECT
            vc.mes,
            COALESCE(SUM(vc.monto) FILTER (WHERE vc.moneda = 'ARS'), 0) AS cuotas_ars,
            COALESCE(SUM(vc.monto) FILTER (WHERE vc.moneda = 'USD'), 0) AS cuotas_usd
        FROM negocio.v_cuotas_mensuales AS vc
        WHERE vc.mes >= :start_month
          AND vc.mes <= :end_month
        GROUP BY vc.mes
    )
    SELECT
        m.mes,
        COALESCE(im.ingresos_ars, 0)::numeric(14, 2) AS ingresos_ars,
        COALESCE(im.ingresos_usd, 0)::numeric(14, 2) AS ingresos_usd,
        COALESCE(fm.gastos_fijos_ars, 0)::numeric(14, 2) AS gastos_fijos_ars,
        COALESCE(fm.gastos_fijos_usd, 0)::numeric(14, 2) AS gastos_fijos_usd,
        COALESCE(vm.gastos_variables_ars, 0)::numeric(14, 2) AS gastos_variables_ars,
        COALESCE(cm.cuotas_ars, 0)::numeric(14, 2) AS cuotas_ars,
        COALESCE(cm.cuotas_usd, 0)::numeric(14, 2) AS cuotas_usd,
        cot.venta AS cotizacion_usd
    FROM meses AS m
    LEFT JOIN ingresos_mes AS im ON im.mes = m.mes
    LEFT JOIN fijos_mes AS fm ON fm.mes = m.mes
    LEFT JOIN variables_mes AS vm ON vm.mes = m.mes
    LEFT JOIN cuotas_mes AS cm ON cm.mes = m.mes
    {_SAME_MONTH_CLOSING_RATE_LATERAL}
    ORDER BY m.mes ASC
    """
)

_CATEGORY_EXPENSES_SQL = text(
    f"""
    WITH {_MONTHS_CTE},
    tasas_mes AS (
        SELECT
            m.mes,
            CASE
                WHEN m.mes >= CAST(:current_month AS date)
                    THEN CAST(:live_rate AS numeric(12, 4))
                ELSE cot.venta
            END AS rate
        FROM meses AS m
        {_SAME_MONTH_CLOSING_RATE_LATERAL}
    ),
    variables_cat AS (
        SELECT
            gv.categoria_id,
            COALESCE(SUM(gv.monto), 0) AS gastos_variables_ars
        FROM negocio.gastos_variables AS gv
        WHERE gv.fecha >= :start_month
          AND gv.fecha < :next_after_end
        GROUP BY gv.categoria_id
    ),
    {_EFFECTIVE_FIXED_EXPENSES_CTE},
    fijos_mes_cat AS (
        SELECT
            fe.mes,
            fe.categoria_id,
            COALESCE(SUM(fe.monto) FILTER (WHERE fe.moneda = 'ARS'), 0) AS fijos_ars,
            COALESCE(SUM(fe.monto) FILTER (WHERE fe.moneda = 'USD'), 0) AS fijos_usd
        FROM fijos_efectivos AS fe
        GROUP BY fe.mes, fe.categoria_id
    ),
    cuotas_mes_cat AS (
        SELECT
            vc.mes,
            vc.categoria_id,
            COALESCE(SUM(vc.monto) FILTER (WHERE vc.moneda = 'ARS'), 0) AS cuotas_ars,
            COALESCE(SUM(vc.monto) FILTER (WHERE vc.moneda = 'USD'), 0) AS cuotas_usd
        FROM negocio.v_cuotas_mensuales AS vc
        WHERE vc.mes >= :start_month
          AND vc.mes <= :end_month
        GROUP BY vc.mes, vc.categoria_id
    ),
    recurrentes_mes_cat AS (
        SELECT
            COALESCE(f.mes, c.mes) AS mes,
            COALESCE(f.categoria_id, c.categoria_id) AS categoria_id,
            COALESCE(f.fijos_ars, 0) AS fijos_ars,
            COALESCE(f.fijos_usd, 0) AS fijos_usd,
            COALESCE(c.cuotas_ars, 0) AS cuotas_ars,
            COALESCE(c.cuotas_usd, 0) AS cuotas_usd
        FROM fijos_mes_cat AS f
        FULL OUTER JOIN cuotas_mes_cat AS c
          ON c.mes = f.mes AND c.categoria_id = f.categoria_id
    ),
    recurrentes_cat AS (
        -- Value each month's USD expenses at that month's own rate; flag missing rates honestly.
        SELECT
            r.categoria_id,
            COALESCE(SUM(r.fijos_ars), 0) AS gastos_fijos_ars,
            COALESCE(SUM(r.fijos_usd), 0) AS gastos_fijos_usd,
            COALESCE(SUM(r.cuotas_ars), 0) AS cuotas_ars,
            COALESCE(SUM(r.cuotas_usd), 0) AS cuotas_usd,
            COALESCE(
                SUM(
                    CASE
                        WHEN (r.fijos_usd + r.cuotas_usd) > 0 AND t.rate IS NOT NULL
                            THEN ROUND((r.fijos_usd + r.cuotas_usd) * t.rate, 2)
                        ELSE 0::numeric
                    END
                ),
                0
            ) AS usd_ars_eq,
            BOOL_OR((r.fijos_usd + r.cuotas_usd) > 0 AND t.rate IS NULL) AS has_unvalued_usd
        FROM recurrentes_mes_cat AS r
        JOIN tasas_mes AS t ON t.mes = r.mes
        GROUP BY r.categoria_id
    )
    SELECT
        cat.id_categoria AS categoria_id,
        cat.nombre AS categoria_nombre,
        COALESCE(vc.gastos_variables_ars, 0)::numeric(14, 2) AS gastos_variables_ars,
        COALESCE(rc.gastos_fijos_ars, 0)::numeric(14, 2) AS gastos_fijos_ars,
        COALESCE(rc.gastos_fijos_usd, 0)::numeric(14, 2) AS gastos_fijos_usd,
        COALESCE(rc.cuotas_ars, 0)::numeric(14, 2) AS cuotas_ars,
        COALESCE(rc.cuotas_usd, 0)::numeric(14, 2) AS cuotas_usd,
        CASE
            WHEN COALESCE(rc.has_unvalued_usd, FALSE) THEN NULL
            ELSE (
                COALESCE(vc.gastos_variables_ars, 0)
                + COALESCE(rc.gastos_fijos_ars, 0)
                + COALESCE(rc.cuotas_ars, 0)
                + COALESCE(rc.usd_ars_eq, 0)
            )::numeric(14, 2)
        END AS total_ars_eq
    FROM negocio.categorias AS cat
    LEFT JOIN variables_cat AS vc ON vc.categoria_id = cat.id_categoria
    LEFT JOIN recurrentes_cat AS rc ON rc.categoria_id = cat.id_categoria
    WHERE COALESCE(vc.gastos_variables_ars, 0) > 0
       OR COALESCE(rc.gastos_fijos_ars, 0) > 0
       OR COALESCE(rc.gastos_fijos_usd, 0) > 0
       OR COALESCE(rc.cuotas_ars, 0) > 0
       OR COALESCE(rc.cuotas_usd, 0) > 0
    ORDER BY cat.nombre ASC
    """
)

_COMMITTED_INSTALLMENTS_BASE_SQL = f"""
    WITH {_MONTHS_CTE},
    cuotas_mes AS (
        SELECT
            vc.mes,
            COALESCE(SUM(vc.monto) FILTER (WHERE vc.moneda = 'ARS'), 0) AS total_ars,
            COALESCE(SUM(vc.monto) FILTER (WHERE vc.moneda = 'USD'), 0) AS total_usd,
            COUNT(*)::integer AS cantidad_cuotas
        FROM negocio.v_cuotas_mensuales AS vc
        WHERE vc.mes >= :start_month
          AND vc.mes <= :end_month
          {{category_filter}}
        GROUP BY vc.mes
    )
    SELECT
        m.mes,
        COALESCE(cm.total_ars, 0)::numeric(14, 2) AS total_ars,
        COALESCE(cm.total_usd, 0)::numeric(14, 2) AS total_usd,
        COALESCE(cm.cantidad_cuotas, 0)::integer AS cantidad_cuotas
    FROM meses AS m
    LEFT JOIN cuotas_mes AS cm ON cm.mes = m.mes
    ORDER BY m.mes ASC
"""

_COMMITTED_INSTALLMENTS_ALL_SQL = text(_COMMITTED_INSTALLMENTS_BASE_SQL.format(category_filter=""))
_COMMITTED_INSTALLMENTS_BY_CATEGORY_SQL = text(
    _COMMITTED_INSTALLMENTS_BASE_SQL.format(category_filter="AND vc.categoria_id = :categoria_id")
)

_MONTH_CLOSING_RATE_SQL = text(
    """
    SELECT c.venta
    FROM negocio.cotizaciones AS c
    WHERE c.moneda = 'USD'
      AND c.tipo = :rate_type
      AND c.fecha >= :month_start
      AND c.fecha < :next_month_start
    ORDER BY c.fecha DESC
    LIMIT 1
    """
)


def fetch_monthly_flows(
    session: Session,
    *,
    start_month: date,
    end_month: date,
    rate_type: DollarRateType,
) -> list[MonthlyFlowRow]:
    """Fetch contiguous monthly flows and strictly same-month closing USD rates."""
    rows = session.execute(
        _MONTHLY_FLOWS_SQL,
        {
            "start_month": start_month,
            "end_month": end_month,
            "next_after_end": add_months(end_month, 1),
            "rate_type": rate_type,
        },
    ).mappings()

    return [
        MonthlyFlowRow(
            mes=row["mes"],
            ingresos_ars=to_money(row["ingresos_ars"]),
            ingresos_usd=to_money(row["ingresos_usd"]),
            gastos_fijos_ars=to_money(row["gastos_fijos_ars"]),
            gastos_fijos_usd=to_money(row["gastos_fijos_usd"]),
            gastos_variables_ars=to_money(row["gastos_variables_ars"]),
            cuotas_ars=to_money(row["cuotas_ars"]),
            cuotas_usd=to_money(row["cuotas_usd"]),
            cotizacion_usd=row["cotizacion_usd"],
        )
        for row in rows
    ]


def fetch_category_expenses(
    session: Session,
    *,
    start_month: date,
    end_month: date,
    current_month: date,
    rate_type: DollarRateType,
    live_rate: Decimal | None,
) -> list[CategoryExpenseRow]:
    """Fetch non-zero category totals with honest per-month USD valuation."""
    rows = session.execute(
        _CATEGORY_EXPENSES_SQL,
        {
            "start_month": start_month,
            "end_month": end_month,
            "next_after_end": add_months(end_month, 1),
            "current_month": current_month,
            "rate_type": rate_type,
            "live_rate": live_rate,
        },
    ).mappings()

    return [
        CategoryExpenseRow(
            categoria_id=int(row["categoria_id"]),
            categoria_nombre=str(row["categoria_nombre"]),
            gastos_variables_ars=to_money(row["gastos_variables_ars"]),
            gastos_fijos_ars=to_money(row["gastos_fijos_ars"]),
            gastos_fijos_usd=to_money(row["gastos_fijos_usd"]),
            cuotas_ars=to_money(row["cuotas_ars"]),
            cuotas_usd=to_money(row["cuotas_usd"]),
            total_ars_eq=to_money(row["total_ars_eq"]) if row["total_ars_eq"] is not None else None,
        )
        for row in rows
    ]


def fetch_committed_installments(
    session: Session,
    *,
    start_month: date,
    end_month: date,
    categoria_id: int | None = None,
) -> list[CommittedInstallmentRow]:
    """Fetch contiguous monthly installment commitments from `negocio.v_cuotas_mensuales`."""
    stmt = (
        _COMMITTED_INSTALLMENTS_BY_CATEGORY_SQL
        if categoria_id is not None
        else _COMMITTED_INSTALLMENTS_ALL_SQL
    )
    params: dict[str, object] = {"start_month": start_month, "end_month": end_month}
    if categoria_id is not None:
        params["categoria_id"] = categoria_id

    rows = session.execute(stmt, params).mappings()
    return [
        CommittedInstallmentRow(
            mes=row["mes"],
            total_ars=to_money(row["total_ars"]),
            total_usd=to_money(row["total_usd"]),
            cantidad_cuotas=int(row["cantidad_cuotas"]),
        )
        for row in rows
    ]


def fetch_month_closing_rate(
    session: Session,
    *,
    month_start: date,
    rate_type: DollarRateType,
) -> Decimal | None:
    """Return the latest USD `venta` snapshot strictly inside `month_start`'s calendar month."""
    rate: Decimal | None = session.execute(
        _MONTH_CLOSING_RATE_SQL,
        {
            "month_start": month_start,
            "next_month_start": add_months(month_start, 1),
            "rate_type": rate_type,
        },
    ).scalar_one_or_none()
    return rate
