"""Página de orquestração.

Placeholder da T1.7: Celery + Redis, modelo de tarefa e `GET /analysis/{id}`.
"""

import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.sidebar import render_sidebar

st.title(t("orchestration.title"))
st.write(t("orchestration.wip"))
st.write(t("orchestration.feature"))

# Render sidebar and disclaimer
render_sidebar()
render_disclaimer_banner()
