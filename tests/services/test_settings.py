"""Integration tests for user budget-rule preferences in ``negocio.configuracion``."""

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from domain.schemas import DEFAULT_BUDGET_RULE, BudgetRule
from services.settings import get_budget_rule, update_budget_rule


class TestBudgetRuleSettings:
    def test_defaults_to_50_30_20_when_not_persisted(self, db_session: Session) -> None:
        assert get_budget_rule(db_session) == DEFAULT_BUDGET_RULE

    def test_persists_and_updates_idempotently(self, db_session: Session) -> None:
        first = update_budget_rule(
            db_session, BudgetRule(committed_pct=60, variable_pct=25, savings_pct=15)
        )
        assert get_budget_rule(db_session) == first

        # Second update exercises ON CONFLICT DO UPDATE (UPSERT).
        second = update_budget_rule(
            db_session, BudgetRule(committed_pct=45, variable_pct=30, savings_pct=25)
        )
        assert get_budget_rule(db_session) == second

    @pytest.mark.parametrize(
        ("committed", "variable", "savings"),
        [(50, 30, 10), (60, 30, 20), (100, 1, 0)],
    )
    def test_rejects_percentages_not_summing_to_100(
        self, committed: int, variable: int, savings: int
    ) -> None:
        with pytest.raises(ValidationError, match="100"):
            BudgetRule(committed_pct=committed, variable_pct=variable, savings_pct=savings)
