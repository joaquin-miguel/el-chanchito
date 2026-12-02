"""Streamlit multipage entrypoint.

Run locally (with FastAPI running in another terminal)::

    uv run streamlit run src/app/main.py
"""

import streamlit as st

from app.config import get_frontend_settings
from app.views.analisis import render_analisis
from app.views.configuracion import render_configuracion
from app.views.inicio import render_inicio
from app.views.movimientos import render_movimientos
from app.views.viajes import render_viajes

# Any button whose key starts with "danger_" renders in red (reserved for destructive
# actions like closing a fixed expense or deleting a movement).
_DANGER_BUTTON_CSS = """
<style>
div[class*="st-key-danger_"] button {
    background-color: #D9383A !important;
    border-color: #D9383A !important;
    color: #FFFFFF !important;
}
div[class*="st-key-danger_"] button:hover {
    background-color: #B71C1C !important;
    border-color: #B71C1C !important;
    color: #FFFFFF !important;
}
</style>
"""


def main() -> None:
    """Configure wide page metadata and mount 'Inicio' and 'Análisis' navigation."""
    st.set_page_config(
        page_title="el-chanchito",
        page_icon="🐷",
        layout="wide",
    )
    st.markdown(_DANGER_BUTTON_CSS, unsafe_allow_html=True)

    try:
        is_demo = get_frontend_settings().demo_mode
    except Exception:
        is_demo = False
    if is_demo:
        st.sidebar.info(
            "**Entorno demo** · Datos sintéticos de ejemplo. Podés probar cargar o editar "
            "movimientos libremente (la base se reinicia semanalmente)."
        )

    navigation = st.navigation(
        [
            st.Page(
                render_inicio,
                title="Inicio",
                icon=":material/home:",
                url_path="inicio",
                default=True,
            ),
            st.Page(
                render_movimientos,
                title="Movimientos",
                icon=":material/add_circle:",
                url_path="movimientos",
            ),
            st.Page(
                render_analisis,
                title="Análisis",
                icon=":material/bar_chart:",
                url_path="analisis",
            ),
            st.Page(
                render_viajes,
                title="Viajes",
                icon=":material/flight_takeoff:",
                url_path="viajes",
            ),
            st.Page(
                render_configuracion,
                title="Configuración",
                icon=":material/settings:",
                url_path="configuracion",
            ),
        ]
    )
    navigation.run()


if __name__ == "__main__":
    main()
