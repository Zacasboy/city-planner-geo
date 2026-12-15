"""Aviso legal mostrado no fundo de cada página.

T1.8: base do frontend, aviso legal.
"""

import streamlit as st

from frontend.components.i18n import t


def render_disclaimer_banner() -> None:
    """Mostra o aviso legal."""
    st.markdown("---")
    st.caption(t("disclaimer.text"))
