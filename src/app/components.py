"""Shared Streamlit UI helpers reused across pages to keep views concise."""

from datetime import date

import streamlit as st

from app.api_client import ChanchitoApiClient
from app.config import get_frontend_settings


def get_api_client() -> ChanchitoApiClient:
    """Build an authenticated ``ChanchitoApiClient`` from frontend runtime settings."""
    settings = get_frontend_settings()
    return ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
        timeout=settings.api_timeout_seconds,
    )


def render_kpi_card(
    *,
    label: str,
    value: str,
    subtitle: str,
    color: str | None = None,
    extra_caption: str | None = None,
    color_subtitle: bool = True,
) -> None:
    """Render a bordered KPI card so large numbers never truncate and can be color-coded."""
    with st.container(border=True):
        st.caption(label)
        formatted_value = f":{color}[{value}]" if color else value
        st.markdown(f"### {formatted_value}")
        formatted_sub = f":{color}[{subtitle}]" if (color and color_subtitle) else subtitle
        st.caption(formatted_sub)
        if extra_caption:
            st.caption(extra_caption)


def as_date(value: object, *, fallback: date) -> date:
    """Narrow Streamlit's ``st.date_input`` union return type into a concrete ``date``."""
    return value if isinstance(value, date) else fallback


def as_optional_date(value: object) -> date | None:
    """Narrow Streamlit's optional ``st.date_input(..., value=None)`` return type."""
    return value if isinstance(value, date) else None
