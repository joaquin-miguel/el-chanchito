"""'Viajes' page: multi-currency trip planner & monthly savings calculator.

Kept strictly separate from personal monthly expenses so travel budgets never distort
day-to-day spending metrics.
"""

from datetime import date, timedelta
from typing import Final

import plotly.graph_objects as go
import streamlit as st

from app.api_client import ApiClientError, ChanchitoApiClient
from app.formatting import (
    REFERENCE_DOLLAR_SHORT,
    format_ars,
    format_currency,
    format_percent,
    format_usd,
    normalize_decimal_input,
    progress_percent,
)
from core.clock import today
from core.config import get_settings
from domain.enums import TripCategory, TripCurrency, TripItemStatus
from domain.money import ZERO
from domain.schemas import TripRead, TripSummary

_STATUS_LABELS: Final[dict[TripItemStatus, str]] = {
    TripItemStatus.ESTIMATED: "Estimado",
    TripItemStatus.RESERVED: "Reservado",
    TripItemStatus.PAID: "Pagado",
}

_BAR_COLOR: Final = "#1F6FEB"


def _get_api_client() -> ChanchitoApiClient:
    settings = get_settings()
    return ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
    )


def _kpi_card(
    *,
    label: str,
    value: str,
    subtitle: str,
    color: str | None = None,
    extra_caption: str | None = None,
) -> None:
    with st.container(border=True):
        st.caption(label)
        formatted_val = f":{color}[{value}]" if color else value
        st.markdown(f"### {formatted_val}")
        formatted_sub = f":{color}[{subtitle}]" if color else subtitle
        st.caption(formatted_sub)
        if extra_caption:
            st.caption(extra_caption)


def _render_new_trip_form(client: ChanchitoApiClient, *, expanded: bool) -> None:
    with (
        st.expander("Nuevo viaje", expanded=expanded),
        st.form("new_trip_form", clear_on_submit=True),
    ):
        col_name, col_dest = st.columns(2)
        with col_name:
            name = st.text_input("Nombre del viaje", placeholder="Ej. Vacaciones Brasil 2027")
        with col_dest:
            destination = st.text_input("Destino", placeholder="Ej. Florianópolis, Brasil")

        default_start = today() + timedelta(days=90)
        col_start, col_end = st.columns(2)
        with col_start:
            start_raw = st.date_input(
                "Fecha de inicio *",
                value=default_start,
                format="DD/MM/YYYY",
            )
        with col_end:
            end_raw = st.date_input(
                "Fecha de regreso (opcional)",
                value=None,
                format="DD/MM/YYYY",
            )

        notes = st.text_input("Notas (opcional)", placeholder="Ej. Temporada baja, 2 personas")
        submitted = st.form_submit_button("Crear viaje", type="primary")

    if not submitted:
        return

    start_date = start_raw if isinstance(start_raw, date) else default_start
    end_date = end_raw if isinstance(end_raw, date) else None

    try:
        created = client.create_trip(
            name=name.strip(),
            destination=destination.strip(),
            start_date=start_date,
            end_date=end_date,
            notes=notes.strip() or None,
        )
    except ApiClientError as error:
        st.error(str(error))
        return

    st.session_state["selected_trip_id"] = created.id
    st.session_state["flash_trips_success"] = f"Viaje '{created.name}' creado."
    st.rerun()


def _build_category_chart(summary: TripSummary) -> go.Figure:
    categories = [row.category.value for row in reversed(summary.category_breakdown)]
    amounts = [row.total_ars for row in reversed(summary.category_breakdown)]
    labels = [format_ars(amount) for amount in amounts]

    fig = go.Figure(
        go.Bar(
            x=[float(amount) for amount in amounts],
            y=categories,
            orientation="h",
            text=labels,
            textposition="outside",
            customdata=labels,
            hovertemplate="<b>%{y}</b><br>%{customdata}<extra></extra>",
            marker_color=_BAR_COLOR,
        )
    )
    fig.update_layout(
        height=max(260, 40 * len(categories) + 80),
        margin={"l": 16, "r": 24, "t": 16, "b": 28},
        xaxis_title="ARS",
        showlegend=False,
    )
    return fig


def _render_trip_kpis(summary: TripSummary) -> None:
    ref_label = (
        REFERENCE_DOLLAR_SHORT[summary.reference_dollar_type]
        if summary.reference_dollar_type is not None
        else "USD"
    )
    col_total, col_paid, col_rem, col_plan = st.columns(4)

    with col_total:
        usd_total = (
            f"≈ {format_usd(summary.total_usd)} ({ref_label})"
            if summary.total_usd is not None
            else "Costo acumulado en ARS"
        )
        _kpi_card(
            label="Costo total estimado",
            value=format_ars(summary.total_ars),
            subtitle=f"{len(summary.items)} ítem(s) cargados",
            extra_caption=usd_total,
        )

    with col_paid:
        _kpi_card(
            label="Ya pagado",
            value=format_ars(summary.paid_ars),
            subtitle=f"{format_percent(summary.paid_pct)} del viaje cubierto",
            color="green" if summary.paid_ars > ZERO and summary.remaining_ars == ZERO else None,
        )

    with col_rem:
        rem_usd = (
            f"≈ {format_usd(summary.remaining_usd)} ({ref_label})"
            if summary.remaining_usd is not None
            else None
        )
        _kpi_card(
            label="Falta juntar",
            value=format_ars(summary.remaining_ars),
            subtitle=(
                f"Reservado {format_ars(summary.reserved_ars)} · "
                f"Estimado {format_ars(summary.estimated_ars)}"
            ),
            extra_caption=rem_usd,
        )

    with col_plan:
        if summary.remaining_ars == ZERO:
            plan_sub = "Todo el presupuesto está pagado ✓"
            plan_color: str | None = "green"
        elif summary.months_remaining == 0:
            plan_sub = "Mes de salida o fecha pasada (0 meses restantes)"
            plan_color = "green" if summary.on_track else "red"
        else:
            plural = "mes" if summary.months_remaining == 1 else "meses"
            plan_sub = f"Faltan {summary.months_remaining} {plural} hasta la salida"
            plan_color = "green" if summary.on_track else "red"

        monthly_usd = (
            f"≈ {format_usd(summary.required_monthly_savings_usd)}/mes ({ref_label})"
            if summary.required_monthly_savings_usd is not None and summary.remaining_ars > ZERO
            else None
        )
        _kpi_card(
            label="Ahorro mensual necesario",
            value=format_ars(summary.required_monthly_savings_ars),
            subtitle=plan_sub,
            color=plan_color,
            extra_caption=monthly_usd,
        )

    st.progress(
        progress_percent(summary.paid_pct),
        text=f"Avance pagado del viaje: {format_percent(summary.paid_pct)}",
    )

    if summary.remaining_ars > ZERO:
        pace_note = (
            f" Al ritmo actual lo cubrís en ~{summary.estimated_months_at_current_pace} mes(es)."
            if summary.estimated_months_at_current_pace is not None
            else " Tu sobrante actual es ≤ $ 0."
        )
        current_ars = format_ars(summary.current_monthly_savings_ars)
        if summary.on_track:
            st.success(
                f"Llegás con tu sobrante de este mes ({current_ars}): "
                f"te sobran **{format_ars(summary.monthly_gap_ars)}/mes** de margen.{pace_note}"
            )
        else:
            shortfall = abs(summary.monthly_gap_ars)
            st.error(
                f"Con tu sobrante de este mes ({current_ars}) "
                f"te faltan **{format_ars(shortfall)}/mes** para llegar a la fecha.{pace_note}"
            )


def _render_add_item_form(client: ChanchitoApiClient, trip_id: int) -> None:
    st.markdown("##### Agregar ítem al viaje")
    categories = list(TripCategory)
    statuses = list(TripItemStatus)
    currencies = list(TripCurrency)

    with st.container(border=True):
        concept = st.text_input(
            "Concepto",
            placeholder="Ej. Aéreo ida y vuelta / Entrada museo",
            key=f"trip_item_concept_{trip_id}",
        )
        col_cat, col_status = st.columns(2)
        with col_cat:
            category = st.selectbox(
                "Categoría",
                options=categories,
                format_func=lambda item: item.value,
                key=f"trip_item_cat_{trip_id}",
            )
        with col_status:
            status_val = st.selectbox(
                "Estado",
                options=statuses,
                format_func=lambda item: _STATUS_LABELS[item],
                key=f"trip_item_status_{trip_id}",
            )

        col_amount, col_curr, col_tc = st.columns([1.2, 0.9, 1.2])
        with col_amount:
            raw_amount = st.text_input(
                "Monto",
                placeholder="Ej. 450 o 450,50",
                key=f"trip_item_amount_{trip_id}",
            )
        with col_curr:
            currency = st.selectbox(
                "Moneda",
                options=currencies,
                format_func=lambda item: item.value,
                key=f"trip_item_currency_{trip_id}",
            )
        with col_tc:
            raw_tc = st.text_input(
                "TC manual (opcional)",
                placeholder="Automático DolarAPI",
                disabled=currency == TripCurrency.ARS,
                key=f"trip_item_tc_{trip_id}",
            )

        add_clicked = st.button(
            "Agregar ítem",
            type="primary",
            width="stretch",
            key=f"trip_item_submit_{trip_id}",
        )

    if not add_clicked:
        return

    try:
        clean_amount = normalize_decimal_input(raw_amount)
        clean_tc = (
            normalize_decimal_input(raw_tc)
            if currency != TripCurrency.ARS and raw_tc.strip()
            else None
        )
        if not concept.strip():
            raise ValueError("Ingresá un concepto para el ítem.")
        client.add_trip_item(
            trip_id,
            category=category,
            concept=concept.strip(),
            amount=clean_amount,
            currency=currency,
            status=status_val,
            manual_exchange_rate=clean_tc,
        )
    except (ValueError, ApiClientError) as error:
        st.error(str(error))
        return

    st.session_state["flash_trips_success"] = f"Ítem '{concept.strip()}' agregado al viaje."
    st.rerun()


def _render_items_list(client: ChanchitoApiClient, summary: TripSummary) -> None:
    st.markdown(f"##### Ítems del viaje ({len(summary.items)})")
    if not summary.items:
        st.info("Todavía no cargaste ítems para este viaje. Usá el formulario de arriba.")
        return

    statuses = list(TripItemStatus)
    for item in summary.items:
        with st.container(border=True):
            col_info, col_ars, col_status, col_actions = st.columns(
                [2.4, 1.3, 1.3, 1.2], vertical_alignment="center"
            )
            with col_info:
                st.markdown(f"**{item.concept}** · `{item.category.value}`")
                orig = format_currency(item.amount, item.currency.value)
                if item.currency == TripCurrency.ARS:
                    tc_note = "En pesos"
                elif item.exchange_rate_used is not None:
                    tc_kind = "manual" if item.rate_is_manual else "DolarAPI"
                    tc_note = f"{orig} · TC {format_ars(item.exchange_rate_used)} ({tc_kind})"
                else:
                    tc_note = f"{orig} · sin cotización disponible"
                st.caption(tc_note)

            with col_ars:
                ars_display = format_ars(item.amount_ars) if item.amount_ars is not None else "—"
                st.markdown(f"**{ars_display}**")

            with col_status:
                new_status = st.selectbox(
                    "Estado",
                    options=statuses,
                    index=statuses.index(item.status),
                    format_func=lambda s: _STATUS_LABELS[s],
                    key=f"item_status_select_{item.id}",
                    label_visibility="collapsed",
                )

            with col_actions:
                btn_save, btn_del = st.columns(2)
                with btn_save:
                    if st.button(
                        "Guardar",
                        type="primary",
                        disabled=new_status == item.status,
                        key=f"save_item_status_{item.id}",
                        width="stretch",
                    ):
                        try:
                            client.update_trip_item_status(summary.trip.id, item.id, new_status)
                        except ApiClientError as error:
                            st.error(str(error))
                            return
                        status_label = _STATUS_LABELS[new_status]
                        st.session_state["flash_trips_success"] = (
                            f"Estado de '{item.concept}' actualizado a {status_label}."
                        )
                        st.rerun()
                with btn_del:
                    if st.button(
                        "Borrar",
                        key=f"danger_del_trip_item_{item.id}",
                        width="stretch",
                    ):
                        try:
                            client.delete_trip_item(summary.trip.id, item.id)
                        except ApiClientError as error:
                            st.error(str(error))
                            return
                        st.session_state["flash_trips_success"] = (
                            f"Ítem '{item.concept}' eliminado."
                        )
                        st.rerun()


def render_viajes() -> None:
    """Entrypoint for the 'Viajes' Streamlit page."""
    st.title("✈️ Viajes")
    st.caption(
        "Planificador separado de tus gastos mensuales: cotiza cada ítem a pesos y calcula "
        "cuánto necesitás ahorrar por mes según tu sobrante actual."
    )

    flash = st.session_state.pop("flash_trips_success", None)
    if isinstance(flash, str):
        st.success(flash)

    client = _get_api_client()
    try:
        trips: list[TripRead] = client.get_trips()
    except ApiClientError as error:
        st.error(str(error))
        st.info("Iniciá la API en otra terminal con: `uv run uvicorn api.main:app --reload`")
        return

    if not trips:
        st.info("Todavía no tenés ningún viaje cargado. Creá el primero abajo.")
        _render_new_trip_form(client, expanded=True)
        return

    _render_new_trip_form(client, expanded=False)

    trip_ids = [t.id for t in trips]
    trips_by_id = {t.id: t for t in trips}
    preferred_id = st.session_state.get("selected_trip_id")
    default_index = trip_ids.index(preferred_id) if preferred_id in trip_ids else 0

    selected_id = st.selectbox(
        "Elegí un viaje",
        options=trip_ids,
        index=default_index,
        format_func=lambda tid: (
            f"{trips_by_id[tid].name} — {trips_by_id[tid].destination} "
            f"({trips_by_id[tid].start_date.strftime('%d/%m/%Y')})"
        ),
        key="trip_selector",
    )
    st.session_state["selected_trip_id"] = selected_id

    try:
        summary = client.get_trip_summary(selected_id)
    except ApiClientError as error:
        st.error(str(error))
        return

    date_span = summary.trip.start_date.strftime("%d/%m/%Y")
    if summary.trip.end_date is not None:
        date_span = f"{date_span} → {summary.trip.end_date.strftime('%d/%m/%Y')}"
    notes_part = f" · {summary.trip.notes}" if summary.trip.notes else ""
    st.caption(f"Destino: **{summary.trip.destination}** · Fechas: {date_span}{notes_part}")

    if summary.rates_are_stale:
        st.warning("DolarAPI no respondió: usando las últimas cotizaciones guardadas en la base.")
    if summary.missing_rate_currencies:
        missing = ", ".join(summary.missing_rate_currencies)
        st.warning(
            f"No hay cotización disponible para: **{missing}**. "
            "Cargá un tipo de cambio manual en esos ítems o reintentá cuando DolarAPI responda."
        )

    _render_trip_kpis(summary)
    st.divider()

    col_chart, col_form = st.columns([1.2, 1.1], vertical_alignment="top")
    with col_chart:
        st.markdown("##### Costo por categoría")
        if summary.category_breakdown:
            st.plotly_chart(_build_category_chart(summary), width="stretch")
        else:
            st.info("El gráfico aparecerá ni bien agregues el primer ítem.")

    with col_form:
        _render_add_item_form(client, summary.trip.id)

    st.divider()
    _render_items_list(client, summary)

    st.divider()
    with st.expander("Administrar este viaje"):
        st.caption(
            "Eliminar el viaje borra también todos sus ítems. Esta acción no afecta tus "
            "movimientos mensuales."
        )
        if st.button(
            "Eliminar viaje completo",
            key=f"danger_del_trip_{summary.trip.id}",
        ):
            try:
                client.delete_trip(summary.trip.id)
            except ApiClientError as error:
                st.error(str(error))
                return
            st.session_state.pop("selected_trip_id", None)
            st.session_state["flash_trips_success"] = f"Viaje '{summary.trip.name}' eliminado."
            st.rerun()
