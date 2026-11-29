"""Use cases for user preferences stored in ``negocio.configuracion``."""

from typing import Final

from sqlalchemy.orm import Session

from domain.schemas import DEFAULT_BUDGET_RULE, BudgetRule
from repositories import settings as settings_repo

KEY_COMMITTED_PCT: Final = "regla_fijos_pct"
KEY_VARIABLE_PCT: Final = "regla_variables_pct"
KEY_SAVINGS_PCT: Final = "regla_ahorro_pct"

_BUDGET_RULE_KEYS: Final[tuple[str, str, str]] = (
    KEY_COMMITTED_PCT,
    KEY_VARIABLE_PCT,
    KEY_SAVINGS_PCT,
)


def get_budget_rule(session: Session) -> BudgetRule:
    """Return the persisted budget rule, falling back to 50 / 30 / 20 when unset."""
    stored = settings_repo.get_many(session, _BUDGET_RULE_KEYS)
    if not all(key in stored for key in _BUDGET_RULE_KEYS):
        return DEFAULT_BUDGET_RULE
    return BudgetRule(
        committed_pct=int(stored[KEY_COMMITTED_PCT]),
        variable_pct=int(stored[KEY_VARIABLE_PCT]),
        savings_pct=int(stored[KEY_SAVINGS_PCT]),
    )


def update_budget_rule(session: Session, rule: BudgetRule) -> BudgetRule:
    """Persist the user's custom budget percentages via idempotent UPSERT."""
    settings_repo.upsert_many(
        session,
        (
            (
                KEY_COMMITTED_PCT,
                str(rule.committed_pct),
                "Porcentaje máximo recomendado para gastos fijos y cuotas.",
            ),
            (
                KEY_VARIABLE_PCT,
                str(rule.variable_pct),
                "Porcentaje máximo recomendado para gastos variables.",
            ),
            (
                KEY_SAVINGS_PCT,
                str(rule.savings_pct),
                "Porcentaje mínimo objetivo de ahorro (sobrante mensual).",
            ),
        ),
    )
    return rule
