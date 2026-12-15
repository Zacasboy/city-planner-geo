"""Página de login.

T1.8: base do frontend, login com Supabase.
"""

import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.sidebar import render_sidebar
from frontend.components.supabase_client import get_supabase_client

st.title(t("login.title"))

supabase = get_supabase_client()
if not supabase:
    st.stop()

with st.form("login_form"):
    email = st.text_input(t("auth.email"), placeholder=t("auth.email_placeholder"))
    password = st.text_input(
        t("auth.password"), type="password", placeholder=t("auth.password_placeholder")
    )
    submit_button = st.form_submit_button(t("login.submit"))

    if submit_button:
        if email and password:
            try:
                response = supabase.auth.sign_in_with_password(
                    {"email": email, "password": password}
                )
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
        else:
            st.warning(t("auth.both_required"))

st.markdown("---")
if st.button(t("login.to_signup")):
    st.switch_page("pages/signup.py")

render_sidebar()
render_disclaimer_banner()
