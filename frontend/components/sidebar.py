"""Barra lateral com o utilizador e o botão de sair.

T1.8: base do frontend, barra lateral.
"""

import streamlit as st

from frontend.components.i18n import LANGUAGE_KEY, render_language_selector, t
from frontend.components.theme import brand


def render_sidebar() -> None:
    """Mostra o utilizador e o botão de logout, ou o botão para ir ao login."""
    with st.sidebar:
        brand()
        render_language_selector()
        if st.session_state.get("user"):
            st.write(t("sidebar.user", email=st.session_state.user.email))
            st.write("---")
            if st.button(t("sidebar.logout"), use_container_width=True):
                for key in list(st.session_state.keys()):
                    if key != LANGUAGE_KEY:
                        del st.session_state[key]
                st.rerun()
        else:
            st.write(t("sidebar.please_login"))
            st.write("---")
            if st.button(t("sidebar.go_login"), use_container_width=True):
                st.switch_page("pages/login.py")
