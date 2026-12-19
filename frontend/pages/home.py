"""Página inicial: apresentação da ferramenta e atalhos para cada área de análise.

T1.8: base do frontend. Layout com título grande, ilustração e secções alternadas.
"""

import streamlit as st

from frontend.components.constellation import render_skyline
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.sidebar import render_sidebar
from frontend.components.theme import eyebrow, lead

HERO_COLUMNS = (1.1, 1.0)
# (número, chave da secção, páginas: (ficheiro, chave do título no menu))
SECTIONS = (
    ("01", "territory", (("geo", "nav.geo"), ("ecology", "nav.ecology"), ("forest", "nav.forest"))),
    (
        "02",
        "buildings",
        (("morphology", "nav.morphology"), ("materials", "nav.materials"), ("bim", "nav.bim")),
    ),
    (
        "03",
        "structure",
        (
            ("structural", "nav.structural"),
            ("reports", "nav.reports"),
            ("api_keys", "nav.api_keys"),
        ),
    ),
)


def nav_button(label: str, page: str) -> None:
    """Botão secundário (contorno) que abre outra página da aplicação."""
    if st.button(label, key=f"nav_{page}", use_container_width=True):
        st.switch_page(f"pages/{page}.py")


def render_hero() -> None:
    """Título, introdução e os dois botões principais, com a ilustração ao lado."""
    with st.container(key="hero"):
        text_col, art_col = st.columns(HERO_COLUMNS, gap="large", vertical_alignment="center")
        with text_col:
            eyebrow(t("home.eyebrow"))
            st.title(t("home.title"))
            lead(t("home.lead"))
            cta_col, link_col = st.columns([1, 1])
            if cta_col.button(t("home.cta"), type="primary", use_container_width=True):
                st.switch_page("pages/geo.py")
            with link_col:
                nav_button(t("home.projects_link"), "projects")
            st.caption(t("home.welcome", email=st.session_state.user.email))
        with art_col:
            render_skyline()


def render_section(index: int, number: str, key: str, pages: tuple[tuple[str, str], ...]) -> None:
    """Uma secção: texto de um lado e atalhos do outro, alternando o lado."""
    st.write("")
    text_col, links_col = st.columns(2, gap="large", vertical_alignment="center")
    if index % 2:
        text_col, links_col = links_col, text_col
    with text_col:
        eyebrow(f"{number} — {t(f'home.{key}.label')}")
        st.header(t(f"home.{key}.title"), anchor=False)
        st.markdown(f'<p class="cpg-muted">{t(f"home.{key}.body")}</p>', unsafe_allow_html=True)
    with links_col:
        for page, title_key in pages:
            nav_button(t(title_key), page)


if not st.session_state.user:
    st.title(t("home.title"))
    st.warning(t("home.login_first"))
    st.stop()

render_sidebar()
render_hero()
for position, (section_number, section_key, section_pages) in enumerate(SECTIONS):
    render_section(position, section_number, section_key, section_pages)
render_disclaimer_banner()
