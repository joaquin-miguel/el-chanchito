"""Use cases and domain rules for user preferences (`settings`)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from core import clock
from core.errors import ValidationDomainError
from modules.settings import repository
from modules.settings.models import (
    DEFAULT_REFERENCE_DOLLAR,
    REFERENCE_DOLLAR_KEY,
    VALID_REFERENCE_DOLLARS,
    ReferenceDollarType,
)


@dataclass(frozen=True, slots=True)
class UserPreferences:
    """Typed snapshot of persisted application preferences."""

    dolar_referencia: ReferenceDollarType
    updated_at: datetime | None


def validate_reference_dollar(raw_value: str) -> ReferenceDollarType:
    """Ensure the reference dollar preference belongs to the allowed domain values."""
    normalized = raw_value.strip().lower()
    if normalized not in VALID_REFERENCE_DOLLARS:
        allowed = ", ".join(VALID_REFERENCE_DOLLARS)
        raise ValidationDomainError(
            f"Reference dollar must be one of: {allowed}.",
            code="invalid_reference_dollar",
        )
    return normalized


def get_preferences(session: Session) -> UserPreferences:
    """Read current preferences, falling back to `mep` if the seed row is absent."""
    row = repository.get_setting_by_key(session, clave=REFERENCE_DOLLAR_KEY)
    if row is None or row.valor not in VALID_REFERENCE_DOLLARS:
        return UserPreferences(dolar_referencia=DEFAULT_REFERENCE_DOLLAR, updated_at=None)

    return UserPreferences(
        dolar_referencia=row.valor,
        updated_at=clock.ensure_aware_art(row.updated_at),
    )


def get_reference_dollar(session: Session) -> ReferenceDollarType:
    """Public cross-module helper returning the active reference dollar (`mep` or `oficial`)."""
    return get_preferences(session).dolar_referencia


def update_preferences(
    session: Session,
    *,
    dolar_referencia: str,
) -> UserPreferences:
    """Validate and persist updated user preferences."""
    validated_dollar = validate_reference_dollar(dolar_referencia)
    now = clock.now_art()
    row = repository.upsert_setting(
        session,
        clave=REFERENCE_DOLLAR_KEY,
        valor=validated_dollar,
        updated_at=now,
    )
    session.commit()
    return UserPreferences(
        dolar_referencia=validated_dollar,
        updated_at=clock.ensure_aware_art(row.updated_at),
    )
