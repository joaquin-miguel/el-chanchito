"""Unit tests for Streamlit formatting and input-normalization helpers."""

from datetime import date
from decimal import Decimal

import pytest

from app.formatting import (
    format_ars,
    format_month_label,
    format_usd,
    normalize_decimal_input,
    progress_percent,
    usage_percentage,
)

D = Decimal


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
