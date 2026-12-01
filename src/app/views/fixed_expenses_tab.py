"""'Gastos fijos' tab inside 'Inicio': clean list + per-row actions opening ``st.dialog`` modals."""

import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.components import as_date, as_optional_date
from app.formatting import format_currency, normalize_decimal_input
from core.clock import today
from domain.enums import Currency
from domain.schemas import FixedExpenseRead


@st.dialog("Nuevo gasto fijo")
def _open_create_dialog(client: ChanchitoApiClient, category_names: list[str]) -> None:
    concept = st.text_input("Concepto *", placeholder="Ej. Plan celular, Spotify, Alquiler")
    category = st.selectbox("Categoría *", options=category_names)

    col_amount, col_curr = st.columns([2, 1])
    with col_amount:
        amount_raw = st.text_input("Monto mensual *", placeholder="Ej. 15000 o 9,99")
    with col_curr:
        currency_value = st.selectbox("Moneda *", options=[Currency.ARS.value, Currency.USD.value])

    col_from, col_to = st.columns(2)
    with col_from:
        valid_from_raw = st.date_input("Vigente desde", value=today(), format="DD/MM/YYYY")
    with col_to:
        valid_to_raw = st.date_input("Vigente hasta (opcional)", value=None, format="DD/MM/YYYY")

    col_save, col_cancel = st.columns(2)
    with col_save:
        save_clicked = st.button("Guardar gasto fijo", type="primary", width="stretch")
    with col_cancel:
        if st.button("Cancelar", width="stretch"):
            st.rerun()

    if not save_clicked:
        return

    try:
        created = client.create_fixed_expense(
            concept=concept,
            category=category,
            amount=normalize_decimal_input(amount_raw),
            currency=Currency(currency_value),
            valid_from=as_date(valid_from_raw, fallback=today()),
            valid_to=as_optional_date(valid_to_raw),
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    formatted = format_currency(created.amount, created.currency.value)
    st.session_state["flash_success"] = f"Gasto fijo guardado: {created.concept} ({formatted}/mes)."
    st.rerun()


@st.dialog("Actualizar precio")
def _open_update_dialog(client: ChanchitoApiClient, item: FixedExpenseRead) -> None:
    current_fmt = format_currency(item.amount, item.currency.value)
    st.markdown(
        f"**{item.concept}** ({item.category})  \n"
        f"Monto actual: **{current_fmt}** "
        f"(vigente desde {item.valid_from.strftime('%d/%m/%Y')})"
    )
    st.caption("Se conserva el precio anterior en los meses pasados sin pisar el historial.")

    new_amount_raw = st.text_input(
        f"Nuevo monto ({item.currency.value}) *", placeholder="Ej. 18500 o 12,99"
    )
    effective_raw = st.date_input("Vigente desde", value=today(), format="DD/MM/YYYY")

    col_save, col_cancel = st.columns(2)
    with col_save:
        save_clicked = st.button("Actualizar monto", type="primary", width="stretch")
    with col_cancel:
        if st.button("Cancelar", width="stretch"):
            st.rerun()

    if not save_clicked:
        return

    try:
        updated = client.update_fixed_expense_amount(
            item.id,
            new_amount=normalize_decimal_input(new_amount_raw),
            effective_from=as_date(effective_raw, fallback=today()),
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    updated_fmt = format_currency(updated.amount, updated.currency.value)
    st.session_state["flash_success"] = (
        f"Precio actualizado: {updated.concept} → {updated_fmt} "
        f"desde {updated.valid_from.strftime('%d/%m/%Y')}."
    )
    st.rerun()


@st.dialog("Dar de baja gasto fijo")
def _open_close_dialog(client: ChanchitoApiClient, item: FixedExpenseRead) -> None:
    st.markdown(
        f"¿Dar de baja **{item.concept}** "
        f"({format_currency(item.amount, item.currency.value)}/mes)?  \n"
        "Los meses anteriores conservan su historial; desde el mes siguiente deja de contarse."
    )
    valid_to_raw = st.date_input("Último día de vigencia", value=today(), format="DD/MM/YYYY")

    col_confirm, col_cancel = st.columns(2)
    with col_confirm:
        confirm_clicked = st.button(
            "Dar de baja",
            key=f"danger_confirm_close_{item.id}",
            icon=":material/delete:",
            width="stretch",
        )
    with col_cancel:
        if st.button("Cancelar", width="stretch"):
            st.rerun()

    if not confirm_clicked:
        return

    try:
        closed = client.close_fixed_expense(
            item.id,
            valid_to=as_date(valid_to_raw, fallback=today()),
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    end_text = closed.valid_to.strftime("%d/%m/%Y") if closed.valid_to else ""
    st.session_state["flash_success"] = (
        f"Gasto fijo dado de baja: {closed.concept} (vigente hasta {end_text})."
    )
    st.rerun()


def render_fixed_expenses_tab(
    client: ChanchitoApiClient,
    fixed_expenses: list[FixedExpenseRead],
    category_names: list[str],
) -> None:
    """Render the 'Gastos fijos' tab with a top '+ Nuevo' button and per-row action buttons."""
    col_hint, col_add = st.columns([3, 1], vertical_alignment="center")
    with col_hint:
        st.caption(
            "Suscripciones, alquiler o servicios recurrentes (sin fecha de fin). "
            "Editá el precio o dalos de baja desde cada fila sin perder el historial."
        )
    with col_add:
        if st.button(
            "Nuevo gasto fijo",
            key="open_create_fixed_expense",
            type="primary",
            icon=":material/add:",
            width="stretch",
        ):
            _open_create_dialog(client, category_names)

    if not fixed_expenses:
        st.info("Todavía no tenés gastos fijos o suscripciones cargadas.")
        return

    with st.container(border=True):
        h_concept, h_cat, h_amount, h_dates, h_actions = st.columns([2.5, 1.5, 1.5, 2.0, 1.2])
        h_concept.caption("Concepto")
        h_cat.caption("Categoría")
        h_amount.caption("Monto mensual")
        h_dates.caption("Vigencia")
        h_actions.caption("Acciones")

        for item in fixed_expenses:
            st.divider()
            c_concept, c_cat, c_amount, c_dates, c_edit, c_close = st.columns(
                [2.5, 1.5, 1.5, 2.0, 0.6, 0.6], vertical_alignment="center"
            )
            c_concept.markdown(f"**{item.concept}**")
            c_cat.write(item.category)
            c_amount.write(format_currency(item.amount, item.currency.value))

            if item.valid_to is None:
                c_dates.caption(f"Desde {item.valid_from.strftime('%d/%m/%Y')} · Sin fin")
            else:
                c_dates.caption(
                    f"{item.valid_from.strftime('%d/%m/%Y')} → {item.valid_to.strftime('%d/%m/%Y')}"
                )

            with c_edit:
                if st.button(
                    "",
                    key=f"edit_fixed_{item.id}",
                    icon=":material/edit:",
                    help="Actualizar precio (conserva historial)",
                    disabled=item.valid_to is not None,
                    width="stretch",
                ):
                    _open_update_dialog(client, item)

            with c_close:
                if st.button(
                    "",
                    key=f"danger_close_fixed_{item.id}",
                    icon=":material/delete:",
                    help="Dar de baja",
                    width="stretch",
                ):
                    _open_close_dialog(client, item)
