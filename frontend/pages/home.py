"""Página inicial.

T1.8: base do frontend.
"""

import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.sidebar import render_sidebar

st.title(t("home.title"))

if st.session_state.user:
    st.write(t("home.welcome", email=st.session_state.user.email))
else:
    st.warning(t("home.login_first"))
    st.stop()

# Render sidebar
render_sidebar()

st.write("---")
st.write(t("home.features"))

# Feature buttons
col1, col2, col3 = st.columns(3)

with col1:
    if st.button("🌍 " + t("nav.geo"), use_container_width=True):
        st.switch_page("pages/geo.py")
    if st.button("🌱 " + t("nav.ecology"), use_container_width=True):
        st.switch_page("pages/ecology.py")
    if st.button("🌲 " + t("nav.forest"), use_container_width=True):
        st.switch_page("pages/forest.py")

with col2:
    if st.button("🏗️ " + t("nav.structural"), use_container_width=True):
        st.switch_page("pages/structural.py")
    if st.button("🔄 " + t("nav.orchestration"), use_container_width=True):
        st.switch_page("pages/orchestration.py")
    if st.button("📋 " + t("nav.reports"), use_container_width=True):
        st.switch_page("pages/reports.py")

with col3:
    if st.button("🏙️ " + t("nav.morphology"), use_container_width=True):
        st.switch_page("pages/morphology.py")
    if st.button("🧱 " + t("nav.materials"), use_container_width=True):
        st.switch_page("pages/materials.py")
    if st.button("🏢 " + t("nav.bim"), use_container_width=True):
        st.switch_page("pages/bim.py")
    st.write("")
    st.write("")
    st.write("")
    st.button(t("home.refresh"), use_container_width=True, on_click=st.rerun)

# Render disclaimer banner
render_disclaimer_banner()
