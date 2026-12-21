"""SQLAlchemy ORM model for payment methods and cards (`negocio.medios_pago`)."""

from __future__ import annotations

from typing import Literal

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, SmallInteger, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base

PAYMENT_METHOD_NAME_MAX_LENGTH = 60
PAYMENT_METHOD_TYPE_MAX_LENGTH = 20
LAST_DIGITS_LENGTH = 4
MIN_BILLING_DAY = 1
MAX_BILLING_DAY = 31

PaymentMethodType = Literal["credito", "debito", "efectivo", "transferencia"]
VALID_PAYMENT_METHOD_TYPES: tuple[PaymentMethodType, ...] = (
    "credito",
    "debito",
    "efectivo",
    "transferencia",
)
CARD_PAYMENT_METHOD_TYPES: tuple[PaymentMethodType, ...] = ("credito", "debito")


class PaymentMethod(Base):
    """Catalog of personal payment methods (`negocio.medios_pago`) with soft deactivation."""

    __tablename__ = "medios_pago"
    __table_args__ = (
        CheckConstraint("btrim(nombre) <> ''", name="nombre_not_blank"),
        CheckConstraint(
            "tipo IN ('credito', 'debito', 'efectivo', 'transferencia')",
            name="valid_tipo",
        ),
        CheckConstraint(
            "ultimos_digitos IS NULL OR "
            "(tipo IN ('credito', 'debito') AND ultimos_digitos ~ '^[0-9]{4}$')",
            name="valid_ultimos_digitos",
        ),
        CheckConstraint(
            f"dia_cierre IS NULL OR "
            f"(tipo = 'credito' AND dia_cierre BETWEEN {MIN_BILLING_DAY} AND {MAX_BILLING_DAY})",
            name="valid_dia_cierre",
        ),
        CheckConstraint(
            f"dia_vencimiento IS NULL OR (tipo = 'credito' AND "
            f"dia_vencimiento BETWEEN {MIN_BILLING_DAY} AND {MAX_BILLING_DAY})",
            name="valid_dia_vencimiento",
        ),
    )

    id_medio_pago: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    nombre: Mapped[str] = mapped_column(
        String(PAYMENT_METHOD_NAME_MAX_LENGTH),
        nullable=False,
    )
    tipo: Mapped[str] = mapped_column(
        String(PAYMENT_METHOD_TYPE_MAX_LENGTH),
        nullable=False,
    )
    ultimos_digitos: Mapped[str | None] = mapped_column(
        String(LAST_DIGITS_LENGTH),
        nullable=True,
        default=None,
    )
    dia_cierre: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True,
        default=None,
    )
    dia_vencimiento: Mapped[int | None] = mapped_column(
        SmallInteger,
        nullable=True,
        default=None,
    )
    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )


# Expression index enforces case-insensitive uniqueness while keeping display casing for the UI.
Index(
    "uq_medios_pago_nombre_lower",
    func.lower(PaymentMethod.nombre),
    unique=True,
)
