"""'Análisis' page: interactive Plotly charts sourced from precalculated dbt marts.

Like 'Inicio', this page never imports SQLAlchemy or touches PostgreSQL directly:
every dataset comes from FastAPI's ``/api/v1/analytics/*`` endpoints.
"""

from datetime import date
from decimal import Decimal
from typing import Final

import plotly.graph_objects as go
import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import format_ars, format_month_label, format_usd
from core.config import get_settings
from domain.money import CENT, ZERO
from domain.schemas import (
    CategoryExpenseRow,
    CommittedInstallmentRow,
    SavingsEvolutionRow,
)

_ALL_YEARS_OPTION: Final = "Todos los años"
_ALL_MONTHS_OPTION: Final = "Todo el período seleccionado"

_COLOR_INCOME: Final = "#2E7D32"
_COLOR_EXPENSE: Final = "#E67E22"
_COLOR_SAVINGS: Final = "#1F6FEB"
_COLOR_PAST: Final = "#9E9E9E"


def _get_api_client() -> ChanchitoApiClient:
    settings = get_settings()
    return ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
    )


def _to_plot_value(amount: Decimal) -> float:
    """Convert an already-computed ``Decimal`` for Plotly rendering (never for math)."""
    return float(amount)


def _kpi_card(*, label: str, value: str, subtitle: str, color: str | None = None) -> None:
    with st.container(border=True):
        st.caption(label)
        formatted = f":{color}[{value}]" if color else value
        st.markdown(f"### {formatted}")
        st.caption(subtitle)


def _build_savings_chart(rows: list[SavingsEvolutionRow]) -> go.Figure:
    labels = [format_month_label(r.month) for r in rows]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Ingresos (ARS)",
            x=labels,
            y=[_to_plot_value(r.income_ars) for r in rows],
            customdata=[format_ars(r.income_ars) for r in rows],
            hovertemplate="<b>%{x}</b><br>Ingresos: %{customdata}<extra></extra>",
            marker_color=_COLOR_INCOME,
        )
    )
    fig.add_trace(
        go.Bar(
            name="Egresos totales",
            x=labels,
            y=[_to_plot_value(r.total_expenses) for r in rows],
            customdata=[format_ars(r.total_expenses) for r in rows],
            hovertemplate="<b>%{x}</b><br>Egresos: %{customdata}<extra></extra>",
            marker_color=_COLOR_EXPENSE,
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Capacidad de ahorro",
            x=labels,
            y=[_to_plot_value(r.savings_ars) for r in rows],
            customdata=[format_ars(r.savings_ars) for r in rows],
            hovertemplate="<b>%{x}</b><br>Ahorro: %{customdata}<extra></extra>",
            mode="lines+markers",
            line={"color": _COLOR_SAVINGS, "width": 3},
            marker={"size": 8},
        )
    )
    fig.update_layout(
        barmode="group",
        height=380,
        margin={"l": 20, "r": 20, "t": 20, "b": 40},
        yaxis_title="ARS",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
    )
    return fig


def _build_category_chart(rows: list[CategoryExpenseRow]) -> go.Figure:
    categories = [r.category for r in rows]
    values = [_to_plot_value(r.total_amount) for r in rows]
    formatted = [format_ars(r.total_amount) for r in rows]

    fig = go.Figure(
        go.Bar(
            x=values,
            y=categories,
            orientation="h",
            text=formatted,
            textposition="outside",
            customdata=formatted,
            hovertemplate="<b>%{y}</b><br>Total: %{customdata}<extra></extra>",
            marker_color=_COLOR_SAVINGS,
        )
    )
    fig.update_layout(
        height=max(260, len(rows) * 48 + 80),
        margin={"l": 20, "r": 120, "t": 10, "b": 30},
        xaxis_title="ARS",
        yaxis={"autorange": "reversed"},
    )
    return fig


def _build_installments_chart(rows: list[CommittedInstallmentRow]) -> go.Figure:
    labels = [format_month_label(r.month) for r in rows]
    values = [_to_plot_value(r.committed_amount) for r in rows]
    formatted = [format_ars(r.committed_amount) for r in rows]
    colors = [
        _COLOR_SAVINGS
        if r.is_current_month
        else (_COLOR_EXPENSE if r.is_future_month else _COLOR_PAST)
        for r in rows
    ]
    statuses = [
        "Mes actual" if r.is_current_month else ("Futuro" if r.is_future_month else "Pasado")
        for r in rows
    ]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=values,
            text=formatted,
            textposition="outside",
            marker_color=colors,
            customdata=list(
                zip(formatted, [r.installment_count for r in rows], statuses, strict=True)
            ),
            hovertemplate=(
                "<b>%{x}</b> (%{customdata[2]})<br>"
                "Comprometido: %{customdata[0]}<br>"
                "Cuotas: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        height=340,
        margin={"l": 20, "r": 20, "t": 30, "b": 40},
        yaxis_title="ARS",
        showlegend=False,
    )
    return fig


def render_analisis() -> None:
    """Entrypoint for the 'Análisis' Streamlit page."""
    st.title("📊 Análisis")
    st.caption(
        "Gráficos construidos sobre las tablas precalculadas por **dbt** (`analytics.mart_*`). "
        "Si cargaste movimientos recién, actualizá los marts con "
        "`uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt`."
    )

    client = _get_api_client()
    try:
        all_savings = client.get_savings_evolution()
        committed_installments = client.get_committed_installments()
    except ApiClientError as error:
        if error.status_code == 503:
            st.warning(str(error))
        else:
            st.error(str(error))
            st.info("Iniciá la API en otra terminal con: `uv run uvicorn api.main:app --reload`")
        return

    if not all_savings and not committed_installments:
        st.info(
            "Todavía no hay movimientos en los marts analíticos. Cargá algún movimiento en "
            "**Inicio** y corré `dbt build` para ver los gráficos."
        )
        return

    # Year filter (here the user can explore any year, unlike 'Inicio').
    available_years = sorted({row.month.year for row in all_savings}, reverse=True)
    year_options: list[str] = [_ALL_YEARS_OPTION, *[str(y) for y in available_years]]
    col_year, _spacer = st.columns([1, 3])
    with col_year:
        chosen_year_label = st.selectbox("Período", options=year_options, key="analysis_year")
    selected_year: int | None = (
        None if chosen_year_label == _ALL_YEARS_OPTION else int(chosen_year_label)
    )

    savings_rows = (
        all_savings
        if selected_year is None
        else [row for row in all_savings if row.month.year == selected_year]
    )

    # Top KPI summary for the chosen period.
    total_income_ars = sum((r.income_ars for r in savings_rows), start=ZERO).quantize(CENT)
    total_income_usd = sum((r.income_usd for r in savings_rows), start=ZERO).quantize(CENT)
    total_expenses = sum((r.total_expenses for r in savings_rows), start=ZERO).quantize(CENT)
    total_savings = sum((r.savings_ars for r in savings_rows), start=ZERO).quantize(CENT)
    future_installments = sum(
        (r.committed_amount for r in committed_installments if r.is_future_month),
        start=ZERO,
    ).quantize(CENT)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        sub_inc = (
            f"+ {format_usd(total_income_usd)} en USD"
            if total_income_usd > ZERO
            else f"{len(savings_rows)} mes(es) con datos"
        )
        _kpi_card(
            label="Ingresos del período", value=format_ars(total_income_ars), subtitle=sub_inc
        )
    with c2:
        _kpi_card(
            label="Egresos del período",
            value=format_ars(total_expenses),
            subtitle="Fijos + variables + cuotas",
        )
    with c3:
        savings_color = (
            "green" if total_savings > ZERO else ("red" if total_savings < ZERO else None)
        )
        _kpi_card(
            label="Ahorro acumulado (ARS)",
            value=format_ars(total_savings),
            subtitle="Ingresos menos egresos",
            color=savings_color,
        )
    with c4:
        future_count = sum(r.installment_count for r in committed_installments if r.is_future_month)
        _kpi_card(
            label="Cuotas futuras",
            value=format_ars(future_installments),
            subtitle=f"{future_count} cuota(s) por vencer",
        )

    st.divider()

    # Chart 1: Savings evolution
    st.subheader("¿Cuánto pude ahorrar mes a mes?")
    if savings_rows:
        st.plotly_chart(_build_savings_chart(savings_rows), width="stretch")
    else:
        st.info("No hay movimientos registrados para el año seleccionado.")

    st.divider()

    # Chart 2: Expenses by category (with optional single-month drill-down)
    st.subheader("¿En qué categorías se me va la plata?")
    month_choices: dict[str, date | None] = {_ALL_MONTHS_OPTION: None}
    for row in reversed(savings_rows):
        month_choices[format_month_label(row.month)] = row.month

    col_m_filter, _m_spacer = st.columns([1.2, 2.8])
    with col_m_filter:
        chosen_month_label = st.selectbox(
            "Filtrar categorías por mes",
            options=list(month_choices),
            key="analysis_category_month",
        )
    selected_month = month_choices[chosen_month_label]

    try:
        category_rows = client.get_expenses_by_category(
            year=None if selected_month is not None else selected_year,
            month=selected_month,
        )
    except ApiClientError as error:
        st.error(str(error))
        category_rows = []

    if category_rows:
        st.plotly_chart(_build_category_chart(category_rows), width="stretch")
    else:
        st.info("No hay egresos por categoría para el período seleccionado.")

    st.divider()

    # Chart 3: Committed installments calendar
    st.subheader("¿Cuánto tengo comprometido en cuotas a futuro?")
    if committed_installments:
        st.caption("Azul: mes actual · Naranja: meses futuros · Gris: meses anteriores.")
        st.plotly_chart(_build_installments_chart(committed_installments), width="stretch")
        with st.expander(f"Detalle mensual de cuotas ({len(committed_installments)} meses)"):
            st.table(
                [
                    {
                        "Mes": format_month_label(r.month),
                        "Cuotas": r.installment_count,
                        "Compras": r.purchase_count,
                        "Monto comprometido": format_ars(r.committed_amount),
                    }
                    for r in committed_installments
                ]
            )
    else:
        st.info("No tenés compras en cuotas registradas en los marts.")

    st.divider()
    st.caption(
        "Próximamente (Paso 12 · DolarAPI): gráfico de evolución del ahorro e inversiones en USD."
    )
