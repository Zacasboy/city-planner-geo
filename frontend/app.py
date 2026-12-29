"""Aplicação Streamlit: navegação entre páginas.

T1.8: base do frontend (multipágina, login, barra lateral, aviso legal).
Arranque: `streamlit run frontend/app.py`, a partir da raiz do repositório.
"""

import sys
from pathlib import Path

import streamlit as st

# As páginas importam `frontend.components...`; a raiz do repositório tem de estar no path.
REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from frontend.components.i18n import t  # noqa: E402 - precisa da raiz no path
from frontend.components.observability import init_sentry, report_errors  # noqa: E402
from frontend.components.theme import apply_theme  # noqa: E402

APP_VERSION = "1.2.0"

for key in ("user", "access_token", "refresh_token"):
    st.session_state.setdefault(key, None)

st.set_page_config(
    page_title="City Planner Geo",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="expanded",
)
apply_theme()
init_sentry(APP_VERSION)

ANONYMOUS_PAGES = [
    st.Page("pages/login.py", title=t("nav.login"), icon="🔐"),
    st.Page("pages/signup.py", title=t("nav.signup"), icon="📝"),
]

LOGGED_IN_PAGES = [
    st.Page("pages/home.py", title=t("nav.home"), icon="🏠"),
    st.Page("pages/geo.py", title=t("nav.geo"), icon="🌍"),
    st.Page("pages/projects.py", title=t("nav.projects"), icon="📁"),
    st.Page("pages/ecology.py", title=t("nav.ecology"), icon="🌱"),
    st.Page("pages/forest.py", title=t("nav.forest"), icon="🌲"),
    st.Page("pages/morphology.py", title=t("nav.morphology"), icon="🏙️"),
    st.Page("pages/materials.py", title=t("nav.materials"), icon="🧱"),
    st.Page("pages/bim.py", title=t("nav.bim"), icon="🏢"),
    st.Page("pages/structural.py", title=t("nav.structural"), icon="🏗️"),
    st.Page("pages/regional_data.py", title=t("nav.regional_data"), icon="📐"),
    st.Page("pages/orchestration.py", title=t("nav.orchestration"), icon="🔄"),
    st.Page("pages/reports.py", title=t("nav.reports"), icon="📋"),
    st.Page("pages/api_keys.py", title=t("nav.api_keys"), icon="🔑"),
]

if st.session_state.user is None:
    navigation = st.navigation(ANONYMOUS_PAGES)
else:
    navigation = st.navigation(LOGGED_IN_PAGES)

report_errors(navigation.run)
