"""SQLAlchemy data-access queries for `negocio.ingresos` and `negocio.gastos_variables`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.movements.models import Income, IncomeType, MovementCurrency, VariableExpense


def list_incomes_by_date_range(
    session: Session,
    *,
    start_date: date,
    end_date: date,
) -> list[Income]:
    """Return incomes in the half-open date range `[start_date, end_date)`, newest first."""
    stmt = (
        select(Income)
        .where(Income.fecha >= start_date, Income.fecha < end_date)
        .order_by(Income.fecha.desc(), Income.id_ingreso.desc())
    )
    return list(session.scalars(stmt).all())


def get_income_by_id(session: Session, *, income_id: int) -> Income | None:
    """Return an income row by primary key, or None if absent."""
    stmt = select(Income).where(Income.id_ingreso == income_id)
    return session.scalar(stmt)


def create_income(
    session: Session,
    *,
    fecha: date,
    concepto: str,
    tipo: IncomeType,
    monto: Decimal,
    moneda: MovementCurrency,
) -> Income:
    """Stage a new income row and flush so its primary key and DB checks execute."""
    income = Income(
        fecha=fecha,
        concepto=concepto,
        tipo=tipo,
        monto=monto,
        moneda=moneda,
    )
    session.add(income)
    session.flush()
    return income


def save_income(session: Session, *, income: Income) -> Income:
    """Flush pending in-place updates on an existing income row."""
    session.flush()
    return income


def delete_income(session: Session, *, income: Income) -> None:
    """Stage deletion of an income row and flush."""
    session.delete(income)
    session.flush()


def list_variable_expenses_by_date_range(
    session: Session,
    *,
    start_date: date,
    end_date: date,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> list[VariableExpense]:
    """Return variable expenses in `[start_date, end_date)`, optionally filtered."""
    stmt = select(VariableExpense).where(
        VariableExpense.fecha >= start_date,
        VariableExpense.fecha < end_date,
    )
    if categoria_id is not None:
        stmt = stmt.where(VariableExpense.categoria_id == categoria_id)
    if sin_medio_pago:
        stmt = stmt.where(VariableExpense.medio_pago_id.is_(None))
    elif medio_pago_id is not None:
        stmt = stmt.where(VariableExpense.medio_pago_id == medio_pago_id)
    stmt = stmt.order_by(VariableExpense.fecha.desc(), VariableExpense.id_gasto_variable.desc())
    return list(session.scalars(stmt).all())


def get_variable_expense_by_id(
    session: Session,
    *,
    expense_id: int,
) -> VariableExpense | None:
    """Return a variable expense row by primary key, or None if absent."""
    stmt = select(VariableExpense).where(VariableExpense.id_gasto_variable == expense_id)
    return session.scalar(stmt)


def create_variable_expense(
    session: Session,
    *,
    fecha: date,
    concepto: str | None,
    categoria_id: int,
    monto: Decimal,
    medio_pago_id: int | None = None,
) -> VariableExpense:
    """Stage a new variable expense row and flush so PK and FK checks execute."""
    expense = VariableExpense(
        fecha=fecha,
        concepto=concepto,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        monto=monto,
    )
    session.add(expense)
    session.flush()
    return expense


def save_variable_expense(session: Session, *, expense: VariableExpense) -> VariableExpense:
    """Flush pending in-place updates on an existing variable expense row."""
    session.flush()
    return expense


def delete_variable_expense(session: Session, *, expense: VariableExpense) -> None:
    """Stage deletion of a variable expense row and flush."""
    session.delete(expense)
    session.flush()
