"""Use cases and domain rules for payment methods and cards (`negocio.medios_pago`)."""

from __future__ import annotations

from dataclasses import dataclass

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

PG_UNIQUE_VIOLATION_SQLSTATE = "23505"
UNIQUE_NAME_INDEX_NAME = "uq_medios_pago_nombre_lower"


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

    raw_next_digits = (
        payment_method.ultimos_digitos
        if isinstance(ultimos_digitos, UnsetType)
        else ultimos_digitos
    )
    raw_next_close = payment_method.dia_cierre if isinstance(dia_cierre, UnsetType) else dia_cierre
    raw_next_due = (
        payment_method.dia_vencimiento
        if isinstance(dia_vencimiento, UnsetType)
        else dia_vencimiento
    )

    next_digits = _normalize_and_validate_last_digits(raw_next_digits, tipo=next_type)
    next_close = _validate_billing_day(raw_next_close, field_name="dia_cierre", tipo=next_type)
    next_due = _validate_billing_day(raw_next_due, field_name="dia_vencimiento", tipo=next_type)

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
