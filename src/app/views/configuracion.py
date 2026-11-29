"""'Configuración' page: customize user preferences stored in ``negocio.configuracion``."""

import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import REFERENCE_DOLLAR_LABELS, format_ars, format_quote_label
from core.config import get_settings
from domain.enums import QuoteCurrency, ReferenceDollarType
from domain.schemas import DEFAULT_BUDGET_RULE, BudgetRule


def _get_api_client() -> ChanchitoApiClient:
    settings = get_settings()
    return ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
    )


def _render_exchange_rates_section(
    client: ChanchitoApiClient,
    current_ref: ReferenceDollarType,
) -> None:
    """Render reference-dollar selector and current exchange rates table."""
    st.subheader("Cotización de referencia (USD)")
    st.caption(
        "Elegí qué cotización de dólar (precio de venta) usa la página Inicio para "
        "valuar tu sobrante mensual en USD."
    )

    options = list(ReferenceDollarType)
    with st.container(border=True):
        col_select, col_save, _spacer = st.columns([2, 1.2, 1.8], vertical_alignment="bottom")
        with col_select:
            selected_ref = st.selectbox(
                "Dólar de referencia",
                options=options,
                index=options.index(current_ref),
                format_func=lambda item: REFERENCE_DOLLAR_LABELS[item],
                key="reference_rate_select",
            )
        with col_save:
            save_ref_clicked = st.button(
                "Guardar referencia",
                type="primary",
                disabled=selected_ref == current_ref,
                width="stretch",
            )

    if save_ref_clicked:
        try:
            saved_ref = client.update_reference_rate(selected_ref)
        except ApiClientError as error:
            st.error(str(error))
            return
        st.session_state["flash_settings_success"] = (
            f"Cotización de referencia guardada: {REFERENCE_DOLLAR_LABELS[saved_ref]}."
        )
        st.rerun()

    col_title, col_refresh = st.columns([3.5, 1.2], vertical_alignment="center")
    with col_title:
        st.markdown("##### Cotizaciones actuales (DolarAPI)")
    with col_refresh:
        force_refresh = st.button("Actualizar ahora", width="stretch")

    try:
        snapshot = client.get_rates(refresh=force_refresh)
    except ApiClientError as error:
        st.warning(str(error))
        return

    if snapshot.is_stale:
        st.warning(
            "DolarAPI no respondió: mostrando la última cotización guardada en la base de datos."
        )

    fetched_label = snapshot.fetched_at.strftime("%d/%m/%Y %H:%M")
    if snapshot.reference_rate is not None:
        st.caption(
            f"Referencia activa: **{REFERENCE_DOLLAR_LABELS[snapshot.reference_type]}** · "
            f"Venta {format_ars(snapshot.reference_rate.sell)} · "
            f"Actualizado {fetched_label}"
        )
    else:
        st.caption(f"Actualizado {fetched_label}")

    rows = []
    for rate in snapshot.rates:
        label = format_quote_label(rate.currency, rate.kind)
        if rate.currency == QuoteCurrency.USD.value and rate.kind == snapshot.reference_type.value:
            label = f"{label} (referencia)"
        rows.append(
            {
                "Cotización": label,
                "Compra": format_ars(rate.buy) if rate.buy is not None else "—",
                "Venta": format_ars(rate.sell),
                "Fecha": rate.quoted_on.strftime("%d/%m/%Y"),
            }
        )
    st.table(rows)


def render_configuracion() -> None:
    """Entrypoint for the 'Configuración' Streamlit page."""
    st.title("⚙️ Configuración")

    flash = st.session_state.pop("flash_settings_success", None)
    if isinstance(flash, str):
        st.success(flash)

    client = _get_api_client()
    try:
        current_rule = client.get_budget_rule()
        current_ref = client.get_reference_rate()
    except ApiClientError as error:
        st.error(str(error))
        st.info("Iniciá la API en otra terminal con: `uv run uvicorn api.main:app --reload`")
        return

    st.subheader("Regla de distribución del ingreso")
    st.caption(
        "Definí los porcentajes que usa la página Inicio para los semáforos y alertas "
        "(por defecto 50 / 30 / 20). Los tres valores deben sumar exactamente 100 %."
    )

    with st.container(border=True):
        col_committed, col_variable, col_savings = st.columns(3)
        with col_committed:
            committed_pct = int(
                st.number_input(
                    "Fijos + Cuotas (%)",
                    min_value=0,
                    max_value=100,
                    value=current_rule.committed_pct,
                    step=1,
                    help="Si tus gastos fijos + cuotas superan este porcentaje, se marca en rojo.",
                )
            )
        with col_variable:
            variable_pct = int(
                st.number_input(
                    "Variables (%)",
                    min_value=0,
                    max_value=100,
                    value=current_rule.variable_pct,
                    step=1,
                    help="Si tus gastos variables superan este porcentaje, se marca en rojo.",
                )
            )
        with col_savings:
            savings_pct = int(
                st.number_input(
                    "Sobrante / Ahorro (%)",
                    min_value=0,
                    max_value=100,
                    value=current_rule.savings_pct,
                    step=1,
                    help="Si tu sobrante iguala o supera este porcentaje, se marca en verde.",
                )
            )

        total = committed_pct + variable_pct + savings_pct
        if total == 100:
            st.markdown(":green[**Suma total: 100 % ✓**]")
        else:
            diff = 100 - total
            hint = f"faltan {diff} %" if diff > 0 else f"sobran {-diff} %"
            st.markdown(f":red[**Suma total: {total} % ({hint}) — debe ser exactamente 100 %**]")

        col_save, col_reset, _spacer = st.columns([1.2, 1.4, 2.4])
        with col_save:
            save_clicked = st.button(
                "Guardar regla",
                type="primary",
                disabled=total != 100,
                width="stretch",
            )
        with col_reset:
            reset_clicked = st.button(
                "Restaurar 50 / 30 / 20",
                disabled=current_rule == DEFAULT_BUDGET_RULE,
                width="stretch",
            )

    if save_clicked:
        try:
            saved = client.update_budget_rule(
                BudgetRule(
                    committed_pct=committed_pct,
                    variable_pct=variable_pct,
                    savings_pct=savings_pct,
                )
            )
        except (ValueError, ApiClientError) as error:
            st.error(str(error))
            return
        st.session_state["flash_settings_success"] = (
            f"Regla guardada: {saved.committed_pct} / {saved.variable_pct} / {saved.savings_pct}."
        )
        st.rerun()

    if reset_clicked:
        try:
            client.update_budget_rule(DEFAULT_BUDGET_RULE)
        except ApiClientError as error:
            st.error(str(error))
            return
        st.session_state["flash_settings_success"] = "Regla restaurada a 50 / 30 / 20."
        st.rerun()

    st.divider()
    _render_exchange_rates_section(client, current_ref)
