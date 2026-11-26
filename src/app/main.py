"""Streamlit multipage entrypoint.

Run locally (with FastAPI running in another terminal)::

    uv run streamlit run src/app/main.py
"""

import streamlit as st

from app.views.analisis import render_analisis
from app.views.hoy import render_hoy


def main() -> None:
    """Configure page metadata and mount the 'Hoy' and 'Análisis' navigation."""
    st.set_page_config(
        page_title="el-chanchito",
        page_icon="🐷",
        layout="centered",
    )
    navigation = st.navigation(
        [
            st.Page(render_hoy, title="Hoy", icon=":material/today:", default=True),
            st.Page(render_analisis, title="Análisis", icon=":material/bar_chart:"),
        ]
    )
    navigation.run()


if __name__ == "__main__":
    main()
