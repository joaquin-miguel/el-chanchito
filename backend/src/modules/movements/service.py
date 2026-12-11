"""Use cases and domain rules for personal incomes and variable expenses."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core import clock
from core.errors import NotFoundError, ValidationDomainError
from core.money import MoneyInput, ensure_positive_money
from core.months import month_bounds
from modules.categories import service as categories_service
from modules.movements import repository
from modules.movements.models import (
    CONCEPT_MAX_LENGTH,
    MAX_MONEY_AMOUNT,
    MAX_MOVEMENT_YEAR,
    MIN_MOVEMENT_YEAR,
    VALID_CURRENCIES,
    VALID_INCOME_TYPES,
    Income,
    IncomeType,
    MovementCurrency,
    VariableExpense,
)


class _UnsetType:
    """Sentinel distinguishing omitted PATCH fields from explicit `None` values."""


UNSET = _UnsetType()


def _null_patch_error(field_name: str) -> ValidationDomainError:
    """Build a uniform domain error when a PATCH explicitly passes `null` on a required field."""
    return ValidationDomainError(
        f"Field '{field_name}' cannot be null.",
        code="invalid_patch_field",
    )


def _require_not_none[T](value: T | None, *, field_name: str) -> T:
    """Reject explicit `None` on non-nullable PATCH fields with a uniform domain error."""
    if value is None:
        raise _null_patch_error(field_name)
    return value


def _validate_movement_date(raw_date: date) -> date:
    """Require a pure calendar `date` (not `datetime`) aligned with supported query year bounds."""
    if isinstance(raw_date, datetime):
        raise ValidationDomainError(
            "Movement date must be a calendar date (YYYY-MM-DD), not a datetime.",
            code="invalid_date",
        )
    if raw_date.year < MIN_MOVEMENT_YEAR or raw_date.year > MAX_MOVEMENT_YEAR:
        raise ValidationDomainError(
            f"Movement year must be between {MIN_MOVEMENT_YEAR} and {MAX_MOVEMENT_YEAR}.",
            code="invalid_date_range",
        )
    return raw_date


def _validate_positive_amount(raw_amount: MoneyInput) -> Decimal:
    """Parse and validate a strictly positive `NUMERIC(14, 2)` monetary amount."""
    try:
        amount = ensure_positive_money(raw_amount, field_name="monto")
    except (TypeError, ValueError) as exc:
        raise ValidationDomainError(str(exc), code="invalid_amount") from exc

    if amount > MAX_MONEY_AMOUNT:
        raise ValidationDomainError(
            f"Amount cannot exceed {MAX_MONEY_AMOUNT}.",
            code="amount_exceeds_limit",
        )
    return amount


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


def _validate_currency(raw_currency: str) -> MovementCurrency:
    """Ensure movement currency is ARS or USD."""
    if raw_currency not in VALID_CURRENCIES:
        allowed = ", ".join(VALID_CURRENCIES)
        raise ValidationDomainError(
            f"Currency must be one of: {allowed}.",
            code="invalid_currency",
        )
    return raw_currency


def _resolve_month_bounds(year: int | None, month: int | None) -> tuple[date, date]:
    """Resolve optional `(year, month)` query filters into half-open month bounds."""
    if year is None and month is None:
        today = clock.today_art()
        return month_bounds(today.year, today.month)

    if year is None or month is None:
        raise ValidationDomainError(
            "Both 'year' and 'month' must be provided together.",
            code="incomplete_month_filter",
        )

    if year < MIN_MOVEMENT_YEAR or year > MAX_MOVEMENT_YEAR:
        raise ValidationDomainError(
            f"Filter year must be between {MIN_MOVEMENT_YEAR} and {MAX_MOVEMENT_YEAR}.",
            code="invalid_month_filter",
        )

    try:
        return month_bounds(year, month)
    except ValueError as exc:
        raise ValidationDomainError(
            f"Invalid year/month filter: {year}-{month}.",
            code="invalid_month_filter",
        ) from exc


def list_incomes(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
) -> list[Income]:
    """List incomes for the given calendar month (defaults to the current ART month)."""
    start_date, end_date = _resolve_month_bounds(year, month)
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
    resolved_date = _validate_movement_date(fecha) if fecha is not None else clock.today_art()
    normalized_concept = _normalize_required_concept(concepto)
    validated_type = _validate_income_type(tipo)
    validated_amount = _validate_positive_amount(monto)
    validated_currency = _validate_currency(moneda)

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
    fecha: date | None | _UnsetType = UNSET,
    concepto: str | None | _UnsetType = UNSET,
    tipo: str | None | _UnsetType = UNSET,
    monto: MoneyInput | None | _UnsetType = UNSET,
    moneda: str | None | _UnsetType = UNSET,
) -> Income:
    """Partially update an existing income row, rejecting explicit nulls on required fields."""
    income = repository.get_income_by_id(session, income_id=income_id)
    if income is None:
        raise NotFoundError(f"Income {income_id} was not found.", code="income_not_found")

    has_changes = False
    if not isinstance(fecha, _UnsetType):
        income.fecha = _validate_movement_date(_require_not_none(fecha, field_name="fecha"))
        has_changes = True

    if not isinstance(concepto, _UnsetType):
        income.concepto = _normalize_required_concept(
            _require_not_none(concepto, field_name="concepto")
        )
        has_changes = True

    if not isinstance(tipo, _UnsetType):
        income.tipo = _validate_income_type(_require_not_none(tipo, field_name="tipo"))
        has_changes = True

    if not isinstance(monto, _UnsetType):
        if monto is None:
            raise _null_patch_error("monto")
        income.monto = _validate_positive_amount(monto)
        has_changes = True

    if not isinstance(moneda, _UnsetType):
        income.moneda = _validate_currency(_require_not_none(moneda, field_name="moneda"))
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
) -> list[VariableExpense]:
    """List variable expenses for a month (default current ART month), optionally by category."""
    start_date, end_date = _resolve_month_bounds(year, month)
    return repository.list_variable_expenses_by_date_range(
        session,
        start_date=start_date,
        end_date=end_date,
        categoria_id=categoria_id,
    )


def create_variable_expense(
    session: Session,
    *,
    categoria_id: int,
    monto: MoneyInput,
    fecha: date | None = None,
    concepto: str | None = None,
) -> VariableExpense:
    """Create a validated variable expense; defaults `fecha` to today in Argentina time."""
    validated_amount = _validate_positive_amount(monto)
    normalized_concept = _normalize_optional_concept(concepto)
    resolved_date = _validate_movement_date(fecha) if fecha is not None else clock.today_art()

    # Cross-module existence check strictly through `categories.service`.
    categories_service.ensure_category_exists(session, category_id=categoria_id)

    try:
        expense = repository.create_variable_expense(
            session,
            fecha=resolved_date,
            concepto=normalized_concept,
            categoria_id=categoria_id,
            monto=validated_amount,
        )
        session.commit()
    except IntegrityError as exc:
        # Defensive guard against concurrent category removal or unexpected DB constraint failure.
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
    fecha: date | None | _UnsetType = UNSET,
    concepto: str | None | _UnsetType = UNSET,
    categoria_id: int | None | _UnsetType = UNSET,
    monto: MoneyInput | None | _UnsetType = UNSET,
) -> VariableExpense:
    """Partially update a variable expense; explicit `concepto=None` clears the optional concept."""
    expense = repository.get_variable_expense_by_id(session, expense_id=expense_id)
    if expense is None:
        raise NotFoundError(
            f"Variable expense {expense_id} was not found.",
            code="variable_expense_not_found",
        )

    has_changes = False
    if not isinstance(fecha, _UnsetType):
        expense.fecha = _validate_movement_date(_require_not_none(fecha, field_name="fecha"))
        has_changes = True

    if not isinstance(concepto, _UnsetType):
        expense.concepto = _normalize_optional_concept(concepto)
        has_changes = True

    if not isinstance(categoria_id, _UnsetType):
        resolved_category_id = _require_not_none(categoria_id, field_name="categoria_id")
        categories_service.ensure_category_exists(session, category_id=resolved_category_id)
        expense.categoria_id = resolved_category_id
        has_changes = True

    if not isinstance(monto, _UnsetType):
        if monto is None:
            raise _null_patch_error("monto")
        expense.monto = _validate_positive_amount(monto)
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
