"""'Movimientos' page: register movements (4 tabs), live remaining balance and history/delete."""

from datetime import date
from typing import Final

import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import (
    MONTH_NAMES_ES,
    format_ars,
    format_month_label,
    format_percent,
    format_usd,
    normalize_decimal_input,
    usage_percentage,
)
from app.views.fixed_expenses_tab import render_fixed_expenses_tab
from app.views.movements_history import render_recent_movements
from core.clock import current_month, today
from core.config import get_settings
from domain.enums import Currency, IncomeType
from domain.installments import MAX_INSTALLMENT_COUNT, MIN_INSTALLMENT_COUNT
from domain.money import ZERO
from domain.schemas import MonthlySummary

_INCOME_KIND_OPTIONS: Final[dict[str, IncomeType]] = {
    "Sueldo": IncomeType.SALARY,
    "Bono": IncomeType.BONUS,
    "Otro": IncomeType.OTHER,
}

_MODE_INTEREST_FREE: Final = "Sin interés"
_MODE_SURCHARGE: Final = "Con recargo (%)"
_MODE_ACTUAL_AMOUNT: Final = "Monto real por cuota"
_PRICING_MODES: Final[tuple[str, ...]] = (
    _MODE_INTEREST_FREE,
    _MODE_SURCHARGE,
    _MODE_ACTUAL_AMOUNT,
)


def _get_api_client() -> ChanchitoApiClient:
    settings = get_settings()
    return ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
    )


def _as_date(value: object, *, fallback: date) -> date:
    return value if isinstance(value, date) else fallback


def _as_optional_date(value: object) -> date | None:
    return value if isinstance(value, date) else None


def _month_and_year_selector(*, key_prefix: str, default: date) -> date:
    """Month + year picker used for installment first-month selection (may cross years)."""
    col_month, col_year = st.columns([2, 1])
    with col_month:
        month_name = st.selectbox(
            "Mes",
            options=list(MONTH_NAMES_ES),
            index=default.month - 1,
            key=f"{key_prefix}_month",
        )
    with col_year:
        years = list(range(default.year - 1, default.year + 6))
        year = st.selectbox(
            "Año",
            options=years,
            index=years.index(default.year),
            key=f"{key_prefix}_year",
        )
    month_number = MONTH_NAMES_ES.index(month_name) + 1
    return date(year, month_number, 1)


def _render_live_balance_strip(summary: MonthlySummary) -> None:
    """Compact live balance strip so the user sees remaining balance right after each entry."""
    usage_pct = usage_percentage(summary.total_expenses, summary.income_ars)
    usage_text = format_percent(usage_pct) if usage_pct is not None else "—"
    balance_color = (
        "green" if summary.balance_ars > ZERO else ("red" if summary.balance_ars < ZERO else "gray")
    )

    with st.container(border=True):
        c_month, c_balance, c_used = st.columns([1.4, 2, 1.4], vertical_alignment="center")
        c_month.markdown(f"**{format_month_label(summary.month)}**")
        c_balance.markdown(
            f"Sobrante en vivo: :{balance_color}[**{format_ars(summary.balance_ars)}**]"
        )
        c_used.caption(f"Usado del ingreso: **{usage_text}**")


def _render_variable_expense_form(client: ChanchitoApiClient, category_names: list[str]) -> None:
    st.caption(
        "Gastos del día a día (supermercado, café, transporte). "
        "Solo monto y categoría son obligatorios."
    )
    with st.form("variable_expense_form", clear_on_submit=True):
        col_amount, col_category = st.columns(2)
        with col_amount:
            amount_raw = st.text_input("Monto (ARS) *", placeholder="Ej. 2500 o 2500,50")
        with col_category:
            category = st.selectbox("Categoría *", options=category_names)

        col_date, col_concept = st.columns([1, 2])
        with col_date:
            occurred_on_raw = st.date_input("Fecha", value=today(), format="DD/MM/YYYY")
        with col_concept:
            concept = st.text_input("Concepto (opcional)", placeholder="Ej. Café con Pablo")

        submitted = st.form_submit_button("Guardar gasto", type="primary")

    if not submitted:
        return

    try:
        amount = normalize_decimal_input(amount_raw)
        created = client.create_variable_expense(
            amount=amount,
            category=category,
            occurred_on=_as_date(occurred_on_raw, fallback=today()),
            concept=concept or None,
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    detail = f" ({created.concept})" if created.concept else ""
    st.session_state["flash_success"] = (
        f"Gasto guardado: {format_ars(created.amount)} en {created.category}{detail}."
    )
    st.rerun()


def _render_income_form(client: ChanchitoApiClient) -> None:
    st.caption(
        "Sueldo, bonos u otros ingresos en ARS o USD. "
        "Los ingresos en ARS son la base para el sobrante y tu regla de presupuesto."
    )
    with st.form("income_form", clear_on_submit=True):
        col_amount, col_currency = st.columns([2, 1])
        with col_amount:
            amount_raw = st.text_input("Monto *", placeholder="Ej. 950000 o 500,00")
        with col_currency:
            currency_value = st.selectbox(
                "Moneda *", options=[Currency.ARS.value, Currency.USD.value]
            )

        col_concept, col_kind = st.columns([2, 1])
        with col_concept:
            concept = st.text_input("Concepto *", placeholder="Ej. Sueldo noviembre")
        with col_kind:
            kind_label = st.selectbox("Tipo *", options=list(_INCOME_KIND_OPTIONS))

        occurred_on_raw = st.date_input("Fecha", value=today(), format="DD/MM/YYYY")
        submitted = st.form_submit_button("Guardar ingreso", type="primary")

    if not submitted:
        return

    try:
        amount = normalize_decimal_input(amount_raw)
        created = client.create_income(
            amount=amount,
            concept=concept,
            kind=_INCOME_KIND_OPTIONS[kind_label],
            currency=Currency(currency_value),
            occurred_on=_as_date(occurred_on_raw, fallback=today()),
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    formatted = (
        format_usd(created.amount)
        if created.currency is Currency.USD
        else format_ars(created.amount)
    )
    st.session_state["flash_success"] = f"Ingreso guardado: {formatted} ({created.concept})."
    st.rerun()


def _render_installment_form(
    client: ChanchitoApiClient,
    category_names: list[str],
    default_month: date,
) -> None:
    st.caption(
        "Compras con tarjeta en cuotas. Se cargan una sola vez y el sistema calcula "
        "automáticamente qué cuota corresponde a cada mes."
    )
    pricing_mode = st.radio(
        "1. Elegí cómo se calcula la financiación *",
        options=list(_PRICING_MODES),
        index=None,
        horizontal=True,
        key="installment_pricing_mode",
    )
    if pricing_mode is None:
        st.info(
            "Seleccioná primero una modalidad (*Sin interés*, *Con recargo (%)* o "
            "*Monto real por cuota*) para completar los detalles de la compra."
        )
        return

    with st.form("installment_form", clear_on_submit=True):
        st.caption(f"2. Detalles de la compra ({pricing_mode})")
        col_concept, col_category = st.columns([2, 1])
        with col_concept:
            concept = st.text_input("Concepto *", placeholder="Ej. Zapatillas")
        with col_category:
            category = st.selectbox("Categoría *", options=category_names)

        col_total, col_count = st.columns([2, 1])
        with col_total:
            total_raw = st.text_input("Monto total (ARS) *", placeholder="Ej. 85000")
        with col_count:
            count = int(
                st.number_input(
                    "Cantidad de cuotas *",
                    min_value=MIN_INSTALLMENT_COUNT,
                    max_value=MAX_INSTALLMENT_COUNT,
                    value=3,
                    step=1,
                )
            )

        st.caption("Mes de impacto de la primera cuota (en el resumen de la tarjeta)")
        first_month = _month_and_year_selector(
            key_prefix="installment_first", default=default_month
        )

        rate_raw = "0"
        actual_raw: str | None = None
        if pricing_mode == _MODE_SURCHARGE:
            rate_raw = st.text_input("Recargo total (%) *", placeholder="Ej. 20 o 12,5")
        elif pricing_mode == _MODE_ACTUAL_AMOUNT:
            actual_raw = st.text_input(
                "Monto real de cada cuota (ARS) *", placeholder="Ej. 17500 o 17500,50"
            )

        purchase_date_raw = st.date_input(
            "Fecha de compra (opcional)", value=None, format="DD/MM/YYYY"
        )
        submitted = st.form_submit_button("Guardar compra en cuotas", type="primary")

    if not submitted:
        return

    try:
        total_amount = normalize_decimal_input(total_raw)
        interest_rate = (
            normalize_decimal_input(rate_raw) if pricing_mode == _MODE_SURCHARGE else "0"
        )
        actual_amount = (
            normalize_decimal_input(actual_raw or "")
            if pricing_mode == _MODE_ACTUAL_AMOUNT
            else None
        )
        created = client.create_installment_purchase(
            concept=concept,
            category=category,
            total_amount=total_amount,
            installment_count=count,
            first_installment_month=first_month,
            interest_rate_pct=interest_rate,
            actual_installment_amount=actual_amount,
            purchase_date=_as_optional_date(purchase_date_raw),
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    st.session_state["flash_success"] = (
        f"Compra en cuotas guardada: {created.concept} · {created.installment_count} cuotas "
        f"(total financiado {format_ars(created.financed_total)}, "
        f"arranca en {format_month_label(created.first_installment_month)})."
    )
    st.rerun()


def render_movimientos() -> None:
    """Entrypoint for the 'Movimientos' Streamlit page."""
    st.title("📝 Movimientos")

    flash = st.session_state.pop("flash_success", None)
    if isinstance(flash, str):
        st.success(flash)

    active_month = current_month()
    client = _get_api_client()

    try:
        summary = client.get_monthly_summary(month=active_month)
        categories = client.get_categories()
        fixed_expenses = client.get_fixed_expenses()
        movements = client.get_movements(month=active_month)
    except ApiClientError as error:
        st.error(str(error))
        st.info("Iniciá la API en otra terminal con: `uv run uvicorn api.main:app --reload`")
        return

    _render_live_balance_strip(summary)

    category_names = [cat.name for cat in categories]
    tab_expense, tab_income, tab_installment, tab_fixed = st.tabs(
        ["Gasto variable", "Ingreso", "Compra en cuotas", "Gastos fijos"]
    )
    with tab_expense:
        _render_variable_expense_form(client, category_names)
    with tab_income:
        _render_income_form(client)
    with tab_installment:
        _render_installment_form(client, category_names, active_month)
    with tab_fixed:
        render_fixed_expenses_tab(client, fixed_expenses, category_names)

    st.divider()
    render_recent_movements(client, active_month, movements)
