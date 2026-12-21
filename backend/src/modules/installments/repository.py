"""SQLAlchemy data-access queries for `negocio.compras_cuotas`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from modules.installments.models import InstallmentCurrency, InstallmentPurchase


def list_installment_purchases(
    session: Session,
    *,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
    max_first_month: date | None = None,
) -> list[InstallmentPurchase]:
    """Return installment purchases ordered by first billing month descending, then concept."""
    stmt = select(InstallmentPurchase)
    if categoria_id is not None:
        stmt = stmt.where(InstallmentPurchase.categoria_id == categoria_id)
    if sin_medio_pago:
        stmt = stmt.where(InstallmentPurchase.medio_pago_id.is_(None))
    elif medio_pago_id is not None:
        stmt = stmt.where(InstallmentPurchase.medio_pago_id == medio_pago_id)
    if max_first_month is not None:
        stmt = stmt.where(InstallmentPurchase.mes_primera_cuota <= max_first_month)

    stmt = stmt.order_by(
        InstallmentPurchase.mes_primera_cuota.desc(),
        func.lower(InstallmentPurchase.concepto).asc(),
        InstallmentPurchase.id_cuota.desc(),
    )
    return list(session.scalars(stmt).all())


def get_installment_purchase_by_id(
    session: Session,
    *,
    installment_id: int,
) -> InstallmentPurchase | None:
    """Return an installment purchase by primary key, or `None` if absent."""
    stmt = select(InstallmentPurchase).where(InstallmentPurchase.id_cuota == installment_id)
    return session.scalar(stmt)


def create_installment_purchase(
    session: Session,
    *,
    concepto: str,
    categoria_id: int,
    monto_total: Decimal,
    moneda: InstallmentCurrency,
    cant_cuotas: int,
    mes_primera_cuota: date,
    tasa_interes_pct: Decimal,
    monto_cuota_real: Decimal | None,
    fecha_compra: date | None,
    medio_pago_id: int | None = None,
) -> InstallmentPurchase:
    """Stage a new installment purchase row and flush so PK and FK checks execute immediately."""
    purchase = InstallmentPurchase(
        concepto=concepto,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        monto_total=monto_total,
        moneda=moneda,
        cant_cuotas=cant_cuotas,
        mes_primera_cuota=mes_primera_cuota,
        tasa_interes_pct=tasa_interes_pct,
        monto_cuota_real=monto_cuota_real,
        fecha_compra=fecha_compra,
    )
    session.add(purchase)
    session.flush()
    return purchase


def save_installment_purchase(
    session: Session,
    *,
    purchase: InstallmentPurchase,
) -> InstallmentPurchase:
    """Flush pending updates on an existing installment purchase."""
    session.flush()
    return purchase


def delete_installment_purchase(
    session: Session,
    *,
    purchase: InstallmentPurchase,
) -> None:
    """Stage deletion of an installment purchase row and flush."""
    session.delete(purchase)
    session.flush()
