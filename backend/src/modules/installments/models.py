"""SQLAlchemy ORM model for installment purchases (`negocio.compras_cuotas`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.db import BUSINESS_SCHEMA, Base
from core.money import MONEY_PRECISION, MONEY_SCALE, CurrencyCode
from modules.installments.domain import (
    MAX_INSTALLMENTS,
    MIN_INSTALLMENTS,
    RATE_PRECISION,
    RATE_SCALE,
    ZERO_RATE,
)

CONCEPT_MAX_LENGTH = 120
CURRENCY_MAX_LENGTH = 3

InstallmentCurrency = CurrencyCode


class InstallmentPurchase(Base):
    """Installment purchase terms (`negocio.compras_cuotas`); schedules are computed on the fly."""

    __tablename__ = "compras_cuotas"
    __table_args__ = (
        CheckConstraint("btrim(concepto) <> ''", name="concepto_not_blank"),
        CheckConstraint("monto_total > 0", name="monto_total_positive"),
        CheckConstraint("moneda IN ('ARS', 'USD')", name="valid_moneda"),
        CheckConstraint(
            f"cant_cuotas >= {MIN_INSTALLMENTS} AND cant_cuotas <= {MAX_INSTALLMENTS}",
            name="valid_cant_cuotas",
        ),
        CheckConstraint(
            "EXTRACT(DAY FROM mes_primera_cuota) = 1",
            name="mes_primera_cuota_day_one",
        ),
        CheckConstraint("tasa_interes_pct >= 0", name="tasa_interes_non_negative"),
        CheckConstraint(
            "monto_cuota_real IS NULL OR monto_cuota_real > 0",
            name="monto_cuota_real_positive",
        ),
        Index("ix_compras_cuotas_categoria_id", "categoria_id"),
        Index("ix_compras_cuotas_medio_pago_id", "medio_pago_id"),
        Index("ix_compras_cuotas_mes_primera_cuota", "mes_primera_cuota"),
    )

    id_cuota: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    concepto: Mapped[str] = mapped_column(String(CONCEPT_MAX_LENGTH), nullable=False)
    categoria_id: Mapped[int] = mapped_column(
        Integer,
        # String FK target avoids importing `modules.categories.models` (strict modularity).
        ForeignKey(f"{BUSINESS_SCHEMA}.categorias.id_categoria", ondelete="RESTRICT"),
        nullable=False,
    )
    medio_pago_id: Mapped[int | None] = mapped_column(
        Integer,
        # String FK target avoids importing `modules.payment_methods.models` (strict modularity).
        ForeignKey(f"{BUSINESS_SCHEMA}.medios_pago.id_medio_pago", ondelete="RESTRICT"),
        nullable=True,
        default=None,
    )
    monto_total: Mapped[Decimal] = mapped_column(
        Numeric(MONEY_PRECISION, MONEY_SCALE),
        nullable=False,
    )
    moneda: Mapped[str] = mapped_column(String(CURRENCY_MAX_LENGTH), nullable=False)
    cant_cuotas: Mapped[int] = mapped_column(Integer, nullable=False)
    mes_primera_cuota: Mapped[date] = mapped_column(Date, nullable=False)
    tasa_interes_pct: Mapped[Decimal] = mapped_column(
        Numeric(RATE_PRECISION, RATE_SCALE),
        nullable=False,
        default=ZERO_RATE,
        server_default=text("0.0000"),
    )
    monto_cuota_real: Mapped[Decimal | None] = mapped_column(
        Numeric(MONEY_PRECISION, MONEY_SCALE),
        nullable=True,
        default=None,
    )
    fecha_compra: Mapped[date | None] = mapped_column(Date, nullable=True, default=None)
