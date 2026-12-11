"""SQLAlchemy data-access queries for `negocio.inversiones`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.investments.models import Investment, InvestmentType


def list_investments(
    session: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[Investment]:
    """List investments newest first, optionally constrained to `[start_date, end_date)`."""
    stmt = select(Investment)
    if start_date is not None and end_date is not None:
        stmt = stmt.where(Investment.fecha >= start_date, Investment.fecha < end_date)
    return list(
        session.scalars(
            stmt.order_by(Investment.fecha.desc(), Investment.id_inversion.desc())
        ).all()
    )


def get_investment_by_id(session: Session, *, investment_id: int) -> Investment | None:
    return session.scalar(select(Investment).where(Investment.id_inversion == investment_id))


def create_investment(
    session: Session,
    *,
    fecha: date,
    tipo: InvestmentType,
    monto_ars: Decimal,
    monto_usd: Decimal,
    cotizacion: Decimal,
) -> Investment:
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


def delete_investment(session: Session, *, investment: Investment) -> None:
    session.delete(investment)
    session.flush()
