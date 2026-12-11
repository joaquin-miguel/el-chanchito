"""Use cases and domain rules for personal investments (`negocio.inversiones`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from core import clock
from core.errors import (
    UNSET,
    NotFoundError,
    UnsetType,
    ValidationDomainError,
    null_patch_error,
    require_not_none,
)
from core.money import MoneyInput, validate_positive_money, validate_positive_rate
from core.months import resolve_month_bounds
from modules.investments import repository
from modules.investments.models import (
    VALID_INVESTMENT_TYPES,
    Investment,
    InvestmentType,
)


def _validate_investment_type(raw_type: str) -> InvestmentType:
    """Ensure investment type belongs to the allowed domain set."""
    if raw_type not in VALID_INVESTMENT_TYPES:
        allowed = ", ".join(VALID_INVESTMENT_TYPES)
        raise ValidationDomainError(
            f"Investment type must be one of: {allowed}.",
            code="invalid_investment_type",
        )
    return raw_type


def derive_exchange_rate(*, monto_ars: Decimal, monto_usd: Decimal) -> Decimal:
    """Compute implied ARS/USD exchange rate using exact `Decimal` division (`NUMERIC(12, 4)`)."""
    return validate_positive_rate(monto_ars / monto_usd, field_name="cotizacion")


def list_investments(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    include_all: bool = False,
) -> list[Investment]:
    """List investments for a calendar month (default current ART month) or full history."""
    if include_all:
        return repository.list_all_investments(session)

    start_date, end_date = resolve_month_bounds(year, month)
    return repository.list_investments_by_date_range(
        session,
        start_date=start_date,
        end_date=end_date,
    )


def create_investment(
    session: Session,
    *,
    tipo: str,
    monto_ars: MoneyInput,
    monto_usd: MoneyInput,
    cotizacion: MoneyInput | None = None,
    fecha: date | None = None,
) -> Investment:
    """Create a validated investment; defaults `fecha` to today ART and derives `cotizacion`."""
    resolved_date = (
        clock.validate_calendar_date(fecha, field_name="fecha")
        if fecha is not None
        else clock.today_art()
    )
    validated_type = _validate_investment_type(tipo)
    validated_ars = validate_positive_money(monto_ars, field_name="monto_ars")
    validated_usd = validate_positive_money(monto_usd, field_name="monto_usd")
    validated_rate = (
        validate_positive_rate(cotizacion, field_name="cotizacion")
        if cotizacion is not None
        else derive_exchange_rate(monto_ars=validated_ars, monto_usd=validated_usd)
    )

    investment = repository.create_investment(
        session,
        fecha=resolved_date,
        tipo=validated_type,
        monto_ars=validated_ars,
        monto_usd=validated_usd,
        cotizacion=validated_rate,
    )
    session.commit()
    return investment


def update_investment(
    session: Session,
    *,
    investment_id: int,
    fecha: date | None | UnsetType = UNSET,
    tipo: str | None | UnsetType = UNSET,
    monto_ars: MoneyInput | None | UnsetType = UNSET,
    monto_usd: MoneyInput | None | UnsetType = UNSET,
    cotizacion: MoneyInput | None | UnsetType = UNSET,
) -> Investment:
    """Partially update an existing investment row, rejecting explicit nulls on required fields."""
    investment = repository.get_investment_by_id(session, investment_id=investment_id)
    if investment is None:
        raise NotFoundError(
            f"Investment {investment_id} was not found.",
            code="investment_not_found",
        )

    has_changes = False
    if not isinstance(fecha, UnsetType):
        investment.fecha = clock.validate_calendar_date(
            require_not_none(fecha, field_name="fecha"),
            field_name="fecha",
        )
        has_changes = True

    if not isinstance(tipo, UnsetType):
        investment.tipo = _validate_investment_type(require_not_none(tipo, field_name="tipo"))
        has_changes = True

    if not isinstance(monto_ars, UnsetType):
        if monto_ars is None:
            raise null_patch_error("monto_ars")
        investment.monto_ars = validate_positive_money(monto_ars, field_name="monto_ars")
        has_changes = True

    if not isinstance(monto_usd, UnsetType):
        if monto_usd is None:
            raise null_patch_error("monto_usd")
        investment.monto_usd = validate_positive_money(monto_usd, field_name="monto_usd")
        has_changes = True

    if not isinstance(cotizacion, UnsetType):
        if cotizacion is None:
            raise null_patch_error("cotizacion")
        investment.cotizacion = validate_positive_rate(cotizacion, field_name="cotizacion")
        has_changes = True

    if has_changes:
        repository.save_investment(session, investment=investment)
        session.commit()

    return investment


def delete_investment(session: Session, *, investment_id: int) -> None:
    """Delete an existing investment by primary key."""
    investment = repository.get_investment_by_id(session, investment_id=investment_id)
    if investment is None:
        raise NotFoundError(
            f"Investment {investment_id} was not found.",
            code="investment_not_found",
        )

    repository.delete_investment(session, investment=investment)
    session.commit()
