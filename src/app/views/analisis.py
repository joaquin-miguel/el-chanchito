"""'Análisis' page: zero-scroll 1-screen Tableau-style interactive BI dashboard.

Reads precalculated dbt marts exclusively through FastAPI (`/api/v1/analytics/*`),
combines pre-app historical Excel totals with detailed app months, and supports
instant interactive switching across years, ranges, views and ARS / USD display.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

import plotly.graph_objects as go
import streamlit as st

from app.api_client import ApiClientError
from app.components import get_api_client, render_kpi_card
from app.formatting import (
    REFERENCE_DOLLAR_SHORT,
    convert_ars_to_usd,
    format_ars,
    format_month_label,
    format_percent,
    format_usd,
)
from domain.money import CENT, HUNDRED, ZERO
from domain.schemas import (
    CategoryExpenseRow,
    CommittedInstallmentRow,
    MonthlyExpenseHistoryRow,
    RatesSnapshot,
    SavingsEvolutionRow,
)

_ALL_YEARS: Final = "Todos"
_RANGE_OPTIONS: Final[list[str]] = ["6M", "12M", "Todo"]
_CURRENCY_OPTIONS: Final[list[str]] = ["ARS", "USD"]
_VIEW_HISTORY: Final = "Gasto histórico"
_VIEW_SAVINGS: Final = "Ahorro mensual"
_VIEW_COMPOSITION: Final = "Composición"
_VIEW_OPTIONS: Final[list[str]] = [_VIEW_HISTORY, _VIEW_SAVINGS, _VIEW_COMPOSITION]
_COMP_MODES: Final[list[str]] = ["Monto", "%"]

_COLOR_APP: Final = "#1F6FEB"
_COLOR_EXCEL: Final = "#64748B"
_COLOR_AVG: Final = "#E67E22"
_COLOR_INCOME: Final = "#2E7D32"
_COLOR_FIXED: Final = "#5C6BC0"
_COLOR_INSTALLMENTS: Final = "#E67E22"
_COLOR_VARIABLE: Final = "#1F6FEB"
_COLOR_PAST: Final = "#9E9E9E"

_COMPACT_DASHBOARD_CSS: Final = """
<style>
.block-container {
    padding-top: 1.5rem !important;
    padding-bottom: 0.75rem !important;
}
</style>
"""


def _short_month(month: date) -> str:
    """Compact month label for dense charts (e.g. ``Nov 26``)."""
    return f"{format_month_label(month)[:3]} {str(month.year)[2:]}"


def _convert_value(amount_ars: Decimal, *, usd_sell: Decimal | None) -> Decimal:
    """Convert ARS to USD with exact ``Decimal`` math when ``usd_sell`` is active."""
    if usd_sell is None:
        return amount_ars.quantize(CENT, rounding=ROUND_HALF_UP)
    converted = convert_ars_to_usd(amount_ars, usd_sell)
    return converted if converted is not None else ZERO.quantize(CENT)


def _format_money(amount: Decimal, *, in_usd: bool) -> str:
    return format_usd(amount) if in_usd else format_ars(amount)


def _slice_by_range[T](rows: list[T], range_key: str) -> list[T]:
    if range_key == "6M":
        return rows[-6:]
    if range_key == "12M":
        return rows[-12:]
    return rows


def _build_history_chart(
    rows: list[MonthlyExpenseHistoryRow],
    *,
    usd_sell: Decimal | None,
) -> go.Figure:
    in_usd = usd_sell is not None
    y_title = "USD" if in_usd else "ARS"
    labels = [_short_month(r.month) for r in rows]
    full_labels = [format_month_label(r.month) for r in rows]

    totals = [_convert_value(r.total_expense, usd_sell=usd_sell) for r in rows]
    avgs = [_convert_value(r.moving_avg_3m, usd_sell=usd_sell) for r in rows]
    formatted_totals = [_format_money(v, in_usd=in_usd) for v in totals]
    formatted_avgs = [_format_money(v, in_usd=in_usd) for v in avgs]
    mom_labels = [
        (
            f"+{format_percent(r.mom_change_pct)}"
            if r.mom_change_pct > ZERO
            else format_percent(r.mom_change_pct)
        )
        if r.mom_change_pct is not None
        else "—"
        for r in rows
    ]

    fig = go.Figure()
    for source_key, display_name, color in (
        ("excel", "Histórico Excel", _COLOR_EXCEL),
        ("app", "Registrado en app", _COLOR_APP),
    ):
        indices = [i for i, r in enumerate(rows) if r.source == source_key]
        if not indices:
            continue
        fig.add_trace(
            go.Bar(
                name=display_name,
                x=[labels[i] for i in indices],
                y=[float(totals[i]) for i in indices],
                customdata=[(full_labels[i], formatted_totals[i], mom_labels[i]) for i in indices],
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Gasto: %{customdata[1]}<br>"
                    "vs. mes ant.: %{customdata[2]}<extra></extra>"
                ),
                marker_color=color,
            )
        )

    fig.add_trace(
        go.Scatter(
            name="Promedio móvil 3M",
            x=labels,
            y=[float(v) for v in avgs],
            customdata=list(zip(full_labels, formatted_avgs, strict=True)),
            hovertemplate="<b>%{customdata[0]}</b><br>Prom. 3M: %{customdata[1]}<extra></extra>",
            mode="lines+markers",
            line={"color": _COLOR_AVG, "width": 2.5},
            marker={"size": 6},
        )
    )
    fig.update_layout(
        barmode="overlay",
        height=390,
        margin={"l": 12, "r": 12, "t": 12, "b": 28},
        yaxis_title=y_title,
        xaxis={"categoryorder": "array", "categoryarray": labels},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
    )
    return fig


def _build_savings_chart(
    rows: list[SavingsEvolutionRow],
    *,
    usd_sell: Decimal | None,
) -> go.Figure:
    in_usd = usd_sell is not None
    y_title = "USD" if in_usd else "ARS"
    labels = [_short_month(r.month) for r in rows]
    incomes = [_convert_value(r.income_ars, usd_sell=usd_sell) for r in rows]
    expenses = [_convert_value(r.total_expenses, usd_sell=usd_sell) for r in rows]
    savings = [_convert_value(r.savings_ars, usd_sell=usd_sell) for r in rows]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Ingresos",
            x=labels,
            y=[float(v) for v in incomes],
            customdata=[_format_money(v, in_usd=in_usd) for v in incomes],
            hovertemplate="<b>%{x}</b><br>Ingresos: %{customdata}<extra></extra>",
            marker_color=_COLOR_INCOME,
        )
    )
    fig.add_trace(
        go.Bar(
            name="Egresos",
            x=labels,
            y=[float(v) for v in expenses],
            customdata=[_format_money(v, in_usd=in_usd) for v in expenses],
            hovertemplate="<b>%{x}</b><br>Egresos: %{customdata}<extra></extra>",
            marker_color=_COLOR_AVG,
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Ahorro",
            x=labels,
            y=[float(v) for v in savings],
            customdata=[_format_money(v, in_usd=in_usd) for v in savings],
            hovertemplate="<b>%{x}</b><br>Ahorro: %{customdata}<extra></extra>",
            mode="lines+markers",
            line={"color": _COLOR_APP, "width": 3},
            marker={"size": 7},
        )
    )
    fig.update_layout(
        barmode="group",
        height=390,
        margin={"l": 12, "r": 12, "t": 12, "b": 28},
        yaxis_title=y_title,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
    )
    return fig


def _build_composition_chart(
    rows: list[SavingsEvolutionRow],
    *,
    usd_sell: Decimal | None,
    as_percent: bool,
) -> go.Figure:
    in_usd = usd_sell is not None
    labels = [_short_month(r.month) for r in rows]

    def _series(values: list[Decimal], totals: list[Decimal]) -> tuple[list[float], list[str]]:
        if as_percent:
            pcts = [
                (v * HUNDRED / t).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
                if t > ZERO
                else Decimal("0.0")
                for v, t in zip(values, totals, strict=True)
            ]
            return [float(p) for p in pcts], [format_percent(p) for p in pcts]
        converted = [_convert_value(v, usd_sell=usd_sell) for v in values]
        return [float(v) for v in converted], [_format_money(v, in_usd=in_usd) for v in converted]

    totals = [r.total_expenses for r in rows]
    fixed_y, fixed_txt = _series([r.fixed_expenses for r in rows], totals)
    inst_y, inst_txt = _series([r.installments for r in rows], totals)
    var_y, var_txt = _series([r.variable_expenses for r in rows], totals)

    fig = go.Figure()
    for name, y_vals, custom, color in (
        ("Fijos", fixed_y, fixed_txt, _COLOR_FIXED),
        ("Cuotas", inst_y, inst_txt, _COLOR_INSTALLMENTS),
        ("Variables", var_y, var_txt, _COLOR_VARIABLE),
    ):
        fig.add_trace(
            go.Bar(
                name=name,
                x=labels,
                y=y_vals,
                customdata=custom,
                hovertemplate=f"<b>%{{x}}</b><br>{name}: %{{customdata}}<extra></extra>",
                marker_color=color,
            )
        )
    fig.update_layout(
        barmode="stack",
        height=390,
        margin={"l": 12, "r": 12, "t": 12, "b": 28},
        yaxis_title="%" if as_percent else ("USD" if in_usd else "ARS"),
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
    )
    return fig


def _build_category_chart(
    rows: list[CategoryExpenseRow],
    *,
    usd_sell: Decimal | None,
) -> go.Figure:
    in_usd = usd_sell is not None
    top_rows = rows[:7]
    categories = [r.category for r in top_rows]
    converted = [_convert_value(r.total_amount, usd_sell=usd_sell) for r in top_rows]
    formatted = [_format_money(v, in_usd=in_usd) for v in converted]

    fig = go.Figure(
        go.Bar(
            x=[float(v) for v in converted],
            y=categories,
            orientation="h",
            text=formatted,
            textposition="outside",
            customdata=formatted,
            hovertemplate="<b>%{y}</b><br>%{customdata}<extra></extra>",
            marker_color=_COLOR_APP,
        )
    )
    fig.update_layout(
        height=175,
        margin={"l": 8, "r": 85, "t": 6, "b": 18},
        xaxis={"showticklabels": False},
        yaxis={"autorange": "reversed"},
    )
    return fig


def _build_installments_chart(
    rows: list[CommittedInstallmentRow],
    *,
    usd_sell: Decimal | None,
) -> go.Figure:
    in_usd = usd_sell is not None
    labels = [_short_month(r.month) for r in rows]
    converted = [_convert_value(r.committed_amount, usd_sell=usd_sell) for r in rows]
    formatted = [_format_money(v, in_usd=in_usd) for v in converted]
    colors = [
        _COLOR_APP
        if r.is_current_month
        else (_COLOR_INSTALLMENTS if r.is_future_month else _COLOR_PAST)
        for r in rows
    ]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=[float(v) for v in converted],
            marker_color=colors,
            customdata=list(zip(formatted, [r.installment_count for r in rows], strict=True)),
            hovertemplate=(
                "<b>%{x}</b><br>Comprometido: %{customdata[0]}<br>"
                "Cuotas: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        height=175,
        margin={"l": 8, "r": 8, "t": 6, "b": 24},
        yaxis_title="USD" if in_usd else "ARS",
        showlegend=False,
    )
    return fig


def render_analisis() -> None:
    """Entrypoint for the 1-screen Tableau-style 'Análisis' dashboard."""
    st.markdown(_COMPACT_DASHBOARD_CSS, unsafe_allow_html=True)

    client = get_api_client()
    try:
        all_history = client.get_monthly_expenses_history(include_excel=True)
        all_savings = client.get_savings_evolution()
        committed_installments = client.get_committed_installments()
    except ApiClientError as error:
        if error.status_code == 503:
            st.warning(str(error))
        else:
            st.error(str(error))
            st.info("Iniciá la API en otra terminal con: `uv run uvicorn api.main:app --reload`")
        return

    rates_snapshot: RatesSnapshot | None = None
    try:
        rates_snapshot = client.get_rates()
    except ApiClientError:
        rates_snapshot = None

    if not all_history and not all_savings and not committed_installments:
        st.title("📊 Análisis")
        st.info(
            "Todavía no hay datos en los marts analíticos. Cargá movimientos en **Movimientos** "
            "y corré `uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt`."
        )
        return

    # -------------------------------------------------------------------------
    # Top Bar: Title + Dynamic Slicer Pills (Year, Range, Currency, Excel)
    # -------------------------------------------------------------------------
    years_set = {r.month.year for r in all_history} | {r.month.year for r in all_savings}
    year_options = [_ALL_YEARS, *[str(y) for y in sorted(years_set, reverse=True)]]

    col_title, col_year, col_range, col_curr, col_excel = st.columns(
        [1.5, 1.3, 1.2, 0.9, 1.1], vertical_alignment="center"
    )
    with col_title:
        st.markdown("### 📊 Análisis")
    with col_year:
        chosen_year = (
            st.segmented_control(
                "Año",
                options=year_options,
                default=_ALL_YEARS,
                key="bi_year",
                label_visibility="collapsed",
            )
            or _ALL_YEARS
        )
    with col_range:
        chosen_range = (
            st.segmented_control(
                "Rango",
                options=_RANGE_OPTIONS,
                default="Todo",
                key="bi_range",
                label_visibility="collapsed",
            )
            or "Todo"
        )
    with col_curr:
        chosen_currency = (
            st.segmented_control(
                "Moneda",
                options=_CURRENCY_OPTIONS,
                default="ARS",
                key="bi_currency",
                label_visibility="collapsed",
            )
            or "ARS"
        )
    with col_excel:
        include_excel = st.toggle("Histórico Excel", value=True, key="bi_include_excel")

    selected_year: int | None = None if chosen_year == _ALL_YEARS else int(chosen_year)

    usd_sell: Decimal | None = None
    if chosen_currency == "USD":
        if rates_snapshot is not None and rates_snapshot.reference_rate is not None:
            usd_sell = rates_snapshot.reference_rate.sell
            ref_short = REFERENCE_DOLLAR_SHORT[rates_snapshot.reference_type]
            st.caption(
                f"Mostrando equivalentes en **USD** al dólar de referencia **{ref_short}** "
                f"({format_ars(usd_sell)})."
            )
        else:
            st.warning("No hay cotización USD disponible ahora; mostrando valores en ARS.")

    in_usd = usd_sell is not None

    # Apply interactive filters consistently across every widget.
    filtered_history = [
        r
        for r in all_history
        if (selected_year is None or r.month.year == selected_year)
        and (include_excel or r.source == "app")
    ]
    filtered_history = _slice_by_range(filtered_history, chosen_range)

    filtered_savings = [
        r for r in all_savings if selected_year is None or r.month.year == selected_year
    ]
    filtered_savings = _slice_by_range(filtered_savings, chosen_range)

    # -------------------------------------------------------------------------
    # Compact 4-KPI Strip
    # -------------------------------------------------------------------------
    k1, k2, k3, k4 = st.columns(4)

    with k1:
        if filtered_history:
            avg_ars = (
                sum((r.total_expense for r in filtered_history), start=ZERO)
                / Decimal(len(filtered_history))
            ).quantize(CENT, rounding=ROUND_HALF_UP)
            avg_val = _format_money(_convert_value(avg_ars, usd_sell=usd_sell), in_usd=in_usd)
            avg_sub = f"Promedio de {len(filtered_history)} mes(es)"
        else:
            avg_val = "—"
            avg_sub = "Sin egresos en el filtro"
        render_kpi_card(
            label="Gasto promedio / mes",
            value=avg_val,
            subtitle=avg_sub,
            color_subtitle=False,
        )

    with k2:
        if filtered_history:
            latest = filtered_history[-1]
            latest_val = _format_money(
                _convert_value(latest.total_expense, usd_sell=usd_sell), in_usd=in_usd
            )
            if latest.mom_change_pct is not None:
                sign = "+" if latest.mom_change_pct > ZERO else ""
                mom_sub = (
                    f"{format_month_label(latest.month)} · "
                    f"{sign}{format_percent(latest.mom_change_pct)} vs ant."
                )
                mom_color: str | None = (
                    "red"
                    if latest.mom_change_pct > ZERO
                    else ("green" if latest.mom_change_pct < ZERO else None)
                )
            else:
                mom_sub = format_month_label(latest.month)
                mom_color = None
        else:
            latest_val, mom_sub, mom_color = "—", "Sin datos", None
        render_kpi_card(
            label="Último mes registrado",
            value=latest_val,
            subtitle=mom_sub,
            color=mom_color,
        )

    with k3:
        if filtered_savings:
            tot_sav_ars = sum((r.savings_ars for r in filtered_savings), start=ZERO).quantize(CENT)
            tot_inc_ars = sum((r.income_ars for r in filtered_savings), start=ZERO).quantize(CENT)
            sav_val = _format_money(_convert_value(tot_sav_ars, usd_sell=usd_sell), in_usd=in_usd)
            if tot_inc_ars > ZERO:
                rate = (tot_sav_ars * HUNDRED / tot_inc_ars).quantize(
                    Decimal("0.1"), rounding=ROUND_HALF_UP
                )
                sav_sub = f"Tasa media {format_percent(rate)} ({len(filtered_savings)} mes/es)"
            else:
                sav_sub = f"{len(filtered_savings)} mes(es) en app"
            sav_color: str | None = (
                "green" if tot_sav_ars > ZERO else ("red" if tot_sav_ars < ZERO else None)
            )
        else:
            sav_val, sav_sub, sav_color = "—", "Cargá ingresos/gastos en la app", None
        render_kpi_card(
            label="Ahorro acumulado (app)",
            value=sav_val,
            subtitle=sav_sub,
            color=sav_color,
            color_subtitle=False,
        )

    with k4:
        future_ars = sum(
            (r.committed_amount for r in committed_installments if r.is_future_month),
            start=ZERO,
        ).quantize(CENT)
        future_cnt = sum(r.installment_count for r in committed_installments if r.is_future_month)
        render_kpi_card(
            label="Cuotas futuras",
            value=_format_money(_convert_value(future_ars, usd_sell=usd_sell), in_usd=in_usd),
            subtitle=f"{future_cnt} cuota(s) por vencer",
            color_subtitle=False,
        )

    # -------------------------------------------------------------------------
    # Main Asymmetric Tableau Canvas (Left Protagonist + Right 2 Lateral Cards)
    # -------------------------------------------------------------------------
    col_main, col_side = st.columns([1.65, 1], vertical_alignment="top")

    with col_main, st.container(border=True):
        c_view, c_comp_mode = st.columns([2.6, 1], vertical_alignment="center")
        with c_view:
            active_view = (
                st.segmented_control(
                    "Vista principal",
                    options=_VIEW_OPTIONS,
                    default=_VIEW_HISTORY,
                    key="bi_main_view",
                    label_visibility="collapsed",
                )
                or _VIEW_HISTORY
            )
        comp_as_pct = False
        with c_comp_mode:
            if active_view == _VIEW_COMPOSITION:
                comp_mode = (
                    st.segmented_control(
                        "Modo",
                        options=_COMP_MODES,
                        default="Monto",
                        key="bi_comp_mode",
                        label_visibility="collapsed",
                    )
                    or "Monto"
                )
                comp_as_pct = comp_mode == "%"

        if active_view == _VIEW_HISTORY:
            if filtered_history:
                st.plotly_chart(
                    _build_history_chart(filtered_history, usd_sell=usd_sell),
                    width="stretch",
                )
            else:
                st.info("No hay gastos para el filtro seleccionado.")
        elif active_view == _VIEW_SAVINGS:
            if filtered_savings:
                st.plotly_chart(
                    _build_savings_chart(filtered_savings, usd_sell=usd_sell),
                    width="stretch",
                )
            else:
                st.info(
                    "Esta vista requiere meses con ingresos y egresos cargados en la app "
                    "(el histórico de Excel solo contiene gasto total)."
                )
        else:
            if filtered_savings:
                st.plotly_chart(
                    _build_composition_chart(
                        filtered_savings, usd_sell=usd_sell, as_percent=comp_as_pct
                    ),
                    width="stretch",
                )
            else:
                st.info(
                    "Cargá gastos fijos, variables o cuotas en **Movimientos** y corré `dbt build` "
                    "para ver la composición mensual."
                )

    with col_side:
        with st.container(border=True):
            c_cat_title, c_cat_month = st.columns([1.3, 1], vertical_alignment="center")
            with c_cat_title:
                st.markdown("**Gasto por categoría**")
            month_map: dict[str, date | None] = {"Período": None}
            for row in reversed(filtered_savings):
                month_map[_short_month(row.month)] = row.month
            with c_cat_month:
                picked_month_label = st.selectbox(
                    "Mes",
                    options=list(month_map),
                    key="bi_cat_month",
                    label_visibility="collapsed",
                )
            picked_month = month_map[picked_month_label]

            try:
                cat_rows = client.get_expenses_by_category(
                    year=None if picked_month is not None else selected_year,
                    month=picked_month,
                )
            except ApiClientError:
                cat_rows = []

            if cat_rows:
                st.plotly_chart(
                    _build_category_chart(cat_rows, usd_sell=usd_sell),
                    width="stretch",
                )
            else:
                st.caption(
                    "Sin gastos por categoría en la app todavía (los meses del Excel no tienen "
                    "apertura por categoría)."
                )

        with st.container(border=True):
            st.markdown("**Cuotas comprometidas**")
            if committed_installments:
                st.plotly_chart(
                    _build_installments_chart(committed_installments, usd_sell=usd_sell),
                    width="stretch",
                )
            else:
                st.caption("Sin compras en cuotas activas o futuras en los marts.")
