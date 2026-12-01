"""Read-only repository over dbt mart tables in the ``analytics`` schema.

The application role ``chanchito_app`` only holds ``SELECT`` privileges on ``analytics``;
tables are built and tested by dbt under ``chanchito_dbt``.
"""

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from psycopg.errors import InsufficientPrivilege, UndefinedTable
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from core.exceptions import AnalyticsNotReadyError
from domain.money import CENT
from domain.schemas import (
    CategoryExpenseRow,
    CommittedInstallmentRow,
    MonthlyExpenseHistoryRow,
    SavingsEvolutionRow,
)


def _run_mart_query[T](session: Session, query_fn: Callable[[], T]) -> T:
    try:
        return query_fn()
    except ProgrammingError as error:
        if isinstance(error.orig, (UndefinedTable, InsufficientPrivilege)):
            session.rollback()
            raise AnalyticsNotReadyError(
                "Los marts analíticos todavía no están generados. "
                "Corré `uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt`."
            ) from error
        raise


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def list_savings_evolution(
    session: Session,
    *,
    year: int | None = None,
) -> list[SavingsEvolutionRow]:
    """Read monthly savings evolution from ``analytics.mart_capacidad_ahorro``."""
    where_clause = "WHERE EXTRACT(YEAR FROM mes)::int = :year" if year is not None else ""
    params: dict[str, object] = {"year": year} if year is not None else {}
    statement = text(
        f"""
        SELECT
            mes,
            ingresos_ars,
            ingresos_usd,
            gastos_fijos,
            gastos_fijos_usd,
            gastos_variables,
            gastos_cuotas,
            gastos_cuotas_usd,
            gastos_comprometidos,
            egresos_totales,
            capacidad_ahorro_ars,
            tasa_ahorro_pct
        FROM analytics.mart_capacidad_ahorro
        {where_clause}
        ORDER BY mes
        """  # noqa: S608 - static clause, value is bound via :year
    )
    rows = _run_mart_query(session, lambda: session.execute(statement, params).all())
    return [
        SavingsEvolutionRow(
            month=row.mes,
            income_ars=_money(row.ingresos_ars),
            income_usd=_money(row.ingresos_usd),
            fixed_expenses=_money(row.gastos_fijos),
            fixed_expenses_usd=_money(row.gastos_fijos_usd),
            variable_expenses=_money(row.gastos_variables),
            installments=_money(row.gastos_cuotas),
            installments_usd=_money(row.gastos_cuotas_usd),
            committed_expenses=_money(row.gastos_comprometidos),
            total_expenses=_money(row.egresos_totales),
            savings_ars=_money(row.capacidad_ahorro_ars),
            savings_rate_pct=row.tasa_ahorro_pct,
        )
        for row in rows
    ]


def list_expenses_by_category(
    session: Session,
    *,
    year: int | None = None,
    month: date | None = None,
) -> list[CategoryExpenseRow]:
    """Aggregate ARS expenses by category from ``analytics.mart_movimientos_mensuales``."""
    clauses = ["direccion = 'egreso'", "moneda = 'ARS'", "categoria_nombre IS NOT NULL"]
    params: dict[str, object] = {}
    if year is not None:
        clauses.append("EXTRACT(YEAR FROM mes)::int = :year")
        params["year"] = year
    if month is not None:
        clauses.append("mes = :month")
        params["month"] = month
    where_sql = " AND ".join(clauses)
    statement = text(
        f"""
        SELECT
            categoria_nombre,
            SUM(monto)::numeric(14, 2) AS total_monto
        FROM analytics.mart_movimientos_mensuales
        WHERE {where_sql}
        GROUP BY categoria_nombre
        ORDER BY total_monto DESC, categoria_nombre ASC
        """  # noqa: S608 - static clauses, values are bound via :year / :month
    )
    rows = _run_mart_query(session, lambda: session.execute(statement, params).all())
    return [
        CategoryExpenseRow(
            category=row.categoria_nombre,
            total_amount=_money(row.total_monto),
        )
        for row in rows
    ]


def list_committed_installments(session: Session) -> list[CommittedInstallmentRow]:
    """Read the monthly committed installments schedule from ``analytics``."""
    statement = text(
        """
        SELECT
            mes,
            cantidad_cuotas,
            cantidad_compras,
            monto_comprometido,
            monto_comprometido_usd,
            es_mes_actual,
            es_mes_futuro
        FROM analytics.mart_cuotas_comprometidas
        ORDER BY mes
        """
    )
    rows = _run_mart_query(session, lambda: session.execute(statement).all())
    return [
        CommittedInstallmentRow(
            month=row.mes,
            installment_count=row.cantidad_cuotas,
            purchase_count=row.cantidad_compras,
            committed_amount=_money(row.monto_comprometido),
            committed_amount_usd=_money(row.monto_comprometido_usd),
            is_current_month=row.es_mes_actual,
            is_future_month=row.es_mes_futuro,
        )
        for row in rows
    ]


def list_monthly_expenses_history(
    session: Session,
    *,
    year: int | None = None,
    include_excel: bool = True,
) -> list[MonthlyExpenseHistoryRow]:
    """Read unified monthly total expenses from ``analytics.mart_gasto_mensual_historico``."""
    clauses: list[str] = []
    params: dict[str, object] = {}
    if year is not None:
        clauses.append("EXTRACT(YEAR FROM mes)::int = :year")
        params["year"] = year
    if not include_excel:
        clauses.append("fuente = 'app'")
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    statement = text(
        f"""
        SELECT
            mes,
            gasto_total,
            fuente,
            promedio_movil_3m,
            variacion_mom_pct
        FROM analytics.mart_gasto_mensual_historico
        {where_sql}
        ORDER BY mes
        """  # noqa: S608 - static clauses, value bound via :year
    )
    rows = _run_mart_query(session, lambda: session.execute(statement, params).all())
    return [
        MonthlyExpenseHistoryRow(
            month=row.mes,
            total_expense=_money(row.gasto_total),
            source=row.fuente,
            moving_avg_3m=_money(row.promedio_movil_3m),
            mom_change_pct=row.variacion_mom_pct,
        )
        for row in rows
    ]
