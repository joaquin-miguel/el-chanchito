"""Use cases and domain rules for user preferences (`settings`)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from core import clock
from core.errors import UNSET, UnsetType, ValidationDomainError, require_not_none
from modules.settings import repository
from modules.settings.models import (
    ALL_PREFERENCE_KEYS,
    DEFAULT_FIXED_EXPENSES_RULE_PCT,
    DEFAULT_REFERENCE_DOLLAR,
    DEFAULT_SAVINGS_RULE_PCT,
    DEFAULT_VARIABLE_EXPENSES_RULE_PCT,
    FIXED_EXPENSES_RULE_KEY,
    MAX_RULE_PCT,
    MIN_RULE_PCT,
    REFERENCE_DOLLAR_KEY,
    REQUIRED_RULES_SUM_PCT,
    SAVINGS_RULE_KEY,
    VALID_REFERENCE_DOLLARS,
    VARIABLE_EXPENSES_RULE_KEY,
    ReferenceDollarType,
    Setting,
)


@dataclass(frozen=True, slots=True)
class UserPreferences:
    """Complete typed preferences for the single owner."""

    dolar_referencia: ReferenceDollarType
    regla_ahorro_pct: int
    regla_fijos_pct: int
    regla_variables_pct: int
    updated_at: datetime | None


def validate_reference_dollar(raw_value: str) -> ReferenceDollarType:
    """Validate that `dolar_referencia` belongs to the supported domain set."""
    normalized = raw_value.strip().lower()
    if normalized not in VALID_REFERENCE_DOLLARS:
        raise ValidationDomainError(
            f"Reference dollar must be one of: {', '.join(VALID_REFERENCE_DOLLARS)}.",
            code="invalid_reference_dollar",
        )
    return normalized


def validate_rule_percentage(raw_value: int, *, field_name: str) -> int:
    """Validate an integer percentage threshold within `[0, 100]` (rejecting `bool`)."""
    if isinstance(raw_value, bool) or not isinstance(raw_value, int):
        raise ValidationDomainError(
            f"Field '{field_name}' must be an integer percentage.",
            code="invalid_budget_rule",
        )
    if raw_value < MIN_RULE_PCT or raw_value > MAX_RULE_PCT:
        raise ValidationDomainError(
            f"Field '{field_name}' must be between {MIN_RULE_PCT} and {MAX_RULE_PCT}.",
            code="invalid_budget_rule",
        )
    return raw_value


def validate_budget_rules_sum(
    *,
    regla_ahorro_pct: int,
    regla_fijos_pct: int,
    regla_variables_pct: int,
) -> tuple[int, int, int]:
    """Validate individual percentage bounds and require an exact 100% total."""
    savings = validate_rule_percentage(regla_ahorro_pct, field_name=SAVINGS_RULE_KEY)
    fixed = validate_rule_percentage(regla_fijos_pct, field_name=FIXED_EXPENSES_RULE_KEY)
    variable = validate_rule_percentage(regla_variables_pct, field_name=VARIABLE_EXPENSES_RULE_KEY)

    total = savings + fixed + variable
    if total != REQUIRED_RULES_SUM_PCT:
        raise ValidationDomainError(
            f"Budget rule percentages must sum to exactly {REQUIRED_RULES_SUM_PCT}% "
            f"(got {total}%).",
            code="invalid_budget_rules_sum",
        )
    return savings, fixed, variable


def _parse_stored_rule_pct(row: Setting | None) -> int | None:
    """Parse a persisted integer percentage string, returning `None` if absent or invalid."""
    if row is None:
        return None
    try:
        parsed = int(row.valor.strip())
    except ValueError:
        return None
    if parsed < MIN_RULE_PCT or parsed > MAX_RULE_PCT:
        return None
    return parsed


def _resolve_stored_budget_rules(rows: dict[str, Setting]) -> tuple[int, int, int]:
    """Return persisted rules if all 3 exist and sum to 100%, otherwise safe defaults."""
    savings = _parse_stored_rule_pct(rows.get(SAVINGS_RULE_KEY))
    fixed = _parse_stored_rule_pct(rows.get(FIXED_EXPENSES_RULE_KEY))
    variable = _parse_stored_rule_pct(rows.get(VARIABLE_EXPENSES_RULE_KEY))
    if (
        savings is not None
        and fixed is not None
        and variable is not None
        and savings + fixed + variable == REQUIRED_RULES_SUM_PCT
    ):
        return savings, fixed, variable
    return (
        DEFAULT_SAVINGS_RULE_PCT,
        DEFAULT_FIXED_EXPENSES_RULE_PCT,
        DEFAULT_VARIABLE_EXPENSES_RULE_PCT,
    )


def get_preferences(session: Session) -> UserPreferences:
    """Read persisted preferences in one query, falling back to domain defaults when absent."""
    rows = repository.get_settings_by_keys(session, claves=ALL_PREFERENCE_KEYS)
    dollar_row = rows.get(REFERENCE_DOLLAR_KEY)
    dolar_referencia: ReferenceDollarType = (
        dollar_row.valor
        if dollar_row is not None and dollar_row.valor in VALID_REFERENCE_DOLLARS
        else DEFAULT_REFERENCE_DOLLAR
    )
    regla_ahorro_pct, regla_fijos_pct, regla_variables_pct = _resolve_stored_budget_rules(rows)
    updated_at = (
        max(clock.ensure_aware_art(row.updated_at) for row in rows.values()) if rows else None
    )
    return UserPreferences(
        dolar_referencia=dolar_referencia,
        regla_ahorro_pct=regla_ahorro_pct,
        regla_fijos_pct=regla_fijos_pct,
        regla_variables_pct=regla_variables_pct,
        updated_at=updated_at,
    )


def get_reference_dollar(session: Session) -> ReferenceDollarType:
    """Cross-module helper returning the active reference dollar (`mep` or `oficial`)."""
    return get_preferences(session).dolar_referencia


def update_preferences(
    session: Session,
    *,
    dolar_referencia: str | None | UnsetType = UNSET,
    regla_ahorro_pct: int | None | UnsetType = UNSET,
    regla_fijos_pct: int | None | UnsetType = UNSET,
    regla_variables_pct: int | None | UnsetType = UNSET,
) -> UserPreferences:
    """Atomically update one or more user preferences, enforcing an exact 100% rule sum."""
    dollar_provided = not isinstance(dolar_referencia, UnsetType)
    rules_provided = (
        not isinstance(regla_ahorro_pct, UnsetType)
        or not isinstance(regla_fijos_pct, UnsetType)
        or not isinstance(regla_variables_pct, UnsetType)
    )
    if not dollar_provided and not rules_provided:
        raise ValidationDomainError(
            "Provide at least one preference field to update.",
            code="empty_settings_patch",
        )

    current = get_preferences(session)

    next_dollar: ReferenceDollarType = current.dolar_referencia
    if not isinstance(dolar_referencia, UnsetType):
        next_dollar = validate_reference_dollar(
            require_not_none(dolar_referencia, field_name=REFERENCE_DOLLAR_KEY)
        )

    next_savings = (
        current.regla_ahorro_pct
        if isinstance(regla_ahorro_pct, UnsetType)
        else require_not_none(regla_ahorro_pct, field_name=SAVINGS_RULE_KEY)
    )
    next_fixed = (
        current.regla_fijos_pct
        if isinstance(regla_fijos_pct, UnsetType)
        else require_not_none(regla_fijos_pct, field_name=FIXED_EXPENSES_RULE_KEY)
    )
    next_variable = (
        current.regla_variables_pct
        if isinstance(regla_variables_pct, UnsetType)
        else require_not_none(regla_variables_pct, field_name=VARIABLE_EXPENSES_RULE_KEY)
    )
    if rules_provided:
        next_savings, next_fixed, next_variable = validate_budget_rules_sum(
            regla_ahorro_pct=next_savings,
            regla_fijos_pct=next_fixed,
            regla_variables_pct=next_variable,
        )

    now = clock.now_art()
    if dollar_provided:
        repository.upsert_setting(
            session,
            clave=REFERENCE_DOLLAR_KEY,
            valor=next_dollar,
            updated_at=now,
        )
    if rules_provided:
        # Persist all 3 rule keys atomically so a first-time edit never leaves partial rows.
        repository.upsert_setting(
            session,
            clave=SAVINGS_RULE_KEY,
            valor=str(next_savings),
            updated_at=now,
        )
        repository.upsert_setting(
            session,
            clave=FIXED_EXPENSES_RULE_KEY,
            valor=str(next_fixed),
            updated_at=now,
        )
        repository.upsert_setting(
            session,
            clave=VARIABLE_EXPENSES_RULE_KEY,
            valor=str(next_variable),
            updated_at=now,
        )

    session.commit()
    return UserPreferences(
        dolar_referencia=next_dollar,
        regla_ahorro_pct=next_savings,
        regla_fijos_pct=next_fixed,
        regla_variables_pct=next_variable,
        updated_at=now,
    )
