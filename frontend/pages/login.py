"""Página de login: primeira página de quem ainda não entrou.

T1.8: base do frontend, login com Supabase. Apresentação à esquerda, formulário à direita.
"""

import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.sidebar import render_sidebar
from frontend.components.supabase_client import get_supabase_client
from frontend.components.theme import eyebrow, lead
from supabase import Client

HERO_COLUMNS = (1.25, 1.0)


def sign_in(supabase: Client, email: str, password: str) -> None:
    """Entra com o Supabase e guarda o utilizador e os tokens na sessão."""
    try:
        response = supabase.auth.sign_in_with_password({"email": email, "password": password})
        if response.user and response.session:
            st.session_state.user = response.user
            st.session_state.access_token = response.session.access_token
            st.session_state.refresh_token = response.session.refresh_token
            st.success(t("login.success"))
            st.rerun()
        else:
            st.error(t("login.failed"))
    except Exception as e:  # o cliente Supabase levanta vários tipos de erro
        st.error(t("login.error", error=e))


def render_form(supabase: Client) -> None:
    """Formulário de email e palavra-passe e o atalho para criar conta."""
    st.subheader(t("login.form_title"), anchor=False)
    with st.form("login_form", border=False):
        email = st.text_input(t("auth.email"), placeholder=t("auth.email_placeholder"))
        password = st.text_input(
            t("auth.password"), type="password", placeholder=t("auth.password_placeholder")
        )
        if st.form_submit_button(t("login.submit"), type="primary", use_container_width=True):
            if email and password:
                sign_in(supabase, email, password)
            else:
                st.warning(t("auth.both_required"))
    if st.button(t("login.to_signup"), type="tertiary"):
        st.switch_page("pages/signup.py")


with st.container(key="hero"):
    intro_col, form_col = st.columns(HERO_COLUMNS, gap="large", vertical_alignment="center")
    with intro_col:
        eyebrow(t("home.eyebrow"))
        st.title(t("login.title"))
        lead(t("login.lead"))
    with form_col:
        client = get_supabase_client()
        if client:
            render_form(client)

render_sidebar()
render_disclaimer_banner()
