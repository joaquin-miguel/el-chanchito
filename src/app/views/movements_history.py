"""Collapsed recent-movements panel inside 'Inicio' with per-row red delete dialogs."""

from datetime import date
from typing import Final

import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import format_ars, format_month_label, format_usd
from domain.enums import Currency
from domain.schemas import MovementItem, MovementKind

_KIND_LABELS: Final[dict[MovementKind, str]] = {
    MovementKind.VARIABLE_EXPENSE: "Gasto",
    MovementKind.INCOME: "Ingreso",
    MovementKind.INSTALLMENT_PURCHASE: "Cuotas",
}


def _format_item_amount(item: MovementItem) -> str:
    formatted = (
        format_usd(item.amount) if item.currency is Currency.USD else format_ars(item.amount)
    )
    return f"+{formatted}" if item.kind is MovementKind.INCOME else f"-{formatted}"


def _delete_item(client: ChanchitoApiClient, item: MovementItem) -> None:
    if item.kind is MovementKind.VARIABLE_EXPENSE:
        client.delete_variable_expense(item.id)
    elif item.kind is MovementKind.INCOME:
        client.delete_income(item.id)
    else:
        client.delete_installment_purchase(item.id)


@st.dialog("Eliminar movimiento")
def _open_delete_dialog(client: ChanchitoApiClient, item: MovementItem) -> None:
    label = item.concept or item.category or _KIND_LABELS[item.kind]
    st.markdown(
        f"¿Eliminar **{label}** ({_format_item_amount(item)}) del "
        f"{item.occurred_on.strftime('%d/%m/%Y')}?"
    )
    if item.kind is MovementKind.INSTALLMENT_PURCHASE:
        st.warning("Esta acción elimina la compra en cuotas completa (todas sus cuotas).")
    else:
        st.caption("Esta acción no se puede deshacer y recalcula el resumen del mes.")

    col_confirm, col_cancel = st.columns(2)
    with col_confirm:
        confirm_clicked = st.button(
            "Eliminar",
            key=f"danger_confirm_delete_{item.kind.value}_{item.id}",
            icon=":material/delete:",
            width="stretch",
        )
    with col_cancel:
        if st.button("Cancelar", width="stretch"):
            st.rerun()

    if not confirm_clicked:
        return

    try:
        _delete_item(client, item)
    except ApiClientError as error:
        st.error(str(error))
        return

    st.session_state["flash_success"] = f"Movimiento eliminado: {label}."
    st.rerun()


def render_recent_movements(
    client: ChanchitoApiClient,
    month: date,
    movements: list[MovementItem],
) -> None:
    """Render a collapsed expander with the month's punctual movements and delete buttons."""
    title = f"Últimos movimientos de {format_month_label(month)} ({len(movements)})"
    with st.expander(title, expanded=False):
        if not movements:
            st.info("Todavía no hay gastos variables, ingresos ni cuotas cargadas en este mes.")
            return

        filter_options: dict[str, MovementKind | None] = {
            "Todos": None,
            "Gastos": MovementKind.VARIABLE_EXPENSE,
            "Ingresos": MovementKind.INCOME,
            "Cuotas": MovementKind.INSTALLMENT_PURCHASE,
        }
        chosen_filter = st.radio(
            "Filtrar por tipo",
            options=list(filter_options),
            horizontal=True,
            label_visibility="collapsed",
            key="recent_movements_filter",
        )
        selected_kind = filter_options[chosen_filter]
        visible = (
            movements
            if selected_kind is None
            else [item for item in movements if item.kind is selected_kind]
        )

        if not visible:
            st.caption("No hay movimientos de ese tipo en este mes.")
            return

        h_date, h_kind, h_desc, h_amount, h_del = st.columns([1.2, 1.0, 3.2, 1.6, 0.7])
        h_date.caption("Fecha")
        h_kind.caption("Tipo")
        h_desc.caption("Detalle")
        h_amount.caption("Monto")
        h_del.caption("")

        for item in visible:
            st.divider()
            c_date, c_kind, c_desc, c_amount, c_del = st.columns(
                [1.2, 1.0, 3.2, 1.6, 0.7], vertical_alignment="center"
            )
            c_date.caption(item.occurred_on.strftime("%d/%m/%Y"))
            c_kind.caption(_KIND_LABELS[item.kind])

            parts = [part for part in (item.concept, item.category, item.detail) if part]
            c_desc.markdown(" · ".join(parts) if parts else "—")

            amount_text = _format_item_amount(item)
            if item.kind is MovementKind.INCOME:
                c_amount.markdown(f":green[**{amount_text}**]")
            else:
                c_amount.markdown(f"**{amount_text}**")

            with c_del:
                if st.button(
                    "",
                    key=f"danger_delete_{item.kind.value}_{item.id}",
                    icon=":material/delete:",
                    help="Eliminar movimiento",
                    width="stretch",
                ):
                    _open_delete_dialog(client, item)
