"""Página das chaves de API para clientes (T3.3)."""

from typing import Any

import streamlit as st

from frontend.components.backend_client import delete_request, get_json, post_json
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.sidebar import render_sidebar

KEYS_KEY = "api_keys_list"
NEW_KEY = "api_key_just_created"


def _keys() -> list[dict[str, Any]]:
    if KEYS_KEY not in st.session_state:
        data, error = get_json("/api-keys")
        if error:
            st.error(error)
            return []
        st.session_state[KEYS_KEY] = (data or {}).get("items", [])
    items: list[dict[str, Any]] = st.session_state[KEYS_KEY]
    return items


def _key_row(item: dict[str, Any]) -> None:
    name_col, action_col = st.columns([4, 1])
    created = item["created_at"][:10]
    if item.get("revoked_at"):
        name_col.write(
            f"~~{item['name']}~~ · `{item['prefix']}…` · revoked {item['revoked_at'][:10]}"
        )
        return
    name_col.write(f"**{item['name']}** · `{item['prefix']}…` · created {created}")
    if action_col.button("Revoke", key=f"revoke_{item['id']}"):
        _, error = delete_request(f"/api-keys/{item['id']}")
        if error:
            st.error(error)
        else:
            st.session_state.pop(KEYS_KEY, None)
            st.rerun()


st.title("🔑 API keys")
st.write(
    "Use an API key to call the API from your own scripts or GIS tools, in the `X-API-Key` "
    "header. A key acts as you: keep it secret and revoke it if it leaks. Keys cannot manage "
    "projects or other keys."
)
created = st.session_state.pop(NEW_KEY, None)
if created:
    st.success(f"Key “{created['name']}” created. Copy it now: it will not be shown again.")
    st.code(created["key"], language=None)

for item in _keys():
    _key_row(item)

with st.form("new_api_key", clear_on_submit=True):
    name = st.text_input("Name (for example, the system that uses it)", max_chars=120)
    if st.form_submit_button("Create key") and name.strip():
        data, error = post_json("/api-keys", {"name": name.strip()})
        if error:
            st.error(error)
        else:
            st.session_state[NEW_KEY] = data
            st.session_state.pop(KEYS_KEY, None)
            st.rerun()

with st.expander("Example"):
    st.code(
        'curl -H "X-API-Key: cpg_..." https://<api>/structural/profiles',
        language="bash",
    )

render_sidebar()
render_disclaimer_banner()
