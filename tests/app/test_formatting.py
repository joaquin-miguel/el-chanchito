"""Unit tests for Streamlit formatting and input-normalization helpers."""

from datetime import date
from decimal import Decimal

import pytest

from app.formatting import (
    consolidate_summary_with_usd,
    convert_ars_to_usd,
    convert_usd_to_ars,
    evaluate_budget_health,
    format_ars,
    format_month_label,
    format_percent,
    format_quote_label,
    format_usd,
    normalize_decimal_input,
    progress_percent,
    usage_percentage,
)
from domain.schemas import BudgetRule, MonthlySummary

D = Decimal


def _make_summary(
    *,
    income_ars: str,
    fixed: str = "0.00",
    installments: str = "0.00",
    variable: str = "0.00",
) -> MonthlySummary:
    inc = D(income_ars)
    fix = D(fixed)
    inst = D(installments)
    var = D(variable)
    total = fix + inst + var
    return MonthlySummary(
        month=date(2026, 11, 1),
        income_ars=inc,
        income_usd=D("0.00"),
        fixed_expenses=fix,
        variable_expenses=var,
        installments=inst,
        total_expenses=total,
        balance_ars=inc - total,
        installment_items=(),
    )


class TestFormatting:
    def test_formats_ars_and_usd_in_argentine_style(self) -> None:
        assert format_ars(D("1234567.89")) == "$ 1.234.567,89"
        assert format_ars(D("-500.00")) == "-$ 500,00"
        assert format_usd(D("250.5")) == "USD 250,50"

    def test_formats_spanish_month_label(self) -> None:
        assert format_month_label(date(2026, 11, 1)) == "Noviembre 2026"

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("2500", "2500"),
            ("2500,50", "2500.50"),
            ("$ 1.250,50", "1250.50"),
            ("  1250.50 ", "1250.50"),
        ],
    )
    def test_normalizes_decimal_inputs_without_float(self, raw: str, expected: str) -> None:
        assert normalize_decimal_input(raw) == expected

    @pytest.mark.parametrize("bad", ["", "   ", "abc", "NaN", "Infinity"])
    def test_rejects_invalid_decimal_inputs(self, bad: str) -> None:
        with pytest.raises(ValueError, match="valor"):
            normalize_decimal_input(bad)

    def test_usage_percentage_and_clamped_progress(self) -> None:
        assert usage_percentage(D("100.00"), D("0.00")) is None
        assert progress_percent(None) == 0

        pct = usage_percentage(D("315033.34"), D("1000000.00"))
        assert pct == D("31.5")
        assert progress_percent(pct) == 32

        over = usage_percentage(D("1200.00"), D("1000.00"))
        assert over == D("120.0")
        assert progress_percent(over) == 100
        assert format_percent(D("31.5")) == "31,5 %"

    def test_converts_ars_to_usd_and_formats_quote_labels(self) -> None:
        assert convert_ars_to_usd(D("1138500.00"), D("1138.50")) == D("1000.00")
        assert convert_ars_to_usd(D("-569250.00"), D("1138.50")) == D("-500.00")
        assert convert_ars_to_usd(D("1000.00"), D("0")) is None
        assert format_quote_label("USD", "mep") == "Dólar MEP"
        assert format_quote_label("USD", "oficial") == "Dólar Oficial"
        assert format_quote_label("EUR", "oficial") == "Euro (EUR)"
        assert format_quote_label("BRL", "oficial") == "Real brasileño (BRL)"

    def test_consolidates_usd_incomes_fixed_and_installments_at_reference_rate(self) -> None:
        assert convert_usd_to_ars(D("5.00"), D("1640.0000")) == D("8200.00")
        assert convert_usd_to_ars(D("5.00"), D("0")) is None

        raw = MonthlySummary(
            month=date(2026, 12, 1),
            income_ars=D("1000000.00"),
            income_usd=D("100.00"),
            fixed_expenses=D("300000.00"),
            fixed_expenses_usd=D("5.00"),
            variable_expenses=D("200000.00"),
            installments=D("50000.00"),
            installments_usd=D("20.00"),
            total_expenses=D("550000.00"),
            balance_ars=D("450000.00"),
            installment_items=(),
        )
        # Oficial sell = 1600 -> +160k income, +8k fixed, +32k installments.
        consolidated = consolidate_summary_with_usd(raw, D("1600.0000"))
        assert consolidated.income_ars == D("1160000.00")
        assert consolidated.fixed_expenses == D("308000.00")
        assert consolidated.installments == D("82000.00")
        assert consolidated.total_expenses == D("590000.00")
        assert consolidated.balance_ars == D("570000.00")
        # Original USD values remain intact for transparent UI captions.
        assert consolidated.fixed_expenses_usd == D("5.00")
        assert consolidated.installments_usd == D("20.00")


class TestBudgetHealth503020:
    def test_zero_income_triggers_no_alerts(self) -> None:
        health = evaluate_budget_health(_make_summary(income_ars="0.00", variable="5000.00"))

        assert health.committed_pct is None
        assert health.variable_pct is None
        assert health.savings_pct is None
        assert not health.committed_over_limit
        assert not health.variable_over_limit
        assert not health.savings_on_target

    def test_exact_50_30_20_boundaries_are_healthy(self) -> None:
        # 300k fixed + 200k installments = 50%, 300k variable = 30%, 200k balance = 20%.
        health = evaluate_budget_health(
            _make_summary(
                income_ars="1000000.00",
                fixed="300000.00",
                installments="200000.00",
                variable="300000.00",
            )
        )

        assert health.committed_amount == D("500000.00")
        assert health.committed_pct == D("50.0")
        assert health.variable_pct == D("30.0")
        assert health.savings_pct == D("20.0")
        assert not health.committed_over_limit
        assert not health.variable_over_limit
        assert health.savings_on_target

    def test_flags_committed_and_variable_over_limits_in_red(self) -> None:
        health = evaluate_budget_health(
            _make_summary(
                income_ars="1000000.00",
                fixed="400000.00",
                installments="150000.00",
                variable="350000.00",
            )
        )

        assert health.committed_pct == D("55.0")
        assert health.variable_pct == D("35.0")
        assert health.savings_pct == D("10.0")
        assert health.committed_over_limit
        assert health.variable_over_limit
        assert not health.savings_on_target

    def test_respects_custom_budget_rule(self) -> None:
        # 55% committed and 15% savings are healthy under a 60 / 25 / 15 custom rule.
        custom = BudgetRule(committed_pct=60, variable_pct=25, savings_pct=15)
        health = evaluate_budget_health(
            _make_summary(
                income_ars="1000000.00",
                fixed="550000.00",
                variable="300000.00",
            ),
            rule=custom,
        )

        assert not health.committed_over_limit
        assert health.variable_over_limit
        assert health.savings_on_target
