"""SQLAlchemy ORM model for user preferences (`negocio.configuracion`)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from core.clock import now_art
from core.db import Base

SETTING_KEY_MAX_LENGTH = 60
SETTING_VALUE_MAX_LENGTH = 120

REFERENCE_DOLLAR_KEY = "dolar_referencia"
ReferenceDollarType = Literal["mep", "oficial"]
DEFAULT_REFERENCE_DOLLAR: ReferenceDollarType = "mep"
VALID_REFERENCE_DOLLARS: tuple[ReferenceDollarType, ...] = ("mep", "oficial")


class Setting(Base):
    """Key-value user preference row (`negocio.configuracion`); never stores secrets."""

    __tablename__ = "configuracion"
    __table_args__ = (
        CheckConstraint("btrim(clave) <> ''", name="clave_not_blank"),
        CheckConstraint("btrim(valor) <> ''", name="valor_not_blank"),
    )

    id_configuracion: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    clave: Mapped[str] = mapped_column(
        String(SETTING_KEY_MAX_LENGTH),
        nullable=False,
        unique=True,
    )
    valor: Mapped[str] = mapped_column(
        String(SETTING_VALUE_MAX_LENGTH),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_art,
        onupdate=now_art,
        server_default=func.now(),
    )
