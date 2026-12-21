"""Use cases and domain rules for payment methods and statement summaries (`medios_pago`)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.errors import (
    UNSET,
    ConflictError,
    NotFoundError,
    UnsetType,
    ValidationDomainError,
    require_not_none,
)
from core.money import ZERO_AMOUNT, round_half_up, to_money
from modules.analytics import service as analytics_service
from modules.analytics.service import (
    DEFAULT_PROJECTION_MONTHS,
    MAX_PROJECTION_MONTHS,
    MIN_PROJECTION_MONTHS,
    PaymentMethodExpenseRow,
)
from modules.payment_methods import repository
from modules.payment_methods.models import (
    CARD_PAYMENT_METHOD_TYPES,
    LAST_DIGITS_LENGTH,
    MAX_BILLING_DAY,
    MIN_BILLING_DAY,
    PAYMENT_METHOD_NAME_MAX_LENGTH,
    VALID_PAYMENT_METHOD_TYPES,
    PaymentMethod,
    PaymentMethodType,
)
from modules.payment_methods.schemas import (
    PaymentMethodProjectionBreakdownResponse,
    PaymentMethodProjectionMonthResponse,
    PaymentMethodsProjectionResponse,
    PaymentMethodsSummaryResponse,
    PaymentMethodSummaryItemResponse,
    UnassignedPaymentSummaryResponse,
)

PG_UNIQUE_VIOLATION_SQLSTATE = "23505"
UNIQUE_NAME_INDEX_NAME = "uq_medios_pago_nombre_lower"
PERCENT_SCALE = Decimal("100")

__all__ = [
    "DEFAULT_PROJECTION_MONTHS",
    "MAX_PROJECTION_MONTHS",
    "MIN_PROJECTION_MONTHS",
    "PaymentMethodInfo",
    "create_payment_method",
    "ensure_payment_method_active",
    "ensure_payment_method_exists",
    "get_payment_method_info_map",
    "get_payment_methods_projection",
    "get_payment_methods_summary",
    "list_payment_methods",
    "update_payment_method",
    "validate_payment_method_filter",
    "validate_payment_method_type",
]


@dataclass(frozen=True, slots=True)
class PaymentMethodInfo:
    """Read-only cross-module payment method snapshot (avoids leaking ORM entities)."""

    id_medio_pago: int
    nombre: str
    tipo: PaymentMethodType
    ultimos_digitos: str | None
    dia_cierre: int | None
    dia_vencimiento: int | None
    activo: bool


def _normalize_and_validate_name(raw_name: str) -> str:
    """Trim and collapse internal whitespace, preserving display casing within column bounds."""
    normalized = " ".join(raw_name.split())
    if not normalized:
        raise ValidationDomainError(
            "Payment method name cannot be blank.",
            code="invalid_payment_method_name",
        )
    if len(normalized) > PAYMENT_METHOD_NAME_MAX_LENGTH:
        raise ValidationDomainError(
            f"Payment method name must be at most {PAYMENT_METHOD_NAME_MAX_LENGTH} characters.",
            code="invalid_payment_method_name_length",
        )
    return normalized


def validate_payment_method_type(raw_type: str) -> PaymentMethodType:
    """Ensure payment method type belongs to the allowed domain set."""
    if raw_type not in VALID_PAYMENT_METHOD_TYPES:
        allowed = ", ".join(VALID_PAYMENT_METHOD_TYPES)
        raise ValidationDomainError(
            f"Payment method type must be one of: {allowed}.",
            code="invalid_payment_method_type",
        )
    return raw_type


def validate_payment_method_filter(
    *,
    medio_pago_id: int | None,
    sin_medio_pago: bool,
) -> None:
    """Reject mutually exclusive payment-method filter combinations across expense endpoints."""
    if sin_medio_pago and medio_pago_id is not None:
        raise ValidationDomainError(
            "Parameters 'medio_pago_id' and 'sin_medio_pago=true' cannot be combined.",
            code="conflicting_payment_method_filter",
        )
    if medio_pago_id is not None and (
        isinstance(medio_pago_id, bool) or not isinstance(medio_pago_id, int) or medio_pago_id < 1
    ):
        raise ValidationDomainError(
            "Parameter 'medio_pago_id' must be a positive integer.",
            code="invalid_payment_method_id",
        )


def _normalize_and_validate_last_digits(
    raw_digits: str | None,
    *,
    tipo: PaymentMethodType,
) -> str | None:
    """Normalize optional 4-digit card suffix and reject it for non-card payment methods."""
    if raw_digits is None:
        return None
    stripped = raw_digits.strip()
    if not stripped:
        return None
    if tipo not in CARD_PAYMENT_METHOD_TYPES:
        raise ValidationDomainError(
            "Field 'ultimos_digitos' is only allowed for credit or debit cards.",
            code="invalid_card_metadata",
        )
    if len(stripped) != LAST_DIGITS_LENGTH or not stripped.isascii() or not stripped.isdigit():
        raise ValidationDomainError(
            f"Field 'ultimos_digitos' must be exactly {LAST_DIGITS_LENGTH} numeric digits.",
            code="invalid_last_digits",
        )
    return stripped


def _validate_billing_day(
    raw_day: int | None,
    *,
    field_name: str,
    tipo: PaymentMethodType,
) -> int | None:
    """Validate optional credit-card closing/due day (`1..31`) and forbid it on non-credit types."""
    if raw_day is None:
        return None
    if isinstance(raw_day, bool) or not isinstance(raw_day, int):
        raise ValidationDomainError(
            f"Field '{field_name}' must be an integer between {MIN_BILLING_DAY} and "
            f"{MAX_BILLING_DAY}.",
            code="invalid_billing_day",
        )
    if tipo != "credito":
        raise ValidationDomainError(
            f"Field '{field_name}' is only allowed for credit cards ('credito').",
            code="invalid_credit_card_metadata",
        )
    if raw_day < MIN_BILLING_DAY or raw_day > MAX_BILLING_DAY:
        raise ValidationDomainError(
            f"Field '{field_name}' must be between {MIN_BILLING_DAY} and {MAX_BILLING_DAY}.",
            code="invalid_billing_day",
        )
    return raw_day


def _is_unique_name_violation(exc: IntegrityError) -> bool:
    """Distinguish PostgreSQL `23505` unique-name conflicts from other DB constraint failures."""
    orig = exc.orig
    if orig is None:
        return False
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if sqlstate == PG_UNIQUE_VIOLATION_SQLSTATE:
        return True
    diag = getattr(orig, "diag", None)
    return getattr(diag, "constraint_name", None) == UNIQUE_NAME_INDEX_NAME


def _to_info(row: PaymentMethod) -> PaymentMethodInfo:
    return PaymentMethodInfo(
        id_medio_pago=row.id_medio_pago,
        nombre=row.nombre,
        tipo=validate_payment_method_type(row.tipo),
        ultimos_digitos=row.ultimos_digitos,
        dia_cierre=row.dia_cierre,
        dia_vencimiento=row.dia_vencimiento,
        activo=row.activo,
    )


def list_payment_methods(
    session: Session,
    *,
    include_inactive: bool = True,
) -> list[PaymentMethod]:
    """Return payment methods ordered by creation order, optionally omitting inactive ones."""
    return repository.list_payment_methods(session, include_inactive=include_inactive)


def get_payment_method_info_map(
    session: Session,
    *,
    include_inactive: bool = True,
) -> dict[int, PaymentMethodInfo]:
    """Return detached read-only payment method metadata keyed by `id_medio_pago`."""
    rows = repository.list_payment_methods(session, include_inactive=include_inactive)
    return {row.id_medio_pago: _to_info(row) for row in rows}


def ensure_payment_method_exists(
    session: Session,
    *,
    payment_method_id: int,
) -> PaymentMethodInfo:
    """Verify a payment method exists (active or inactive) without leaking ORM entities."""
    row = repository.get_payment_method_by_id(session, payment_method_id=payment_method_id)
    if row is None:
        raise NotFoundError(
            f"Payment method {payment_method_id} was not found.",
            code="payment_method_not_found",
        )
    return _to_info(row)


def ensure_payment_method_active(
    session: Session,
    *,
    payment_method_id: int,
) -> PaymentMethodInfo:
    """Verify a payment method exists and is active, returning its detached metadata."""
    row = repository.get_payment_method_by_id(session, payment_method_id=payment_method_id)
    if row is None:
        raise NotFoundError(
            f"Payment method {payment_method_id} was not found.",
            code="payment_method_not_found",
        )
    if not row.activo:
        raise ValidationDomainError(
            f"Payment method '{row.nombre}' is inactive and cannot be assigned to new records.",
            code="payment_method_inactive",
        )
    return _to_info(row)


def create_payment_method(
    session: Session,
    *,
    nombre: str,
    tipo: str,
    ultimos_digitos: str | None = None,
    dia_cierre: int | None = None,
    dia_vencimiento: int | None = None,
) -> PaymentMethod:
    """Create a new active payment method enforcing case-insensitive uniqueness and card rules."""
    normalized_name = _normalize_and_validate_name(nombre)
    validated_type = validate_payment_method_type(tipo)
    validated_digits = _normalize_and_validate_last_digits(ultimos_digitos, tipo=validated_type)
    validated_close = _validate_billing_day(
        dia_cierre, field_name="dia_cierre", tipo=validated_type
    )
    validated_due = _validate_billing_day(
        dia_vencimiento, field_name="dia_vencimiento", tipo=validated_type
    )

    if repository.get_payment_method_by_name(session, nombre=normalized_name) is not None:
        raise ConflictError(
            f"Payment method '{normalized_name}' already exists.",
            code="payment_method_already_exists",
        )

    try:
        payment_method = repository.create_payment_method(
            session,
            nombre=normalized_name,
            tipo=validated_type,
            ultimos_digitos=validated_digits,
            dia_cierre=validated_close,
            dia_vencimiento=validated_due,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _is_unique_name_violation(exc):
            raise ConflictError(
                f"Payment method '{normalized_name}' already exists.",
                code="payment_method_already_exists",
            ) from exc
        raise ValidationDomainError(
            "Unable to save payment method due to a database constraint.",
            code="payment_method_constraint_error",
        ) from exc

    return payment_method


def update_payment_method(
    session: Session,
    *,
    payment_method_id: int,
    nombre: str | None | UnsetType = UNSET,
    tipo: str | None | UnsetType = UNSET,
    ultimos_digitos: str | None | UnsetType = UNSET,
    dia_cierre: int | None | UnsetType = UNSET,
    dia_vencimiento: int | None | UnsetType = UNSET,
    activo: bool | None | UnsetType = UNSET,
) -> PaymentMethod:
    """Partially update a payment method without breaking historical expense references."""
    if all(
        isinstance(field, UnsetType)
        for field in (nombre, tipo, ultimos_digitos, dia_cierre, dia_vencimiento, activo)
    ):
        raise ValidationDomainError(
            "Provide at least one field to update.",
            code="empty_payment_method_update",
        )

    payment_method = repository.get_payment_method_by_id(
        session,
        payment_method_id=payment_method_id,
        for_update=True,
    )
    if payment_method is None:
        raise NotFoundError(
            f"Payment method {payment_method_id} was not found.",
            code="payment_method_not_found",
        )

    next_name = (
        _normalize_and_validate_name(require_not_none(nombre, field_name="nombre"))
        if not isinstance(nombre, UnsetType)
        else payment_method.nombre
    )
    next_type = (
        validate_payment_method_type(require_not_none(tipo, field_name="tipo"))
        if not isinstance(tipo, UnsetType)
        else validate_payment_method_type(payment_method.tipo)
    )
    next_activo = (
        require_not_none(activo, field_name="activo")
        if not isinstance(activo, UnsetType)
        else payment_method.activo
    )
    if not isinstance(next_activo, bool):
        raise ValidationDomainError(
            "Field 'activo' must be a boolean.",
            code="invalid_payment_method_active",
        )

    raw_digits = (
        payment_method.ultimos_digitos
        if isinstance(ultimos_digitos, UnsetType)
        else ultimos_digitos
    )
    raw_close = payment_method.dia_cierre if isinstance(dia_cierre, UnsetType) else dia_cierre
    raw_due = (
        payment_method.dia_vencimiento
        if isinstance(dia_vencimiento, UnsetType)
        else dia_vencimiento
    )

    next_digits = _normalize_and_validate_last_digits(raw_digits, tipo=next_type)
    next_close = _validate_billing_day(raw_close, field_name="dia_cierre", tipo=next_type)
    next_due = _validate_billing_day(raw_due, field_name="dia_vencimiento", tipo=next_type)

    if next_name.lower() != payment_method.nombre.lower():
        existing = repository.get_payment_method_by_name(session, nombre=next_name)
        if existing is not None and existing.id_medio_pago != payment_method.id_medio_pago:
            raise ConflictError(
                f"Payment method '{next_name}' already exists.",
                code="payment_method_already_exists",
            )

    payment_method.nombre = next_name
    payment_method.tipo = next_type
    payment_method.ultimos_digitos = next_digits
    payment_method.dia_cierre = next_close
    payment_method.dia_vencimiento = next_due
    payment_method.activo = next_activo

    try:
        repository.save_payment_method(session, payment_method=payment_method)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _is_unique_name_violation(exc):
            raise ConflictError(
                f"Payment method '{next_name}' already exists.",
                code="payment_method_already_exists",
            ) from exc
        raise ValidationDomainError(
            "Unable to update payment method due to a database constraint.",
            code="payment_method_constraint_error",
        ) from exc

    return payment_method


def _zero_expense_row(medio_pago_id: int | None = None) -> PaymentMethodExpenseRow:
    return PaymentMethodExpenseRow(
        medio_pago_id=medio_pago_id,
        gastos_variables_ars=ZERO_AMOUNT,
        gastos_fijos_ars=ZERO_AMOUNT,
        gastos_fijos_usd=ZERO_AMOUNT,
        cuotas_ars=ZERO_AMOUNT,
        cuotas_usd=ZERO_AMOUNT,
        cantidad_variables=0,
        cantidad_fijos=0,
        cantidad_cuotas=0,
    )


def _value_ars_eq(
    amount_ars: Decimal,
    amount_usd: Decimal,
    *,
    rate: Decimal | None,
) -> Decimal | None:
    """Convert `(ARS, USD)` to ARS; pure-ARS totals stay valued even without a USD rate."""
    if amount_usd == ZERO_AMOUNT:
        return to_money(amount_ars)
    if rate is None:
        return None
    return to_money(amount_ars + round_half_up(amount_usd * rate))


def _compute_share(
    *,
    total_usd: Decimal,
    total_ars_eq: Decimal | None,
    grand_ars: Decimal,
    grand_usd: Decimal,
    grand_ars_eq: Decimal | None,
) -> Decimal | None:
    """Return honest 2-decimal share (`None` when mixed ARS+USD lacks an exchange rate)."""
    if grand_ars == ZERO_AMOUNT and grand_usd == ZERO_AMOUNT:
        return ZERO_AMOUNT
    if grand_ars_eq is not None and grand_ars_eq > ZERO_AMOUNT and total_ars_eq is not None:
        return round_half_up((total_ars_eq * PERCENT_SCALE) / grand_ars_eq)
    if grand_ars == ZERO_AMOUNT and grand_usd > ZERO_AMOUNT:
        return round_half_up((total_usd * PERCENT_SCALE) / grand_usd)
    return None


def _row_totals(
    row: PaymentMethodExpenseRow,
    *,
    rate: Decimal | None,
) -> tuple[Decimal, Decimal, Decimal | None]:
    total_ars = to_money(row.gastos_variables_ars + row.gastos_fijos_ars + row.cuotas_ars)
    total_usd = to_money(row.gastos_fijos_usd + row.cuotas_usd)
    return total_ars, total_usd, _value_ars_eq(total_ars, total_usd, rate=rate)


def get_payment_methods_summary(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
) -> PaymentMethodsSummaryResponse:
    """Hydrate monthly financial totals from `analytics.service` with payment method metadata."""
    # Query analytics first (handles cold-cache FX rollback), then read catalog in the same tx.
    raw = analytics_service.get_monthly_expenses_by_payment_method(session, year=year, month=month)
    catalog = get_payment_method_info_map(session, include_inactive=True)
    rate = raw.cotizacion_usd

    rows_by_id = {row.medio_pago_id: row for row in raw.rows if row.medio_pago_id is not None}
    missing_ids = set(rows_by_id) - set(catalog)
    if missing_ids:
        raise RuntimeError(f"Expense totals referenced missing payment method IDs: {missing_ids}.")

    unassigned = next((row for row in raw.rows if row.medio_pago_id is None), _zero_expense_row())
    u_ars, u_usd, u_eq = _row_totals(unassigned, rate=rate)

    entries: list[
        tuple[PaymentMethodInfo, PaymentMethodExpenseRow, Decimal, Decimal, Decimal | None]
    ] = []
    for method_id, info in catalog.items():
        row = rows_by_id.get(method_id)
        if not info.activo and row is None:
            continue
        resolved = row if row is not None else _zero_expense_row(method_id)
        t_ars, t_usd, t_eq = _row_totals(resolved, rate=rate)
        entries.append((info, resolved, t_ars, t_usd, t_eq))

    grand_ars = to_money(sum((entry[2] for entry in entries), start=u_ars))
    grand_usd = to_money(sum((entry[3] for entry in entries), start=u_usd))
    all_valued = u_eq is not None and all(entry[4] is not None for entry in entries)
    grand_ars_eq: Decimal | None = (
        to_money(sum((entry[4] for entry in entries if entry[4] is not None), start=u_eq))
        if all_valued and u_eq is not None
        else None
    )

    entries.sort(
        key=lambda e: (
            -(e[4] or ZERO_AMOUNT) if all_valued else -e[2],
            ZERO_AMOUNT if all_valued else -e[3],
            not e[0].activo,
            e[0].nombre.lower(),
        )
    )

    items = [
        PaymentMethodSummaryItemResponse(
            id_medio_pago=info.id_medio_pago,
            nombre=info.nombre,
            tipo=info.tipo,
            ultimos_digitos=info.ultimos_digitos,
            dia_cierre=info.dia_cierre,
            dia_vencimiento=info.dia_vencimiento,
            activo=info.activo,
            gastos_variables_ars=row.gastos_variables_ars,
            gastos_fijos_ars=row.gastos_fijos_ars,
            gastos_fijos_usd=row.gastos_fijos_usd,
            cuotas_ars=row.cuotas_ars,
            cuotas_usd=row.cuotas_usd,
            total_ars=t_ars,
            total_usd=t_usd,
            total_ars_eq=t_eq,
            porcentaje=_compute_share(
                total_usd=t_usd,
                total_ars_eq=t_eq,
                grand_ars=grand_ars,
                grand_usd=grand_usd,
                grand_ars_eq=grand_ars_eq,
            ),
            cantidad_variables=row.cantidad_variables,
            cantidad_fijos=row.cantidad_fijos,
            cantidad_cuotas=row.cantidad_cuotas,
        )
        for info, row, t_ars, t_usd, t_eq in entries
    ]

    sin_asignar = UnassignedPaymentSummaryResponse(
        gastos_variables_ars=unassigned.gastos_variables_ars,
        gastos_fijos_ars=unassigned.gastos_fijos_ars,
        gastos_fijos_usd=unassigned.gastos_fijos_usd,
        cuotas_ars=unassigned.cuotas_ars,
        cuotas_usd=unassigned.cuotas_usd,
        total_ars=u_ars,
        total_usd=u_usd,
        total_ars_eq=u_eq,
        porcentaje=_compute_share(
            total_usd=u_usd,
            total_ars_eq=u_eq,
            grand_ars=grand_ars,
            grand_usd=grand_usd,
            grand_ars_eq=grand_ars_eq,
        ),
        cantidad_variables=unassigned.cantidad_variables,
        cantidad_fijos=unassigned.cantidad_fijos,
        cantidad_cuotas=unassigned.cantidad_cuotas,
    )

    return PaymentMethodsSummaryResponse(
        mes=raw.mes,
        dolar_referencia=raw.dolar_referencia,
        cotizacion_usd=rate,
        total_ars=grand_ars,
        total_usd=grand_usd,
        total_ars_eq=grand_ars_eq,
        items=items,
        sin_asignar=sin_asignar,
    )


def _build_projection_month(
    month_point: analytics_service.MonthlyPaymentMethodCommitmentsMonth,
    *,
    catalog: dict[int, PaymentMethodInfo],
) -> PaymentMethodProjectionMonthResponse:
    rate = month_point.cotizacion_usd
    breakdowns: list[PaymentMethodProjectionBreakdownResponse] = []
    for row in month_point.rows:
        info = catalog.get(row.medio_pago_id) if row.medio_pago_id is not None else None
        if row.medio_pago_id is not None and info is None:
            raise RuntimeError(f"Projection referenced missing payment method {row.medio_pago_id}.")
        total_ars = to_money(row.gastos_fijos_ars + row.cuotas_ars)
        total_usd = to_money(row.gastos_fijos_usd + row.cuotas_usd)
        breakdowns.append(
            PaymentMethodProjectionBreakdownResponse(
                medio_pago_id=row.medio_pago_id,
                nombre=info.nombre if info is not None else None,
                tipo=info.tipo if info is not None else None,
                ultimos_digitos=info.ultimos_digitos if info is not None else None,
                gastos_fijos_ars=row.gastos_fijos_ars,
                gastos_fijos_usd=row.gastos_fijos_usd,
                cuotas_ars=row.cuotas_ars,
                cuotas_usd=row.cuotas_usd,
                total_ars=total_ars,
                total_usd=total_usd,
                total_ars_eq=_value_ars_eq(total_ars, total_usd, rate=rate),
                cantidad_fijos=row.cantidad_fijos,
                cantidad_cuotas=row.cantidad_cuotas,
            )
        )

    all_valued = all(b.total_ars_eq is not None for b in breakdowns)
    breakdowns.sort(
        key=lambda b: (
            b.medio_pago_id is None,
            -(b.total_ars_eq or ZERO_AMOUNT) if all_valued else -b.total_ars,
            ZERO_AMOUNT if all_valued else -b.total_usd,
            (b.nombre or "").lower(),
        )
    )

    fixed_ars = to_money(sum((b.gastos_fijos_ars for b in breakdowns), start=ZERO_AMOUNT))
    fixed_usd = to_money(sum((b.gastos_fijos_usd for b in breakdowns), start=ZERO_AMOUNT))
    inst_ars = to_money(sum((b.cuotas_ars for b in breakdowns), start=ZERO_AMOUNT))
    inst_usd = to_money(sum((b.cuotas_usd for b in breakdowns), start=ZERO_AMOUNT))
    total_ars_eq: Decimal | None = (
        to_money(
            sum(
                (b.total_ars_eq for b in breakdowns if b.total_ars_eq is not None),
                start=ZERO_AMOUNT,
            )
        )
        if all_valued
        else None
    )

    return PaymentMethodProjectionMonthResponse(
        mes=month_point.mes,
        cotizacion_usd=rate,
        gastos_fijos_ars=fixed_ars,
        gastos_fijos_usd=fixed_usd,
        cuotas_ars=inst_ars,
        cuotas_usd=inst_usd,
        total_ars=to_money(fixed_ars + inst_ars),
        total_usd=to_money(fixed_usd + inst_usd),
        total_ars_eq=total_ars_eq,
        cantidad_fijos=sum(b.cantidad_fijos for b in breakdowns),
        cantidad_cuotas=sum(b.cantidad_cuotas for b in breakdowns),
        por_medio=breakdowns,
    )


def get_payment_methods_projection(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    months: int = DEFAULT_PROJECTION_MONTHS,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> PaymentMethodsProjectionResponse:
    """Hydrate future statement commitments from `analytics.service` with catalog metadata."""
    validate_payment_method_filter(medio_pago_id=medio_pago_id, sin_medio_pago=sin_medio_pago)

    # Validate explicit `medio_pago_id` before FX/SQL I/O and reuse its detached info (1 query).
    single_info = (
        ensure_payment_method_exists(session, payment_method_id=medio_pago_id)
        if medio_pago_id is not None
        else None
    )
    raw = analytics_service.get_future_commitments_by_payment_method(
        session,
        year=year,
        month=month,
        months=months,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )

    if single_info is not None:
        catalog = {single_info.id_medio_pago: single_info}
    elif sin_medio_pago:
        catalog = {}
    else:
        catalog = get_payment_method_info_map(session, include_inactive=True)

    return PaymentMethodsProjectionResponse(
        start_month=raw.start_month,
        end_month=raw.end_month,
        months=raw.months,
        medio_pago_id=raw.medio_pago_id,
        sin_medio_pago=raw.sin_medio_pago,
        dolar_referencia=raw.dolar_referencia,
        items=[_build_projection_month(point, catalog=catalog) for point in raw.items],
    )
