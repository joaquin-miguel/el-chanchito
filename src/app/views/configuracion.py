"""'Configuración' page: customize user preferences stored in ``negocio.configuracion``."""

import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from core.config import get_settings
from domain.schemas import DEFAULT_BUDGET_RULE, BudgetRule


def _get_api_client() -> ChanchitoApiClient:
    settings = get_settings()
    return ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
    )


def render_configuracion() -> None:
    """Entrypoint for the 'Configuración' Streamlit page."""
    st.title("⚙️ Configuración")

    flash = st.session_state.pop("flash_settings_success", None)
    if isinstance(flash, str):
        st.success(flash)

    client = _get_api_client()
    try:
        current_rule = client.get_budget_rule()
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
    st.caption(
        "Próximamente en Fase 2: acá también vas a poder elegir la cotización de referencia "
        "en dólares (MEP, Blue u Oficial) desde DolarAPI."
    )
