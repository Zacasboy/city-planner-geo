"""Página de registo."""

import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.sidebar import render_sidebar
from frontend.components.supabase_client import get_supabase_client

st.title(t("signup.title"))

supabase = get_supabase_client()
if not supabase:
    st.stop()

with st.form("signup_form"):
    email = st.text_input(t("auth.email"), placeholder=t("auth.email_placeholder"))
    password = st.text_input(
        t("auth.password"), type="password", placeholder=t("auth.password_placeholder")
    )
    submit_button = st.form_submit_button(t("signup.submit"))

    if submit_button:
        if email and password:
            try:
                response = supabase.auth.sign_up({"email": email, "password": password})
                if response.user:
                    st.success(t("signup.success"))
                else:
                    st.error(t("signup.failed"))
            except Exception as e:  # o cliente Supabase levanta vários tipos de erro
                st.error(t("signup.error", error=e))
        else:
            st.warning(t("auth.both_required"))

st.markdown("---")
if st.button(t("signup.to_login")):
    st.switch_page("pages/login.py")

render_sidebar()
render_disclaimer_banner()
