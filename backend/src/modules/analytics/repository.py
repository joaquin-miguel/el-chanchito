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
class PaymentMethodExpenseRow:
    """Pure financial monthly expense totals for one `medio_pago_id` (or `None` if unassigned)."""

    medio_pago_id: int | None
    gastos_variables_ars: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    cantidad_variables: int
    cantidad_fijos: int
    cantidad_cuotas: int


@dataclass(frozen=True, slots=True)
class PaymentMethodCommitmentRow:
    """Pure financial monthly fixed + installment commitments for one `(mes, medio_pago_id)`."""

    mes: date
    cotizacion_usd: Decimal | None
    has_commitment: bool
    medio_pago_id: int | None
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    cantidad_fijos: int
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
            gf.medio_pago_id,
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
        -- Incomes are uncategorized; omit them when scoping cashflow to a single expense category.
        SELECT
            date_trunc('month', i.fecha)::date AS mes,
            COALESCE(SUM(i.monto) FILTER (WHERE i.moneda = 'ARS'), 0) AS ingresos_ars,
            COALESCE(SUM(i.monto) FILTER (WHERE i.moneda = 'USD'), 0) AS ingresos_usd
        FROM negocio.ingresos AS i
        WHERE CAST(:categoria_id AS integer) IS NULL
          AND i.fecha >= :start_month
          AND i.fecha < :next_after_end
        GROUP BY 1
    ),
    {_EFFECTIVE_FIXED_EXPENSES_CTE},
    fijos_mes AS (
        -- Filter after SCD2 deduplication so a category change never resurrects a superseded row.
        SELECT
            fe.mes,
            COALESCE(SUM(fe.monto) FILTER (WHERE fe.moneda = 'ARS'), 0) AS gastos_fijos_ars,
            COALESCE(SUM(fe.monto) FILTER (WHERE fe.moneda = 'USD'), 0) AS gastos_fijos_usd
        FROM fijos_efectivos AS fe
        WHERE CAST(:categoria_id AS integer) IS NULL
           OR fe.categoria_id = CAST(:categoria_id AS integer)
        GROUP BY fe.mes
    ),
    variables_mes AS (
        SELECT
            date_trunc('month', gv.fecha)::date AS mes,
            COALESCE(SUM(gv.monto), 0) AS gastos_variables_ars
        FROM negocio.gastos_variables AS gv
        WHERE gv.fecha >= :start_month
          AND gv.fecha < :next_after_end
          AND (
              CAST(:categoria_id AS integer) IS NULL
              OR gv.categoria_id = CAST(:categoria_id AS integer)
          )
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
          AND (
              CAST(:categoria_id AS integer) IS NULL
              OR vc.categoria_id = CAST(:categoria_id AS integer)
          )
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

# Pure financial aggregation over expense tables; catalog hydration stays in `payment_methods`.
_EXPENSES_BY_PAYMENT_METHOD_SQL = text(
    f"""
    WITH meses AS (
        SELECT CAST(:month_start AS date) AS mes
    ),
    {_EFFECTIVE_FIXED_EXPENSES_CTE}
    SELECT
        u.medio_pago_id,
        COALESCE(SUM(u.gastos_variables_ars), 0)::numeric(14, 2) AS gastos_variables_ars,
        COALESCE(SUM(u.gastos_fijos_ars), 0)::numeric(14, 2) AS gastos_fijos_ars,
        COALESCE(SUM(u.gastos_fijos_usd), 0)::numeric(14, 2) AS gastos_fijos_usd,
        COALESCE(SUM(u.cuotas_ars), 0)::numeric(14, 2) AS cuotas_ars,
        COALESCE(SUM(u.cuotas_usd), 0)::numeric(14, 2) AS cuotas_usd,
        COALESCE(SUM(u.cantidad_variables), 0)::integer AS cantidad_variables,
        COALESCE(SUM(u.cantidad_fijos), 0)::integer AS cantidad_fijos,
        COALESCE(SUM(u.cantidad_cuotas), 0)::integer AS cantidad_cuotas
    FROM (
        SELECT
            gv.medio_pago_id,
            gv.monto AS gastos_variables_ars,
            0::numeric AS gastos_fijos_ars,
            0::numeric AS gastos_fijos_usd,
            0::numeric AS cuotas_ars,
            0::numeric AS cuotas_usd,
            1 AS cantidad_variables,
            0 AS cantidad_fijos,
            0 AS cantidad_cuotas
        FROM negocio.gastos_variables AS gv
        WHERE gv.fecha >= :month_start
          AND gv.fecha < :next_month_start
        UNION ALL
        SELECT
            fe.medio_pago_id,
            0::numeric,
            CASE WHEN fe.moneda = 'ARS' THEN fe.monto ELSE 0::numeric END,
            CASE WHEN fe.moneda = 'USD' THEN fe.monto ELSE 0::numeric END,
            0::numeric,
            0::numeric,
            0,
            1,
            0
        FROM fijos_efectivos AS fe
        UNION ALL
        SELECT
            vc.medio_pago_id,
            0::numeric,
            0::numeric,
            0::numeric,
            CASE WHEN vc.moneda = 'ARS' THEN vc.monto ELSE 0::numeric END,
            CASE WHEN vc.moneda = 'USD' THEN vc.monto ELSE 0::numeric END,
            0,
            0,
            1
        FROM negocio.v_cuotas_mensuales AS vc
        WHERE vc.mes = :month_start
    ) AS u
    GROUP BY u.medio_pago_id
    ORDER BY u.medio_pago_id ASC NULLS LAST
    """
)

_COMMITMENTS_BY_PAYMENT_METHOD_SQL = text(
    f"""
    WITH {_MONTHS_CTE},
    {_EFFECTIVE_FIXED_EXPENSES_CTE},
    commitments AS (
        SELECT
            u.mes,
            u.medio_pago_id,
            COALESCE(SUM(u.gastos_fijos_ars), 0) AS gastos_fijos_ars,
            COALESCE(SUM(u.gastos_fijos_usd), 0) AS gastos_fijos_usd,
            COALESCE(SUM(u.cuotas_ars), 0) AS cuotas_ars,
            COALESCE(SUM(u.cuotas_usd), 0) AS cuotas_usd,
            COALESCE(SUM(u.cantidad_fijos), 0)::integer AS cantidad_fijos,
            COALESCE(SUM(u.cantidad_cuotas), 0)::integer AS cantidad_cuotas
        FROM (
            -- Filter after SCD2 deduplication so switching payment methods never resurrects
            -- a superseded version for the same month.
            SELECT
                fe.mes,
                fe.medio_pago_id,
                CASE WHEN fe.moneda = 'ARS' THEN fe.monto ELSE 0::numeric END AS gastos_fijos_ars,
                CASE WHEN fe.moneda = 'USD' THEN fe.monto ELSE 0::numeric END AS gastos_fijos_usd,
                0::numeric AS cuotas_ars,
                0::numeric AS cuotas_usd,
                1 AS cantidad_fijos,
                0 AS cantidad_cuotas
            FROM fijos_efectivos AS fe
            WHERE (
                (CAST(:sin_medio_pago AS boolean) AND fe.medio_pago_id IS NULL)
                OR (
                    NOT CAST(:sin_medio_pago AS boolean)
                    AND (
                        CAST(:medio_pago_id AS integer) IS NULL
                        OR fe.medio_pago_id = CAST(:medio_pago_id AS integer)
                    )
                )
            )
            UNION ALL
            SELECT
                vc.mes,
                vc.medio_pago_id,
                0::numeric,
                0::numeric,
                CASE WHEN vc.moneda = 'ARS' THEN vc.monto ELSE 0::numeric END,
                CASE WHEN vc.moneda = 'USD' THEN vc.monto ELSE 0::numeric END,
                0,
                1
            FROM negocio.v_cuotas_mensuales AS vc
            WHERE vc.mes >= :start_month
              AND vc.mes <= :end_month
              AND (
                  (CAST(:sin_medio_pago AS boolean) AND vc.medio_pago_id IS NULL)
                  OR (
                      NOT CAST(:sin_medio_pago AS boolean)
                      AND (
                          CAST(:medio_pago_id AS integer) IS NULL
                          OR vc.medio_pago_id = CAST(:medio_pago_id AS integer)
                      )
                  )
              )
        ) AS u
        GROUP BY u.mes, u.medio_pago_id
    )
    SELECT
        m.mes,
        cot.venta AS cotizacion_usd,
        (c.mes IS NOT NULL) AS has_commitment,
        c.medio_pago_id,
        COALESCE(c.gastos_fijos_ars, 0)::numeric(14, 2) AS gastos_fijos_ars,
        COALESCE(c.gastos_fijos_usd, 0)::numeric(14, 2) AS gastos_fijos_usd,
        COALESCE(c.cuotas_ars, 0)::numeric(14, 2) AS cuotas_ars,
        COALESCE(c.cuotas_usd, 0)::numeric(14, 2) AS cuotas_usd,
        COALESCE(c.cantidad_fijos, 0)::integer AS cantidad_fijos,
        COALESCE(c.cantidad_cuotas, 0)::integer AS cantidad_cuotas
    FROM meses AS m
    LEFT JOIN commitments AS c ON c.mes = m.mes
    {_SAME_MONTH_CLOSING_RATE_LATERAL}
    ORDER BY m.mes ASC, c.medio_pago_id ASC NULLS LAST
    """
)


def fetch_monthly_flows(
    session: Session,
    *,
    start_month: date,
    end_month: date,
    rate_type: DollarRateType,
    categoria_id: int | None = None,
) -> list[MonthlyFlowRow]:
    """Fetch contiguous monthly flows and strictly same-month closing USD rates."""
    rows = session.execute(
        _MONTHLY_FLOWS_SQL,
        {
            "start_month": start_month,
            "end_month": end_month,
            "next_after_end": add_months(end_month, 1),
            "rate_type": rate_type,
            "categoria_id": categoria_id,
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


def fetch_expenses_by_payment_method(
    session: Session,
    *,
    month_start: date,
) -> list[PaymentMethodExpenseRow]:
    """Fetch single-month expense totals grouped by `medio_pago_id` (including `None`)."""
    rows = session.execute(
        _EXPENSES_BY_PAYMENT_METHOD_SQL,
        {
            "month_start": month_start,
            "next_month_start": add_months(month_start, 1),
        },
    ).mappings()

    return [
        PaymentMethodExpenseRow(
            medio_pago_id=(int(row["medio_pago_id"]) if row["medio_pago_id"] is not None else None),
            gastos_variables_ars=to_money(row["gastos_variables_ars"]),
            gastos_fijos_ars=to_money(row["gastos_fijos_ars"]),
            gastos_fijos_usd=to_money(row["gastos_fijos_usd"]),
            cuotas_ars=to_money(row["cuotas_ars"]),
            cuotas_usd=to_money(row["cuotas_usd"]),
            cantidad_variables=int(row["cantidad_variables"]),
            cantidad_fijos=int(row["cantidad_fijos"]),
            cantidad_cuotas=int(row["cantidad_cuotas"]),
        )
        for row in rows
    ]


def fetch_commitments_by_payment_method(
    session: Session,
    *,
    start_month: date,
    end_month: date,
    rate_type: DollarRateType,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> list[PaymentMethodCommitmentRow]:
    """Fetch contiguous monthly fixed + installment commitments grouped by `medio_pago_id`."""
    rows = session.execute(
        _COMMITMENTS_BY_PAYMENT_METHOD_SQL,
        {
            "start_month": start_month,
            "end_month": end_month,
            "rate_type": rate_type,
            "medio_pago_id": medio_pago_id,
            "sin_medio_pago": sin_medio_pago,
        },
    ).mappings()

    return [
        PaymentMethodCommitmentRow(
            mes=row["mes"],
            cotizacion_usd=row["cotizacion_usd"],
            has_commitment=bool(row["has_commitment"]),
            medio_pago_id=(int(row["medio_pago_id"]) if row["medio_pago_id"] is not None else None),
            gastos_fijos_ars=to_money(row["gastos_fijos_ars"]),
            gastos_fijos_usd=to_money(row["gastos_fijos_usd"]),
            cuotas_ars=to_money(row["cuotas_ars"]),
            cuotas_usd=to_money(row["cuotas_usd"]),
            cantidad_fijos=int(row["cantidad_fijos"]),
            cantidad_cuotas=int(row["cantidad_cuotas"]),
        )
        for row in rows
    ]
