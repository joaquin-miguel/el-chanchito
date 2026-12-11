"""SQLAlchemy data-access queries for `negocio.inversiones`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.investments.models import Investment, InvestmentType


def list_investments_by_date_range(
    session: Session,
    *,
    start_date: date,
    end_date: date,
) -> list[Investment]:
    """Return investments in the half-open date range `[start_date, end_date)`, newest first."""
    stmt = (
        select(Investment)
        .where(Investment.fecha >= start_date, Investment.fecha < end_date)
        .order_by(Investment.fecha.desc(), Investment.id_inversion.desc())
    )
    return list(session.scalars(stmt).all())


def list_all_investments(session: Session) -> list[Investment]:
    """Return all investments ordered newest first."""
    stmt = select(Investment).order_by(Investment.fecha.desc(), Investment.id_inversion.desc())
    return list(session.scalars(stmt).all())


def get_investment_by_id(session: Session, *, investment_id: int) -> Investment | None:
    """Return an investment row by primary key, or None if absent."""
    stmt = select(Investment).where(Investment.id_inversion == investment_id)
    return session.scalar(stmt)


def create_investment(
    session: Session,
    *,
    fecha: date,
    tipo: InvestmentType,
    monto_ars: Decimal,
    monto_usd: Decimal,
    cotizacion: Decimal,
) -> Investment:
    """Stage a new investment row and flush so PK and DB check constraints execute."""
    investment = Investment(
        fecha=fecha,
        tipo=tipo,
        monto_ars=monto_ars,
        monto_usd=monto_usd,
        cotizacion=cotizacion,
    )
    session.add(investment)
    session.flush()
    return investment


def save_investment(session: Session, *, investment: Investment) -> Investment:
    """Flush pending in-place updates on an existing investment row."""
    session.flush()
    return investment


def delete_investment(session: Session, *, investment: Investment) -> None:
    """Stage deletion of an investment row and flush."""
    session.delete(investment)
    session.flush()
