"""Use cases and SCD2 non-overlapping domain rules for fixed expenses (`gastos_fijos`)."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core import clock
from core.errors import (
    UNSET,
    ConflictError,
    NotFoundError,
    UnsetType,
    ValidationDomainError,
    null_patch_error,
    require_not_none,
)
from core.money import MoneyInput, validate_currency, validate_positive_money
from core.months import resolve_month_bounds
from modules.categories import service as categories_service
from modules.fixed_expenses import repository
from modules.fixed_expenses.models import (
    CONCEPT_MAX_LENGTH,
    OVERLAP_CONSTRAINT_NAME,
    FixedExpense,
)
from modules.payment_methods import service as payment_methods_service

PG_EXCLUSION_VIOLATION_SQLSTATE = "23P01"
ONE_DAY = timedelta(days=1)


def _validate_vigencia_bounds(*, vigente_desde: date, vigente_hasta: date | None) -> None:
    """Ensure inclusive end date is never earlier than start date."""
    if vigente_hasta is not None and vigente_hasta < vigente_desde:
        raise ValidationDomainError(
            "End date 'vigente_hasta' cannot be earlier than 'vigente_desde'.",
            code="invalid_vigencia_range",
        )


def _ranges_overlap(
    start_a: date,
    end_a: date | None,
    start_b: date,
    end_b: date | None,
) -> bool:
    """Return True if two inclusive/right-unbounded date ranges overlap on at least one day."""
    a_starts_before_b_ends = end_b is None or start_a <= end_b
    b_starts_before_a_ends = end_a is None or start_b <= end_a
    return a_starts_before_b_ends and b_starts_before_a_ends


def _normalize_concept(raw_concept: str) -> str:
    """Trim and collapse internal whitespace for a mandatory fixed expense concept."""
    normalized = " ".join(raw_concept.split())
    if not normalized:
        raise ValidationDomainError("Concept cannot be blank.", code="invalid_concept")
    if len(normalized) > CONCEPT_MAX_LENGTH:
        raise ValidationDomainError(
            f"Concept must be at most {CONCEPT_MAX_LENGTH} characters.",
            code="invalid_concept_length",
        )
    return normalized


def _build_overlap_error(concepto: str) -> ConflictError:
    """Create a uniform 409 domain error when a concept has overlapping effective dates."""
    return ConflictError(
        f"Fixed expense '{concepto}' already has an overlapping effective date range.",
        code="fixed_expense_overlap",
    )


def _is_overlap_integrity_error(exc: IntegrityError) -> bool:
    """Detect PostgreSQL `23P01` exclusion-constraint violations raised by `EXCLUDE USING gist`."""
    orig = exc.orig
    if orig is None:
        return False

    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if sqlstate == PG_EXCLUSION_VIOLATION_SQLSTATE:
        return True

    diag = getattr(orig, "diag", None)
    return getattr(diag, "constraint_name", None) == OVERLAP_CONSTRAINT_NAME


def list_fixed_expenses(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
    include_history: bool = False,
) -> list[FixedExpense]:
    """List fixed expenses active in a month (default current ART month) or full SCD2 history."""
    payment_methods_service.validate_payment_method_filter(
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )
    if include_history:
        if year is not None or month is not None:
            raise ValidationDomainError(
                "Parameters 'year' and 'month' cannot be combined with 'include_history=true'.",
                code="invalid_history_filter",
            )
        return repository.list_all_fixed_expenses(
            session,
            categoria_id=categoria_id,
            medio_pago_id=medio_pago_id,
            sin_medio_pago=sin_medio_pago,
        )

    month_start, next_month_start = resolve_month_bounds(year, month)
    return repository.list_effective_fixed_expenses_for_month(
        session,
        month_start=month_start,
        next_month_start=next_month_start,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )


def create_fixed_expense(
    session: Session,
    *,
    concepto: str,
    categoria_id: int,
    monto: MoneyInput,
    moneda: str = "ARS",
    vigente_desde: date | None = None,
    vigente_hasta: date | None = None,
    medio_pago_id: int | None = None,
) -> FixedExpense:
    """Create a new fixed expense version while rejecting overlapping effective ranges."""
    normalized_concept = _normalize_concept(concepto)
    validated_amount = validate_positive_money(monto)
    validated_currency = validate_currency(moneda)
    resolved_start = (
        clock.validate_calendar_date(vigente_desde, field_name="vigente_desde")
        if vigente_desde is not None
        else clock.today_art()
    )
    resolved_end = (
        clock.validate_calendar_date(vigente_hasta, field_name="vigente_hasta")
        if vigente_hasta is not None
        else None
    )
    _validate_vigencia_bounds(vigente_desde=resolved_start, vigente_hasta=resolved_end)

    # Cross-module active checks strictly through each module's public `service`.
    categories_service.ensure_category_active(session, category_id=categoria_id)
    if medio_pago_id is not None:
        payment_methods_service.ensure_payment_method_active(
            session,
            payment_method_id=medio_pago_id,
        )

    if repository.has_overlapping_fixed_expense(
        session,
        concepto=normalized_concept,
        vigente_desde=resolved_start,
        vigente_hasta=resolved_end,
    ):
        raise _build_overlap_error(normalized_concept)

    try:
        fixed_expense = repository.create_fixed_expense(
            session,
            concepto=normalized_concept,
            categoria_id=categoria_id,
            medio_pago_id=medio_pago_id,
            monto=validated_amount,
            moneda=validated_currency,
            vigente_desde=resolved_start,
            vigente_hasta=resolved_end,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _is_overlap_integrity_error(exc):
            raise _build_overlap_error(normalized_concept) from exc
        raise ValidationDomainError(
            "Unable to save fixed expense due to a database constraint.",
            code="fixed_expense_constraint_error",
        ) from exc

    return fixed_expense


def update_fixed_expense_amount(
    session: Session,
    *,
    fixed_expense_id: int,
    monto: MoneyInput,
    vigente_desde: date | None = None,
    moneda: str | None = None,
    categoria_id: int | None = None,
    medio_pago_id: int | None | UnsetType = UNSET,
) -> tuple[FixedExpense, FixedExpense]:
    """Atomically close an active fixed expense at `vigente_desde - 1 day` and open a new version.

    Preserves full historical pricing for prior periods while relying on `FOR UPDATE`, flush order,
    and PostgreSQL's `EXCLUDE USING gist` constraint to guarantee zero overlap.
    """
    validated_amount = validate_positive_money(monto)
    resolved_start = (
        clock.validate_calendar_date(vigente_desde, field_name="vigente_desde")
        if vigente_desde is not None
        else clock.today_art()
    )
    validated_currency = validate_currency(moneda) if moneda is not None else None

    current = repository.get_fixed_expense_by_id(
        session,
        fixed_expense_id=fixed_expense_id,
        for_update=True,
    )
    if current is None:
        raise NotFoundError(
            f"Fixed expense {fixed_expense_id} was not found.",
            code="fixed_expense_not_found",
        )

    if categoria_id is not None and categoria_id != current.categoria_id:
        categories_service.ensure_category_active(session, category_id=categoria_id)

    resolved_payment_method_id = (
        current.medio_pago_id if isinstance(medio_pago_id, UnsetType) else medio_pago_id
    )
    if (
        resolved_payment_method_id is not None
        and resolved_payment_method_id != current.medio_pago_id
    ):
        payment_methods_service.ensure_payment_method_active(
            session,
            payment_method_id=resolved_payment_method_id,
        )

    if current.vigente_hasta is not None:
        raise ConflictError(
            "Only an active fixed expense (without an end date) can be updated with a new version.",
            code="fixed_expense_already_closed",
        )

    if resolved_start <= current.vigente_desde:
        raise ValidationDomainError(
            f"New effective date ({resolved_start.isoformat()}) must be strictly after the "
            f"current start date ({current.vigente_desde.isoformat()}). "
            "Edit the existing record directly to correct a same-day entry.",
            code="invalid_version_start_date",
        )

    resolved_currency = validated_currency or validate_currency(current.moneda)
    resolved_category_id = categoria_id if categoria_id is not None else current.categoria_id

    if (
        validated_amount == current.monto
        and resolved_currency == current.moneda
        and resolved_category_id == current.categoria_id
        and resolved_payment_method_id == current.medio_pago_id
    ):
        raise ValidationDomainError(
            "New version must change the amount, currency, category, or payment method.",
            code="unchanged_fixed_expense_version",
        )

    if repository.has_overlapping_fixed_expense(
        session,
        concepto=current.concepto,
        vigente_desde=resolved_start,
        vigente_hasta=None,
        exclude_id=current.id_gasto_fijo,
    ):
        raise _build_overlap_error(current.concepto)

    previous_end_date = resolved_start - ONE_DAY

    try:
        # Flush the closing UPDATE before INSERT so `EXCLUDE USING gist` sees non-overlapping dates.
        current.vigente_hasta = previous_end_date
        repository.save_fixed_expense(session, fixed_expense=current)

        new_version = repository.create_fixed_expense(
            session,
            concepto=current.concepto,
            categoria_id=resolved_category_id,
            medio_pago_id=resolved_payment_method_id,
            monto=validated_amount,
            moneda=resolved_currency,
            vigente_desde=resolved_start,
            vigente_hasta=None,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _is_overlap_integrity_error(exc):
            raise _build_overlap_error(current.concepto) from exc
        raise ValidationDomainError(
            "Unable to create new fixed expense version due to a database constraint.",
            code="fixed_expense_constraint_error",
        ) from exc

    return current, new_version


def update_fixed_expense(
    session: Session,
    *,
    fixed_expense_id: int,
    concepto: str | None | UnsetType = UNSET,
    categoria_id: int | None | UnsetType = UNSET,
    medio_pago_id: int | None | UnsetType = UNSET,
    monto: MoneyInput | None | UnsetType = UNSET,
    moneda: str | None | UnsetType = UNSET,
    vigente_desde: date | None | UnsetType = UNSET,
    vigente_hasta: date | None | UnsetType = UNSET,
) -> FixedExpense:
    """Partially update a fixed expense version; renaming `concepto` propagates across its series.

    Keeping all SCD2 versions of a concept renamed atomically prevents orphaning historical rows
    when fixing a typo in the natural concept key.
    """
    fixed_expense = repository.get_fixed_expense_by_id(
        session,
        fixed_expense_id=fixed_expense_id,
        for_update=True,
    )
    if fixed_expense is None:
        raise NotFoundError(
            f"Fixed expense {fixed_expense_id} was not found.",
            code="fixed_expense_not_found",
        )

    next_concept = (
        _normalize_concept(require_not_none(concepto, field_name="concepto"))
        if not isinstance(concepto, UnsetType)
        else fixed_expense.concepto
    )
    next_category_id = (
        require_not_none(categoria_id, field_name="categoria_id")
        if not isinstance(categoria_id, UnsetType)
        else fixed_expense.categoria_id
    )
    if next_category_id != fixed_expense.categoria_id:
        categories_service.ensure_category_active(session, category_id=next_category_id)

    next_payment_method_id = (
        fixed_expense.medio_pago_id if isinstance(medio_pago_id, UnsetType) else medio_pago_id
    )
    if next_payment_method_id is not None and next_payment_method_id != fixed_expense.medio_pago_id:
        payment_methods_service.ensure_payment_method_active(
            session,
            payment_method_id=next_payment_method_id,
        )

    if not isinstance(monto, UnsetType):
        if monto is None:
            raise null_patch_error("monto")
        next_amount = validate_positive_money(monto)
    else:
        next_amount = fixed_expense.monto

    next_currency = (
        validate_currency(require_not_none(moneda, field_name="moneda"))
        if not isinstance(moneda, UnsetType)
        else fixed_expense.moneda
    )
    next_start = (
        clock.validate_calendar_date(
            require_not_none(vigente_desde, field_name="vigente_desde"),
            field_name="vigente_desde",
        )
        if not isinstance(vigente_desde, UnsetType)
        else fixed_expense.vigente_desde
    )
    if not isinstance(vigente_hasta, UnsetType):
        next_end = (
            clock.validate_calendar_date(vigente_hasta, field_name="vigente_hasta")
            if vigente_hasta is not None
            else None
        )
    else:
        next_end = fixed_expense.vigente_hasta

    concept_changed = next_concept != fixed_expense.concepto
    concept_key_changed = next_concept.lower() != fixed_expense.concepto.lower()
    range_changed = (
        next_start != fixed_expense.vigente_desde or next_end != fixed_expense.vigente_hasta
    )
    has_changes = (
        concept_changed
        or range_changed
        or next_category_id != fixed_expense.categoria_id
        or next_payment_method_id != fixed_expense.medio_pago_id
        or next_amount != fixed_expense.monto
        or next_currency != fixed_expense.moneda
    )
    if not has_changes:
        return fixed_expense

    _validate_vigencia_bounds(vigente_desde=next_start, vigente_hasta=next_end)

    siblings: list[FixedExpense] = []
    if concept_changed:
        # Lock every version in the old concept series so renames stay atomic and cohesive.
        series_rows = repository.list_fixed_expenses_by_concept(
            session,
            concepto=fixed_expense.concepto,
            for_update=True,
        )
        siblings = [row for row in series_rows if row.id_gasto_fijo != fixed_expense.id_gasto_fijo]

        if range_changed and any(
            _ranges_overlap(next_start, next_end, row.vigente_desde, row.vigente_hasta)
            for row in siblings
        ):
            raise _build_overlap_error(next_concept)

        if concept_key_changed:
            ranges_to_move: list[tuple[date, date | None]] = [(next_start, next_end)] + [
                (row.vigente_desde, row.vigente_hasta) for row in siblings
            ]
            for start_dt, end_dt in ranges_to_move:
                if repository.has_overlapping_fixed_expense(
                    session,
                    concepto=next_concept,
                    vigente_desde=start_dt,
                    vigente_hasta=end_dt,
                ):
                    raise _build_overlap_error(next_concept)
    elif range_changed and repository.has_overlapping_fixed_expense(
        session,
        concepto=fixed_expense.concepto,
        vigente_desde=next_start,
        vigente_hasta=next_end,
        exclude_id=fixed_expense.id_gasto_fijo,
    ):
        raise _build_overlap_error(fixed_expense.concepto)

    fixed_expense.concepto = next_concept
    fixed_expense.categoria_id = next_category_id
    fixed_expense.medio_pago_id = next_payment_method_id
    fixed_expense.monto = next_amount
    fixed_expense.moneda = next_currency
    fixed_expense.vigente_desde = next_start
    fixed_expense.vigente_hasta = next_end
    for sibling in siblings:
        sibling.concepto = next_concept

    try:
        repository.save_fixed_expense(session, fixed_expense=fixed_expense)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _is_overlap_integrity_error(exc):
            raise _build_overlap_error(next_concept) from exc
        raise ValidationDomainError(
            "Unable to update fixed expense due to a database constraint.",
            code="fixed_expense_constraint_error",
        ) from exc

    return fixed_expense


def delete_fixed_expense(session: Session, *, fixed_expense_id: int) -> None:
    """Delete an existing fixed expense version by ID."""
    fixed_expense = repository.get_fixed_expense_by_id(
        session,
        fixed_expense_id=fixed_expense_id,
    )
    if fixed_expense is None:
        raise NotFoundError(
            f"Fixed expense {fixed_expense_id} was not found.",
            code="fixed_expense_not_found",
        )

    repository.delete_fixed_expense(session, fixed_expense=fixed_expense)
    session.commit()
