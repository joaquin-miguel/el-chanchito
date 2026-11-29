"""'Inicio' page: clean 1-screen live monthly dashboard (KPIs, 4-bar chart and installments).

Movement registration forms and history live in 'Movimientos' so this view stays
focused on a quick, zero-scroll financial snapshot of the selected month.
"""

from datetime import date
from typing import Final

import plotly.graph_objects as go
import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import (
    MONTH_NAMES_ES,
    REFERENCE_DOLLAR_SHORT,
    convert_ars_to_usd,
    evaluate_budget_health,
    format_ars,
    format_month_label,
    format_percent,
    format_usd,
    progress_percent,
    usage_percentage,
)
from core.clock import current_month
from core.config import get_settings
from domain.money import HUNDRED, ZERO
from domain.schemas import BudgetRule, MonthlySummary, RatesSnapshot

_COLOR_INCOME: Final = "#2E7D32"
_COLOR_FIXED: Final = "#5C6BC0"
_COLOR_INSTALLMENTS: Final = "#E67E22"
_COLOR_VARIABLE: Final = "#1F6FEB"


def _get_api_client() -> ChanchitoApiClient:
    settings = get_settings()
    return ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
    )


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


def _kpi_card(
    *,
    label: str,
    value: str,
    subtitle: str,
    color: str | None = None,
    extra_caption: str | None = None,
) -> None:
    """Render a bordered KPI card so large numbers never truncate and can be color-coded."""
    with st.container(border=True):
        st.caption(label)
        formatted_value = f":{color}[{value}]" if color else value
        st.markdown(f"### {formatted_value}")
        formatted_sub = f":{color}[{subtitle}]" if color else subtitle
        st.caption(formatted_sub)
        if extra_caption:
            st.caption(extra_caption)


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
) -> None:
    """Render live monthly KPIs, rule alerts, usage progress, 4-bar chart and installments."""
    st.subheader(f"Resumen de {format_month_label(summary.month)}")
    health = evaluate_budget_health(summary, rule)

    col_income, col_committed, col_variable, col_balance = st.columns(4)

    with col_income:
        income_sub = (
            f"+ {format_usd(summary.income_usd)} en USD"
            if summary.income_usd > ZERO
            else "Ingresos totales en ARS"
        )
        _kpi_card(
            label="Ingresos (ARS)",
            value=format_ars(summary.income_ars),
            subtitle=income_sub,
        )

    with col_committed:
        committed_sub = (
            f"{format_percent(health.committed_pct)} del ingreso (tope {rule.committed_pct} %)"
            if health.committed_pct is not None
            else (
                f"Fijos {format_ars(summary.fixed_expenses)} · "
                f"Cuotas {format_ars(summary.installments)}"
            )
        )
        _kpi_card(
            label="Fijos + Cuotas",
            value=format_ars(health.committed_amount),
            subtitle=committed_sub,
            color="red" if health.committed_over_limit else None,
        )

    with col_variable:
        variable_sub = (
            f"{format_percent(health.variable_pct)} del ingreso (tope {rule.variable_pct} %)"
            if health.variable_pct is not None
            else "Gastos diarios del mes"
        )
        _kpi_card(
            label="Variables",
            value=format_ars(summary.variable_expenses),
            subtitle=variable_sub,
            color="red" if health.variable_over_limit else None,
        )

    with col_balance:
        balance_sub = (
            f"{format_percent(health.savings_pct)} del ingreso (meta ≥ {rule.savings_pct} %)"
            if health.savings_pct is not None
            else f"Gastos totales: {format_ars(summary.total_expenses)}"
        )
        balance_color: str | None = None
        if health.savings_on_target:
            balance_color = "green"
        elif summary.balance_ars < ZERO:
            balance_color = "red"
        usd_caption: str | None = None
        if rates is not None and rates.reference_rate is not None:
            usd_equiv = convert_ars_to_usd(summary.balance_ars, rates.reference_rate.sell)
            if usd_equiv is not None:
                ref_short = REFERENCE_DOLLAR_SHORT[rates.reference_type]
                stale_suffix = " · última guardada" if rates.is_stale else ""
                usd_caption = (
                    f"≈ {format_usd(usd_equiv)} "
                    f"({ref_short} {format_ars(rates.reference_rate.sell)}{stale_suffix})"
                )
        _kpi_card(
            label="Sobrante (ARS)",
            value=format_ars(summary.balance_ars),
            subtitle=balance_sub,
            color=balance_color,
            extra_caption=usd_caption,
        )

    st.caption(
        f"Desglose · Fijos: {format_ars(summary.fixed_expenses)} · "
        f"Cuotas: {format_ars(summary.installments)} · "
        f"Variables: {format_ars(summary.variable_expenses)} · "
        f"Total egresos: {format_ars(summary.total_expenses)}"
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

    usage_pct = usage_percentage(summary.total_expenses, summary.income_ars)
    if usage_pct is None:
        st.progress(0, text="Porcentaje usado: — (cargá un ingreso en ARS para calcularlo)")
    else:
        pct_text = format_percent(usage_pct)
        st.progress(progress_percent(usage_pct), text=f"Usaste el {pct_text} de tus ingresos")
        if usage_pct > HUNDRED:
            st.warning(f"Tus egresos totales superan los ingresos del mes ({pct_text}).")

    st.divider()

    # Visual summary + active installments side by side on wide screens.
    if summary.installment_items:
        col_chart, col_installments = st.columns([1.4, 1], vertical_alignment="top")
    else:
        col_chart = st.container()
        col_installments = None

    with col_chart:
        st.markdown("##### Distribución del mes")
        st.plotly_chart(_build_monthly_bars_chart(summary), width="stretch")

    if col_installments is not None:
        with (
            col_installments,
            st.expander(
                f"Cuotas facturadas este mes ({len(summary.installment_items)})",
                expanded=True,
            ),
        ):
            rows = [
                {
                    "Concepto": item.concept,
                    "Categoría": item.category,
                    "Cuota": item.label,
                    "Monto": format_ars(item.amount),
                }
                for item in summary.installment_items
            ]
            st.table(rows)


def render_inicio() -> None:
    """Entrypoint for the 'Inicio' Streamlit page."""
    st.title("🐷 el-chanchito")

    selected_month = _current_year_month_selector(default=current_month())
    client = _get_api_client()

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

    _render_summary(summary, budget_rule, rates_snapshot)
