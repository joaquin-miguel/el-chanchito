"""SQLAlchemy data-access queries for `negocio.medios_pago`."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from modules.payment_methods.models import PaymentMethod, PaymentMethodType


def list_payment_methods(
    session: Session,
    *,
    include_inactive: bool = True,
) -> list[PaymentMethod]:
    """Return payment methods ordered by primary key (preserving creation order)."""
    stmt = select(PaymentMethod)
    if not include_inactive:
        stmt = stmt.where(PaymentMethod.activo.is_(True))
    stmt = stmt.order_by(PaymentMethod.id_medio_pago.asc())
    return list(session.scalars(stmt).all())


def get_payment_method_by_id(
    session: Session,
    *,
    payment_method_id: int,
    for_update: bool = False,
) -> PaymentMethod | None:
    """Return a payment method by primary key, optionally acquiring a `FOR UPDATE` row lock."""
    stmt = select(PaymentMethod).where(PaymentMethod.id_medio_pago == payment_method_id)
    if for_update:
        stmt = stmt.with_for_update()
    return session.scalar(stmt)


def get_payment_method_by_name(session: Session, *, nombre: str) -> PaymentMethod | None:
    """Look up a payment method case-insensitively by its normalized name."""
    stmt = select(PaymentMethod).where(func.lower(PaymentMethod.nombre) == nombre.lower())
    return session.scalar(stmt)


def create_payment_method(
    session: Session,
    *,
    nombre: str,
    tipo: PaymentMethodType,
    ultimos_digitos: str | None,
    dia_cierre: int | None,
    dia_vencimiento: int | None,
) -> PaymentMethod:
    """Stage a new active payment method row and flush so PK and DB constraints apply."""
    payment_method = PaymentMethod(
        nombre=nombre,
        tipo=tipo,
        ultimos_digitos=ultimos_digitos,
        dia_cierre=dia_cierre,
        dia_vencimiento=dia_vencimiento,
        activo=True,
    )
    session.add(payment_method)
    session.flush()
    return payment_method


def save_payment_method(
    session: Session,
    *,
    payment_method: PaymentMethod,
) -> PaymentMethod:
    """Flush in-place updates on an existing payment method row so DB checks run before commit."""
    session.add(payment_method)
    session.flush()
    return payment_method
