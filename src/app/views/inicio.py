"""'Inicio' page: clean 1-screen live monthly dashboard (KPIs, 4-bar chart and installments).

Movement registration forms and history live in 'Movimientos' so this view stays
focused on a quick, zero-scroll financial snapshot of the selected month.
"""

from datetime import date
from decimal import Decimal
from typing import Final

import plotly.graph_objects as go
import streamlit as st

from app.api_client import ApiClientError
from app.components import get_api_client, render_kpi_card
from app.formatting import (
    MONTH_NAMES_ES,
    REFERENCE_DOLLAR_SHORT,
    consolidate_summary_with_usd,
    convert_ars_to_usd,
    convert_usd_to_ars,
    evaluate_budget_health,
    format_ars,
    format_currency,
    format_month_label,
    format_percent,
    format_usd,
    progress_percent,
    usage_percentage,
)
from core.clock import current_month
from domain.enums import Currency
from domain.money import HUNDRED, ZERO
from domain.schemas import BudgetRule, MonthlySummary, RatesSnapshot

_COLOR_INCOME: Final = "#2E7D32"
_COLOR_FIXED: Final = "#5C6BC0"
_COLOR_INSTALLMENTS: Final = "#E67E22"
_COLOR_VARIABLE: Final = "#1F6FEB"


def _current_year_month_selector(*, default: date) -> date:
    """Month-only picker locked to the current year (other years live in 'Análisis')."""
    col_month, _spacer = st.columns([1, 3])
    with col_month:
        month_name = st.selectbox(
            "Mes",
            options=list(MONTH_NAMES_ES),
            index=default.month - 1,
            key="summary_month",
            label_visibility="collapsed",
        )
    month_number = MONTH_NAMES_ES.index(month_name) + 1
    return date(default.year, month_number, 1)


def _build_monthly_bars_chart(summary: MonthlySummary) -> go.Figure:
    """Compact 4-bar chart comparing Income, Fixed, Installments and Variable for the month."""
    labels = ["Ingresos", "Fijos", "Cuotas", "Variables"]
    amounts = [
        summary.income_ars,
        summary.fixed_expenses,
        summary.installments,
        summary.variable_expenses,
    ]
    formatted = [format_ars(amount) for amount in amounts]
    colors = [_COLOR_INCOME, _COLOR_FIXED, _COLOR_INSTALLMENTS, _COLOR_VARIABLE]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=[float(amount) for amount in amounts],
            text=formatted,
            textposition="outside",
            customdata=formatted,
            hovertemplate="<b>%{x}</b><br>%{customdata}<extra></extra>",
            marker_color=colors,
        )
    )
    fig.update_layout(
        height=320,
        margin={"l": 16, "r": 16, "t": 28, "b": 32},
        yaxis_title="ARS",
        showlegend=False,
    )
    return fig


def _render_summary(
    summary: MonthlySummary,
    rule: BudgetRule,
    rates: RatesSnapshot | None = None,
    *,
    include_usd_in_ars: bool = True,
) -> None:
    """Render live monthly KPIs, rule alerts, usage progress, 4-bar chart and installments."""
    has_usd = (
        summary.income_usd > ZERO
        or summary.fixed_expenses_usd > ZERO
        or summary.installments_usd > ZERO
    )
    raw_sell: Decimal | None = (
        rates.reference_rate.sell
        if rates is not None and rates.reference_rate is not None
        else None
    )
    sell_rate: Decimal | None = raw_sell if raw_sell is not None and raw_sell > ZERO else None
    ref_short = REFERENCE_DOLLAR_SHORT[rates.reference_type] if rates is not None else "USD"

    usd_converted = has_usd and include_usd_in_ars and sell_rate is not None
    effective = (
        consolidate_summary_with_usd(summary, sell_rate)
        if usd_converted and sell_rate is not None
        else summary
    )

    st.subheader(f"Resumen de {format_month_label(effective.month)}")
    if has_usd and include_usd_in_ars and sell_rate is None:
        st.warning("Sin cotización USD disponible ahora; mostrando valores solo en ARS.")

    health = evaluate_budget_health(effective, rule)

    col_income, col_committed, col_variable, col_balance = st.columns(4)

    with col_income:
        if summary.income_usd > ZERO and usd_converted and sell_rate is not None:
            inc_ars_eq = convert_usd_to_ars(summary.income_usd, sell_rate)
            eq_part = f" (≈ {format_ars(inc_ars_eq)} al {ref_short})" if inc_ars_eq else ""
            income_sub = f"Incluye {format_usd(summary.income_usd)}{eq_part}"
        elif summary.income_usd > ZERO:
            income_sub = f"+ {format_usd(summary.income_usd)} en USD (aparte)"
        else:
            income_sub = "Ingresos totales en ARS"
        render_kpi_card(
            label="Ingresos (ARS)",
            value=format_ars(effective.income_ars),
            subtitle=income_sub,
        )

    with col_committed:
        committed_sub = (
            f"{format_percent(health.committed_pct)} del ingreso (tope {rule.committed_pct} %)"
            if health.committed_pct is not None
            else (
                f"Fijos {format_ars(effective.fixed_expenses)} · "
                f"Cuotas {format_ars(effective.installments)}"
            )
        )
        committed_usd = summary.fixed_expenses_usd + summary.installments_usd
        committed_usd_caption: str | None = None
        if committed_usd > ZERO:
            if usd_converted and sell_rate is not None:
                comm_eq = convert_usd_to_ars(committed_usd, sell_rate)
                eq_part = f" (≈ {format_ars(comm_eq)} al {ref_short})" if comm_eq else ""
                committed_usd_caption = f"Incluye {format_usd(committed_usd)}{eq_part}"
            else:
                committed_usd_caption = f"+ {format_usd(committed_usd)} en USD (aparte)"
        render_kpi_card(
            label="Fijos + Cuotas",
            value=format_ars(health.committed_amount),
            subtitle=committed_sub,
            color="red" if health.committed_over_limit else None,
            extra_caption=committed_usd_caption,
        )

    with col_variable:
        variable_sub = (
            f"{format_percent(health.variable_pct)} del ingreso (tope {rule.variable_pct} %)"
            if health.variable_pct is not None
            else "Gastos diarios del mes"
        )
        render_kpi_card(
            label="Variables",
            value=format_ars(effective.variable_expenses),
            subtitle=variable_sub,
            color="red" if health.variable_over_limit else None,
        )

    with col_balance:
        balance_sub = (
            f"{format_percent(health.savings_pct)} del ingreso (meta ≥ {rule.savings_pct} %)"
            if health.savings_pct is not None
            else f"Gastos totales: {format_ars(effective.total_expenses)}"
        )
        balance_color: str | None = None
        if health.savings_on_target:
            balance_color = "green"
        elif effective.balance_ars < ZERO:
            balance_color = "red"
        usd_caption: str | None = None
        if rates is not None and sell_rate is not None:
            usd_equiv = convert_ars_to_usd(effective.balance_ars, sell_rate)
            if usd_equiv is not None:
                stale_suffix = " · última guardada" if rates.is_stale else ""
                usd_caption = (
                    f"≈ {format_usd(usd_equiv)} ({ref_short} {format_ars(sell_rate)}{stale_suffix})"
                )
        render_kpi_card(
            label="Sobrante (ARS)",
            value=format_ars(effective.balance_ars),
            subtitle=balance_sub,
            color=balance_color,
            extra_caption=usd_caption,
        )

    usd_expenses_note = ""
    if summary.fixed_expenses_usd > ZERO or summary.installments_usd > ZERO:
        mode_tag = f"incluidos al {ref_short}" if usd_converted else "aparte"
        usd_expenses_note = (
            f" · USD ({mode_tag}) · Fijos: {format_usd(summary.fixed_expenses_usd)} · "
            f"Cuotas: {format_usd(summary.installments_usd)}"
        )
    st.caption(
        f"Desglose · Fijos: {format_ars(effective.fixed_expenses)} · "
        f"Cuotas: {format_ars(effective.installments)} · "
        f"Variables: {format_ars(effective.variable_expenses)} · "
        f"Total egresos: {format_ars(effective.total_expenses)}{usd_expenses_note}"
    )

    if health.committed_over_limit and health.committed_pct is not None:
        st.error(
            f"Tus gastos fijos y cuotas representan el **{format_percent(health.committed_pct)}** "
            f"de tus ingresos (superan tu límite configurado del {rule.committed_pct} %)."
        )
    if health.variable_over_limit and health.variable_pct is not None:
        st.error(
            f"Tus gastos variables representan el **{format_percent(health.variable_pct)}** "
            f"de tus ingresos (superan tu límite configurado del {rule.variable_pct} %)."
        )
    if health.savings_on_target and health.savings_pct is not None:
        st.success(
            f"¡Muy bien! Tu sobrante alcanza el **{format_percent(health.savings_pct)}** "
            f"de tus ingresos (cumplís tu meta de ahorro del {rule.savings_pct} %)."
        )

    usage_pct = usage_percentage(effective.total_expenses, effective.income_ars)
    if usage_pct is None:
        st.progress(0, text="Porcentaje usado: — (cargá un ingreso para calcularlo)")
    else:
        pct_text = format_percent(usage_pct)
        st.progress(progress_percent(usage_pct), text=f"Usaste el {pct_text} de tus ingresos")
        if usage_pct > HUNDRED:
            st.warning(f"Tus egresos totales superan los ingresos del mes ({pct_text}).")

    st.divider()

    # Visual summary + active installments side by side on wide screens.
    if effective.installment_items:
        col_chart, col_installments = st.columns([1.4, 1], vertical_alignment="top")
    else:
        col_chart = st.container()
        col_installments = None

    with col_chart:
        chart_title = (
            f"##### Distribución del mes (ARS + USD al {ref_short})"
            if usd_converted
            else "##### Distribución del mes"
        )
        st.markdown(chart_title)
        st.plotly_chart(_build_monthly_bars_chart(effective), width="stretch")

    if col_installments is not None:
        with (
            col_installments,
            st.expander(
                f"Cuotas facturadas este mes ({len(effective.installment_items)})",
                expanded=True,
            ),
        ):
            rows = []
            for item in effective.installment_items:
                amount_str = format_currency(item.amount, item.currency.value)
                if item.currency is Currency.USD and usd_converted and sell_rate is not None:
                    ars_eq = convert_usd_to_ars(item.amount, sell_rate)
                    if ars_eq is not None:
                        amount_str = f"{amount_str} (≈ {format_ars(ars_eq)})"
                rows.append(
                    {
                        "Concepto": item.concept,
                        "Categoría": item.category,
                        "Cuota": item.label,
                        "Monto": amount_str,
                    }
                )
            st.table(rows)


def render_inicio() -> None:
    """Entrypoint for the 'Inicio' Streamlit page."""
    st.title("🐷 el-chanchito")

    selected_month = _current_year_month_selector(default=current_month())
    client = get_api_client()

    try:
        summary = client.get_monthly_summary(month=selected_month)
        budget_rule = client.get_budget_rule()
    except ApiClientError as error:
        st.error(str(error))
        st.info("Iniciá la API en otra terminal con: `uv run uvicorn api.main:app --reload`")
        return

    rates_snapshot: RatesSnapshot | None = None
    try:
        rates_snapshot = client.get_rates()
    except ApiClientError:
        rates_snapshot = None

    has_usd = (
        summary.income_usd > ZERO
        or summary.fixed_expenses_usd > ZERO
        or summary.installments_usd > ZERO
    )
    include_usd_in_ars = True
    if has_usd:
        ref_label = (
            REFERENCE_DOLLAR_SHORT[rates_snapshot.reference_type]
            if rates_snapshot is not None
            else "USD"
        )
        include_usd_in_ars = st.toggle(
            f"Incluir USD convertidos a pesos (al {ref_label})",
            value=True,
            key="inicio_include_usd",
        )

    _render_summary(summary, budget_rule, rates_snapshot, include_usd_in_ars=include_usd_in_ars)
