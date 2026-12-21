"""Use cases and domain rules for personal incomes and variable expenses."""

from __future__ import annotations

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
from core.money import MoneyInput, validate_currency, validate_positive_money
from core.months import resolve_month_bounds
from modules.categories import service as categories_service
from modules.movements import repository
from modules.movements.models import (
    CONCEPT_MAX_LENGTH,
    VALID_INCOME_TYPES,
    Income,
    IncomeType,
    VariableExpense,
)
from modules.payment_methods import service as payment_methods_service


def _normalize_required_concept(raw_concept: str) -> str:
    """Trim and collapse internal spaces for a mandatory movement concept."""
    normalized = " ".join(raw_concept.split())
    if not normalized:
        raise ValidationDomainError(
            "Concept cannot be blank.",
            code="invalid_concept",
        )
    if len(normalized) > CONCEPT_MAX_LENGTH:
        raise ValidationDomainError(
            f"Concept must be at most {CONCEPT_MAX_LENGTH} characters.",
            code="invalid_concept_length",
        )
    return normalized


def _normalize_optional_concept(raw_concept: str | None) -> str | None:
    """Normalize an optional concept, converting whitespace-only strings to `None`."""
    if raw_concept is None:
        return None
    normalized = " ".join(raw_concept.split())
    if not normalized:
        return None
    if len(normalized) > CONCEPT_MAX_LENGTH:
        raise ValidationDomainError(
            f"Concept must be at most {CONCEPT_MAX_LENGTH} characters.",
            code="invalid_concept_length",
        )
    return normalized


def _validate_income_type(raw_type: str) -> IncomeType:
    """Ensure income type belongs to the allowed domain set."""
    if raw_type not in VALID_INCOME_TYPES:
        allowed = ", ".join(VALID_INCOME_TYPES)
        raise ValidationDomainError(
            f"Income type must be one of: {allowed}.",
            code="invalid_income_type",
        )
    return raw_type


def list_incomes(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
) -> list[Income]:
    """List incomes for the given calendar month (defaults to the current ART month)."""
    start_date, end_date = resolve_month_bounds(year, month)
    return repository.list_incomes_by_date_range(
        session,
        start_date=start_date,
        end_date=end_date,
    )


def create_income(
    session: Session,
    *,
    concepto: str,
    tipo: str,
    monto: MoneyInput,
    moneda: str = "ARS",
    fecha: date | None = None,
) -> Income:
    """Create a validated income movement; defaults `fecha` to today in Argentina time."""
    resolved_date = (
        clock.validate_calendar_date(fecha, field_name="fecha")
        if fecha is not None
        else clock.today_art()
    )
    normalized_concept = _normalize_required_concept(concepto)
    validated_type = _validate_income_type(tipo)
    validated_amount = validate_positive_money(monto)
    validated_currency = validate_currency(moneda)

    income = repository.create_income(
        session,
        fecha=resolved_date,
        concepto=normalized_concept,
        tipo=validated_type,
        monto=validated_amount,
        moneda=validated_currency,
    )
    session.commit()
    return income


def update_income(
    session: Session,
    *,
    income_id: int,
    fecha: date | None | UnsetType = UNSET,
    concepto: str | None | UnsetType = UNSET,
    tipo: str | None | UnsetType = UNSET,
    monto: MoneyInput | None | UnsetType = UNSET,
    moneda: str | None | UnsetType = UNSET,
) -> Income:
    """Partially update an existing income row, rejecting explicit nulls on required fields."""
    income = repository.get_income_by_id(session, income_id=income_id)
    if income is None:
        raise NotFoundError(f"Income {income_id} was not found.", code="income_not_found")

    has_changes = False
    if not isinstance(fecha, UnsetType):
        income.fecha = clock.validate_calendar_date(
            require_not_none(fecha, field_name="fecha"),
            field_name="fecha",
        )
        has_changes = True

    if not isinstance(concepto, UnsetType):
        income.concepto = _normalize_required_concept(
            require_not_none(concepto, field_name="concepto")
        )
        has_changes = True

    if not isinstance(tipo, UnsetType):
        income.tipo = _validate_income_type(require_not_none(tipo, field_name="tipo"))
        has_changes = True

    if not isinstance(monto, UnsetType):
        if monto is None:
            raise null_patch_error("monto")
        income.monto = validate_positive_money(monto)
        has_changes = True

    if not isinstance(moneda, UnsetType):
        income.moneda = validate_currency(require_not_none(moneda, field_name="moneda"))
        has_changes = True

    if has_changes:
        repository.save_income(session, income=income)
        session.commit()

    return income


def delete_income(session: Session, *, income_id: int) -> None:
    """Delete an existing income movement by ID."""
    income = repository.get_income_by_id(session, income_id=income_id)
    if income is None:
        raise NotFoundError(f"Income {income_id} was not found.", code="income_not_found")

    repository.delete_income(session, income=income)
    session.commit()


def list_variable_expenses(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> list[VariableExpense]:
    """List variable expenses for a month (default current ART month), optionally filtered."""
    payment_methods_service.validate_payment_method_filter(
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )
    start_date, end_date = resolve_month_bounds(year, month)
    return repository.list_variable_expenses_by_date_range(
        session,
        start_date=start_date,
        end_date=end_date,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )


def create_variable_expense(
    session: Session,
    *,
    categoria_id: int,
    monto: MoneyInput,
    fecha: date | None = None,
    concepto: str | None = None,
    medio_pago_id: int | None = None,
) -> VariableExpense:
    """Create a validated variable expense; defaults `fecha` to today in Argentina time."""
    validated_amount = validate_positive_money(monto)
    normalized_concept = _normalize_optional_concept(concepto)
    resolved_date = (
        clock.validate_calendar_date(fecha, field_name="fecha")
        if fecha is not None
        else clock.today_art()
    )

    # Cross-module active checks strictly through each module's public `service`.
    categories_service.ensure_category_active(session, category_id=categoria_id)
    if medio_pago_id is not None:
        payment_methods_service.ensure_payment_method_active(
            session,
            payment_method_id=medio_pago_id,
        )

    try:
        expense = repository.create_variable_expense(
            session,
            fecha=resolved_date,
            concepto=normalized_concept,
            categoria_id=categoria_id,
            monto=validated_amount,
            medio_pago_id=medio_pago_id,
        )
        session.commit()
    except IntegrityError as exc:
        # Defensive guard against concurrent reference changes or unexpected DB constraint failure.
        session.rollback()
        raise ValidationDomainError(
            "Unable to save variable expense due to a database constraint.",
            code="variable_expense_constraint_error",
        ) from exc

    return expense


def update_variable_expense(
    session: Session,
    *,
    expense_id: int,
    fecha: date | None | UnsetType = UNSET,
    concepto: str | None | UnsetType = UNSET,
    categoria_id: int | None | UnsetType = UNSET,
    medio_pago_id: int | None | UnsetType = UNSET,
    monto: MoneyInput | None | UnsetType = UNSET,
) -> VariableExpense:
    """Partially update a variable expense; explicit `None` clears nullable fields."""
    expense = repository.get_variable_expense_by_id(session, expense_id=expense_id)
    if expense is None:
        raise NotFoundError(
            f"Variable expense {expense_id} was not found.",
            code="variable_expense_not_found",
        )

    has_changes = False
    if not isinstance(fecha, UnsetType):
        expense.fecha = clock.validate_calendar_date(
            require_not_none(fecha, field_name="fecha"),
            field_name="fecha",
        )
        has_changes = True

    if not isinstance(concepto, UnsetType):
        expense.concepto = _normalize_optional_concept(concepto)
        has_changes = True

    if not isinstance(categoria_id, UnsetType):
        resolved_category_id = require_not_none(categoria_id, field_name="categoria_id")
        if resolved_category_id != expense.categoria_id:
            categories_service.ensure_category_active(session, category_id=resolved_category_id)
        expense.categoria_id = resolved_category_id
        has_changes = True

    if not isinstance(medio_pago_id, UnsetType):
        if medio_pago_id is not None and medio_pago_id != expense.medio_pago_id:
            payment_methods_service.ensure_payment_method_active(
                session,
                payment_method_id=medio_pago_id,
            )
        expense.medio_pago_id = medio_pago_id
        has_changes = True

    if not isinstance(monto, UnsetType):
        if monto is None:
            raise null_patch_error("monto")
        expense.monto = validate_positive_money(monto)
        has_changes = True

    if has_changes:
        try:
            repository.save_variable_expense(session, expense=expense)
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise ValidationDomainError(
                "Unable to update variable expense due to a database constraint.",
                code="variable_expense_constraint_error",
            ) from exc

    return expense


def delete_variable_expense(session: Session, *, expense_id: int) -> None:
    """Delete an existing variable expense by ID."""
    expense = repository.get_variable_expense_by_id(session, expense_id=expense_id)
    if expense is None:
        raise NotFoundError(
            f"Variable expense {expense_id} was not found.",
            code="variable_expense_not_found",
        )

    repository.delete_variable_expense(session, expense=expense)
    session.commit()
