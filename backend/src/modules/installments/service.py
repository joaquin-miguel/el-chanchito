"""Use cases for installment purchases (`compras_cuotas`) backed by pure `domain.py` rules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy.exc import IntegrityError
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
from core.money import MoneyInput
from core.months import add_months, first_day_of_month, resolve_month_bounds
from modules.categories import service as categories_service
from modules.installments import domain, repository
from modules.installments.domain import (
    DEFAULT_CALENDAR_HORIZON_MONTHS,
    ZERO_RATE,
    FutureCalendarMonth,
    InstallmentEntry,
    InstallmentMonthSnapshot,
    InstallmentTerms,
)
from modules.installments.models import CONCEPT_MAX_LENGTH, InstallmentPurchase
from modules.payment_methods import service as payment_methods_service


@dataclass(frozen=True, slots=True)
class InstallmentView:
    """Persisted installment purchase paired with its evaluated snapshot for a reference month."""

    purchase: InstallmentPurchase
    snapshot: InstallmentMonthSnapshot


@dataclass(frozen=True, slots=True)
class InstallmentDetailView:
    """Persisted installment purchase paired with its monthly snapshot and complete schedule."""

    purchase: InstallmentPurchase
    snapshot: InstallmentMonthSnapshot
    schedule: tuple[InstallmentEntry, ...]


def _normalize_concept(raw_concept: str) -> str:
    """Trim and collapse internal whitespace for a mandatory installment concept."""
    normalized = " ".join(raw_concept.split())
    if not normalized:
        raise ValidationDomainError("Concept cannot be blank.", code="invalid_concept")
    if len(normalized) > CONCEPT_MAX_LENGTH:
        raise ValidationDomainError(
            f"Concept must be at most {CONCEPT_MAX_LENGTH} characters.",
            code="invalid_concept_length",
        )
    return normalized


def _resolve_required[T](value: T | None | UnsetType, current: T, *, field_name: str) -> T:
    """Return `current` when omitted, reject explicit `None`, or return the provided value."""
    if isinstance(value, UnsetType):
        return current
    return require_not_none(value, field_name=field_name)


def _resolve_money(
    value: MoneyInput | None | UnsetType,
    current: MoneyInput,
    *,
    field_name: str,
) -> MoneyInput:
    """Resolve a required `MoneyInput` PATCH field while preserving strict mypy inference."""
    if isinstance(value, UnsetType):
        return current
    if value is None:
        raise null_patch_error(field_name)
    return value


def _purchase_to_terms(purchase: InstallmentPurchase) -> InstallmentTerms:
    """Build validated pure `InstallmentTerms` from a persisted ORM row."""
    return domain.create_installment_terms(
        monto_total=purchase.monto_total,
        cant_cuotas=purchase.cant_cuotas,
        mes_primera_cuota=purchase.mes_primera_cuota,
        tasa_interes_pct=purchase.tasa_interes_pct,
        monto_cuota_real=purchase.monto_cuota_real,
        moneda=purchase.moneda,
    )


def _require_purchase(session: Session, *, installment_id: int) -> InstallmentPurchase:
    """Fetch an installment purchase by ID or raise `NotFoundError`."""
    purchase = repository.get_installment_purchase_by_id(
        session,
        installment_id=installment_id,
    )
    if purchase is None:
        raise NotFoundError(
            f"Installment purchase {installment_id} was not found.",
            code="installment_not_found",
        )
    return purchase


def list_installments(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
    include_all: bool = False,
) -> list[InstallmentView]:
    """List installments active in a month (default current ART month) or all purchases."""
    payment_methods_service.validate_payment_method_filter(
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )
    reference_month, _ = resolve_month_bounds(year, month)
    purchases = repository.list_installment_purchases(
        session,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
        max_first_month=None if include_all else reference_month,
    )

    views: list[InstallmentView] = []
    for purchase in purchases:
        snapshot = domain.evaluate_installment_for_month(
            _purchase_to_terms(purchase),
            reference_month=reference_month,
        )
        if include_all or snapshot.status == "active":
            views.append(InstallmentView(purchase=purchase, snapshot=snapshot))
    return views


def get_installment_detail(
    session: Session,
    *,
    installment_id: int,
    year: int | None = None,
    month: int | None = None,
) -> InstallmentDetailView:
    """Return an installment purchase with its reference-month snapshot and full schedule."""
    reference_month, _ = resolve_month_bounds(year, month)
    purchase = _require_purchase(session, installment_id=installment_id)
    terms = _purchase_to_terms(purchase)
    snapshot = domain.evaluate_installment_for_month(terms, reference_month=reference_month)
    return InstallmentDetailView(
        purchase=purchase,
        snapshot=snapshot,
        schedule=domain.build_installment_schedule(terms),
    )


def get_future_calendar(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    months: int = DEFAULT_CALENDAR_HORIZON_MONTHS,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> tuple[date, int, tuple[FutureCalendarMonth, ...]]:
    """Project monthly committed installment totals from `start_month` over `months`."""
    payment_methods_service.validate_payment_method_filter(
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )
    start_month, _ = resolve_month_bounds(year, month)
    horizon = domain.validate_calendar_horizon(months)
    purchases = repository.list_installment_purchases(
        session,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
        max_first_month=add_months(start_month, horizon - 1),
    )
    items = domain.build_future_calendar(
        [_purchase_to_terms(purchase) for purchase in purchases],
        start_month=start_month,
        months=horizon,
    )
    return start_month, horizon, items


def create_installment(
    session: Session,
    *,
    concepto: str,
    categoria_id: int,
    monto_total: MoneyInput,
    cant_cuotas: int,
    mes_primera_cuota: date,
    moneda: str = "ARS",
    tasa_interes_pct: MoneyInput = ZERO_RATE,
    monto_cuota_real: MoneyInput | None = None,
    fecha_compra: date | None = None,
    medio_pago_id: int | None = None,
) -> InstallmentView:
    """Validate financing terms and persist a new installment purchase."""
    normalized_concept = _normalize_concept(concepto)
    validated_purchase_date = (
        clock.validate_calendar_date(fecha_compra, field_name="fecha_compra")
        if fecha_compra is not None
        else None
    )
    terms = domain.create_installment_terms(
        monto_total=monto_total,
        cant_cuotas=cant_cuotas,
        mes_primera_cuota=mes_primera_cuota,
        tasa_interes_pct=tasa_interes_pct,
        monto_cuota_real=monto_cuota_real,
        moneda=moneda,
    )
    domain.resolve_financing_total(terms)
    categories_service.ensure_category_active(session, category_id=categoria_id)
    if medio_pago_id is not None:
        payment_methods_service.ensure_payment_method_active(
            session,
            payment_method_id=medio_pago_id,
        )

    try:
        purchase = repository.create_installment_purchase(
            session,
            concepto=normalized_concept,
            categoria_id=categoria_id,
            medio_pago_id=medio_pago_id,
            monto_total=terms.monto_total,
            moneda=terms.moneda,
            cant_cuotas=terms.cant_cuotas,
            mes_primera_cuota=terms.mes_primera_cuota,
            tasa_interes_pct=terms.tasa_interes_pct,
            monto_cuota_real=terms.monto_cuota_real,
            fecha_compra=validated_purchase_date,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ValidationDomainError(
            "Unable to save installment purchase due to a database constraint.",
            code="installment_constraint_error",
        ) from exc

    snapshot = domain.evaluate_installment_for_month(
        terms,
        reference_month=first_day_of_month(clock.today_art()),
    )
    return InstallmentView(purchase=purchase, snapshot=snapshot)


def update_installment(
    session: Session,
    *,
    installment_id: int,
    concepto: str | None | UnsetType = UNSET,
    categoria_id: int | None | UnsetType = UNSET,
    medio_pago_id: int | None | UnsetType = UNSET,
    monto_total: MoneyInput | None | UnsetType = UNSET,
    moneda: str | None | UnsetType = UNSET,
    cant_cuotas: int | None | UnsetType = UNSET,
    mes_primera_cuota: date | None | UnsetType = UNSET,
    tasa_interes_pct: MoneyInput | None | UnsetType = UNSET,
    monto_cuota_real: MoneyInput | None | UnsetType = UNSET,
    fecha_compra: date | None | UnsetType = UNSET,
) -> InstallmentView:
    """Partially update an existing installment purchase, allowing nullable fields to be cleared."""
    purchase = _require_purchase(session, installment_id=installment_id)

    next_concept = _normalize_concept(
        _resolve_required(concepto, purchase.concepto, field_name="concepto")
    )
    next_category_id = _resolve_required(
        categoria_id,
        purchase.categoria_id,
        field_name="categoria_id",
    )
    if next_category_id != purchase.categoria_id:
        categories_service.ensure_category_active(session, category_id=next_category_id)

    next_payment_method_id = (
        purchase.medio_pago_id if isinstance(medio_pago_id, UnsetType) else medio_pago_id
    )
    if next_payment_method_id is not None and next_payment_method_id != purchase.medio_pago_id:
        payment_methods_service.ensure_payment_method_active(
            session,
            payment_method_id=next_payment_method_id,
        )

    next_real: MoneyInput | None = (
        purchase.monto_cuota_real if isinstance(monto_cuota_real, UnsetType) else monto_cuota_real
    )
    next_purchase_date = (
        purchase.fecha_compra
        if isinstance(fecha_compra, UnsetType)
        else (
            clock.validate_calendar_date(fecha_compra, field_name="fecha_compra")
            if fecha_compra is not None
            else None
        )
    )

    terms = domain.create_installment_terms(
        monto_total=_resolve_money(monto_total, purchase.monto_total, field_name="monto_total"),
        cant_cuotas=_resolve_required(cant_cuotas, purchase.cant_cuotas, field_name="cant_cuotas"),
        mes_primera_cuota=_resolve_required(
            mes_primera_cuota,
            purchase.mes_primera_cuota,
            field_name="mes_primera_cuota",
        ),
        tasa_interes_pct=_resolve_money(
            tasa_interes_pct,
            purchase.tasa_interes_pct,
            field_name="tasa_interes_pct",
        ),
        monto_cuota_real=next_real,
        moneda=_resolve_required(moneda, purchase.moneda, field_name="moneda"),
    )
    domain.resolve_financing_total(terms)

    purchase.concepto = next_concept
    purchase.categoria_id = next_category_id
    purchase.medio_pago_id = next_payment_method_id
    purchase.monto_total = terms.monto_total
    purchase.moneda = terms.moneda
    purchase.cant_cuotas = terms.cant_cuotas
    purchase.mes_primera_cuota = terms.mes_primera_cuota
    purchase.tasa_interes_pct = terms.tasa_interes_pct
    purchase.monto_cuota_real = terms.monto_cuota_real
    purchase.fecha_compra = next_purchase_date

    try:
        repository.save_installment_purchase(session, purchase=purchase)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ValidationDomainError(
            "Unable to update installment purchase due to a database constraint.",
            code="installment_constraint_error",
        ) from exc

    snapshot = domain.evaluate_installment_for_month(
        terms,
        reference_month=first_day_of_month(clock.today_art()),
    )
    return InstallmentView(purchase=purchase, snapshot=snapshot)


def delete_installment(session: Session, *, installment_id: int) -> None:
    """Delete an installment purchase by ID."""
    purchase = _require_purchase(session, installment_id=installment_id)
    repository.delete_installment_purchase(session, purchase=purchase)
    session.commit()
