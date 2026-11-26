"""'Análisis' page placeholder (populated in Phase 2 from dbt marts)."""

import streamlit as st


def render_analisis() -> None:
    """Entrypoint for the 'Análisis' Streamlit page."""
    st.title("📊 el-chanchito · Análisis")
    st.info(
        "Esta sección se activa en la **Fase 2**, leyendo los marts generados por **dbt** "
        "sobre el esquema `analytics`."
    )
    st.markdown(
        """
        Gráficos planificados:
        - Gasto mensual por categoría
        - Evolución de la capacidad de ahorro mes a mes
        - Calendario de cuotas comprometidas a futuro
        - Evolución de inversiones en USD
        """
    )
