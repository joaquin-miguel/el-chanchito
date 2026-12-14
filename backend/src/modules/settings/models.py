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
SAVINGS_RULE_KEY = "regla_ahorro_pct"
FIXED_EXPENSES_RULE_KEY = "regla_fijos_pct"
VARIABLE_EXPENSES_RULE_KEY = "regla_variables_pct"

ALL_PREFERENCE_KEYS: tuple[str, ...] = (
    REFERENCE_DOLLAR_KEY,
    SAVINGS_RULE_KEY,
    FIXED_EXPENSES_RULE_KEY,
    VARIABLE_EXPENSES_RULE_KEY,
)

ReferenceDollarType = Literal["mep", "oficial"]
DEFAULT_REFERENCE_DOLLAR: ReferenceDollarType = "mep"
VALID_REFERENCE_DOLLARS: tuple[ReferenceDollarType, ...] = ("mep", "oficial")

MIN_RULE_PCT = 0
MAX_RULE_PCT = 100
REQUIRED_RULES_SUM_PCT = 100
DEFAULT_SAVINGS_RULE_PCT = 20
DEFAULT_FIXED_EXPENSES_RULE_PCT = 40
DEFAULT_VARIABLE_EXPENSES_RULE_PCT = 40


class Setting(Base):
    """Key-value user preference row (`negocio.configuracion`); never stores secrets."""

    __tablename__ = "configuracion"
    __table_args__ = (
        CheckConstraint("btrim(clave) <> ''", name="clave_not_blank"),
        CheckConstraint("btrim(valor) <> ''", name="valor_not_blank"),
    )

    id_configuracion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clave: Mapped[str] = mapped_column(String(SETTING_KEY_MAX_LENGTH), nullable=False, unique=True)
    valor: Mapped[str] = mapped_column(String(SETTING_VALUE_MAX_LENGTH), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_art,
        onupdate=now_art,
        server_default=func.now(),
    )
