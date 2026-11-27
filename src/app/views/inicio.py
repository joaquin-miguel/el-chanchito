"""'Inicio' page: live monthly summary (50/30/20 health) and movement registration forms.

Zero business logic and zero database imports: every read and write goes through
``ChanchitoApiClient`` against the FastAPI backend.
"""

from datetime import date
from typing import Final

import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import (
    MONTH_NAMES_ES,
    evaluate_budget_health,
    format_ars,
    format_month_label,
    format_percent,
    format_usd,
    normalize_decimal_input,
    progress_percent,
    usage_percentage,
)
from core.clock import current_month, today
from core.config import get_settings
from domain.enums import Currency, IncomeType
from domain.installments import MAX_INSTALLMENT_COUNT, MIN_INSTALLMENT_COUNT
from domain.money import HUNDRED, ZERO
from domain.schemas import FixedExpenseRead, MonthlySummary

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


def _kpi_card(
    *,
    label: str,
    value: str,
    subtitle: str,
    color: str | None = None,
) -> None:
    """Render a bordered KPI card so large numbers never truncate and can be color-coded."""
    with st.container(border=True):
        st.caption(label)
        formatted_value = f":{color}[{value}]" if color else value
        st.markdown(f"### {formatted_value}")
        formatted_sub = f":{color}[{subtitle}]" if color else subtitle
        st.caption(formatted_sub)


def _render_summary(summary: MonthlySummary) -> None:
    """Render live monthly KPIs with 50/30/20 colors, progress bar and installments table."""
    st.subheader(f"Resumen de {format_month_label(summary.month)}")
    health = evaluate_budget_health(summary)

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
            f"{format_percent(health.committed_pct)} del ingreso (tope 50 %)"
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
            f"{format_percent(health.variable_pct)} del ingreso (tope 30 %)"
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
            f"{format_percent(health.savings_pct)} del ingreso (meta ≥ 20 %)"
            if health.savings_pct is not None
            else f"Gastos totales: {format_ars(summary.total_expenses)}"
        )
        balance_color: str | None = None
        if health.savings_on_target:
            balance_color = "green"
        elif summary.balance_ars < ZERO:
            balance_color = "red"
        _kpi_card(
            label="Sobrante (ARS)",
            value=format_ars(summary.balance_ars),
            subtitle=balance_sub,
            color=balance_color,
        )

    st.caption(
        f"Desglose · Fijos: {format_ars(summary.fixed_expenses)} · "
        f"Cuotas: {format_ars(summary.installments)} · "
        f"Variables: {format_ars(summary.variable_expenses)} · "
        f"Total egresos: {format_ars(summary.total_expenses)}"
    )

    # 50/30/20 informative banners
    if health.committed_over_limit and health.committed_pct is not None:
        st.error(
            f"Tus gastos fijos y cuotas representan el **{format_percent(health.committed_pct)}** "
            "de tus ingresos (superan el límite recomendado del 50 %)."
        )
    if health.variable_over_limit and health.variable_pct is not None:
        st.error(
            f"Tus gastos variables representan el **{format_percent(health.variable_pct)}** "
            "de tus ingresos (superan el límite recomendado del 30 %)."
        )
    if health.savings_on_target and health.savings_pct is not None:
        st.success(
            f"¡Muy bien! Tu sobrante alcanza el **{format_percent(health.savings_pct)}** "
            "de tus ingresos (cumplís la meta de ahorro del 20 %)."
        )

    usage_pct = usage_percentage(summary.total_expenses, summary.income_ars)
    if usage_pct is None:
        st.progress(0, text="Porcentaje usado: — (cargá un ingreso en ARS para calcularlo)")
    else:
        pct_text = format_percent(usage_pct)
        st.progress(progress_percent(usage_pct), text=f"Usaste el {pct_text} de tus ingresos")
        if usage_pct > HUNDRED:
            st.warning(f"Tus egresos totales superan los ingresos del mes ({pct_text}).")

    if summary.installment_items:
        with st.expander(f"Cuotas facturadas este mes ({len(summary.installment_items)})"):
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
        "Los ingresos en ARS son la base para el sobrante y la regla 50/30/20."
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
    # Step 1: force explicit choice of pricing mode before revealing the form.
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

    # Step 2: form tailored to the chosen pricing mode.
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


def _render_fixed_expenses_tab(
    client: ChanchitoApiClient,
    fixed_expenses: list[FixedExpenseRead],
    category_names: list[str],
) -> None:
    st.caption(
        "Suscripciones, alquiler o servicios recurrentes (sin fecha de fin). "
        "Si cambia el precio, actualizalo acá sin perder el historial de meses anteriores."
    )

    if fixed_expenses:
        rows = [
            {
                "Concepto": item.concept,
                "Categoría": item.category,
                "Monto": format_ars(item.amount),
                "Vigente desde": item.valid_from.strftime("%d/%m/%Y"),
                "Vigente hasta": (
                    item.valid_to.strftime("%d/%m/%Y") if item.valid_to is not None else "Sin fin"
                ),
            }
            for item in fixed_expenses
        ]
        st.table(rows)

        col_update, col_close = st.columns(2)
        open_ended = [item for item in fixed_expenses if item.valid_to is None]

        with col_update:
            st.markdown("##### Actualizar precio")
            if not open_ended:
                st.caption("No hay gastos fijos abiertos (sin fecha de fin) para actualizar.")
            else:
                labels = {
                    f"{item.concept} ({format_ars(item.amount)})": item for item in open_ended
                }
                with st.form("fixed_update_amount_form", clear_on_submit=True):
                    selected_label = st.selectbox("Gasto fijo *", options=list(labels))
                    new_amount_raw = st.text_input(
                        "Nuevo monto (ARS) *", placeholder="Ej. 18500 o 18500,50"
                    )
                    effective_raw = st.date_input(
                        "Vigente desde", value=today(), format="DD/MM/YYYY"
                    )
                    update_submitted = st.form_submit_button("Actualizar monto", type="primary")

                if update_submitted:
                    chosen = labels[selected_label]
                    try:
                        updated = client.update_fixed_expense_amount(
                            chosen.id,
                            new_amount=normalize_decimal_input(new_amount_raw),
                            effective_from=_as_date(effective_raw, fallback=today()),
                        )
                    except (ValueError, ApiClientError) as error:
                        st.error(str(error))
                    else:
                        st.session_state["flash_success"] = (
                            f"Precio actualizado: {updated.concept} → "
                            f"{format_ars(updated.amount)} desde "
                            f"{updated.valid_from.strftime('%d/%m/%Y')}."
                        )
                        st.rerun()

        with col_close:
            st.markdown("##### Dar de baja")
            close_labels = {
                f"{item.concept} ({format_ars(item.amount)})": item for item in fixed_expenses
            }
            with st.form("fixed_close_form", clear_on_submit=True):
                close_label = st.selectbox("Gasto fijo *", options=list(close_labels))
                valid_to_raw = st.date_input(
                    "Último día de vigencia", value=today(), format="DD/MM/YYYY"
                )
                close_submitted = st.form_submit_button("Dar de baja")

            if close_submitted:
                chosen_close = close_labels[close_label]
                try:
                    closed = client.close_fixed_expense(
                        chosen_close.id,
                        valid_to=_as_date(valid_to_raw, fallback=today()),
                    )
                except (ValueError, ApiClientError) as error:
                    st.error(str(error))
                else:
                    end_text = closed.valid_to.strftime("%d/%m/%Y") if closed.valid_to else ""
                    st.session_state["flash_success"] = (
                        f"Gasto fijo dado de baja: {closed.concept} (vigente hasta {end_text})."
                    )
                    st.rerun()

        st.divider()
    else:
        st.info("Todavía no tenés gastos fijos o suscripciones cargadas.")

    st.markdown("##### Nuevo gasto fijo")
    with st.form("fixed_create_form", clear_on_submit=True):
        col_concept, col_category = st.columns([2, 1])
        with col_concept:
            concept = st.text_input("Concepto *", placeholder="Ej. Plan celular, Spotify, Alquiler")
        with col_category:
            category = st.selectbox("Categoría *", options=category_names)

        col_amount, col_from, col_to = st.columns(3)
        with col_amount:
            amount_raw = st.text_input("Monto mensual (ARS) *", placeholder="Ej. 15000")
        with col_from:
            valid_from_raw = st.date_input("Vigente desde", value=today(), format="DD/MM/YYYY")
        with col_to:
            valid_to_raw_new = st.date_input(
                "Vigente hasta (opcional)", value=None, format="DD/MM/YYYY"
            )

        create_submitted = st.form_submit_button("Guardar gasto fijo", type="primary")

    if not create_submitted:
        return

    try:
        created = client.create_fixed_expense(
            concept=concept,
            category=category,
            amount=normalize_decimal_input(amount_raw),
            valid_from=_as_date(valid_from_raw, fallback=today()),
            valid_to=_as_optional_date(valid_to_raw_new),
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    st.session_state["flash_success"] = (
        f"Gasto fijo guardado: {created.concept} ({format_ars(created.amount)}/mes)."
    )
    st.rerun()


def render_inicio() -> None:
    """Entrypoint for the 'Inicio' Streamlit page."""
    st.title("🐷 el-chanchito")

    flash = st.session_state.pop("flash_success", None)
    if isinstance(flash, str):
        st.success(flash)

    selected_month = _current_year_month_selector(default=current_month())
    client = _get_api_client()

    try:
        summary = client.get_monthly_summary(month=selected_month)
        categories = client.get_categories()
        fixed_expenses = client.get_fixed_expenses()
    except ApiClientError as error:
        st.error(str(error))
        st.info("Iniciá la API en otra terminal con: `uv run uvicorn api.main:app --reload`")
        return

    _render_summary(summary)
    st.divider()

    st.subheader("Cargar movimiento")
    category_names = [cat.name for cat in categories]
    tab_expense, tab_income, tab_installment, tab_fixed = st.tabs(
        ["Gasto variable", "Ingreso", "Compra en cuotas", "Gastos fijos"]
    )
    with tab_expense:
        _render_variable_expense_form(client, category_names)
    with tab_income:
        _render_income_form(client)
    with tab_installment:
        _render_installment_form(client, category_names, selected_month)
    with tab_fixed:
        _render_fixed_expenses_tab(client, fixed_expenses, category_names)
