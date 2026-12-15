"""Página de projetos: guardar áreas no Supabase e voltar a usá-las noutra sessão (passo 9)."""

from typing import Any

import streamlit as st

from frontend.components.backend_client import delete_request, get_json, post_json
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.map_selector import AREA_SUMMARY_KEY, SHARED_AREA_KEY, shared_area
from frontend.components.sidebar import render_sidebar

PROJECTS_KEY = "projects_list"
AREAS_KEY = "project_areas"
PAGE_SIZE = 50


def _projects() -> list[dict[str, Any]]:
    if PROJECTS_KEY not in st.session_state:
        data, error = get_json("/projects", {"limit": PAGE_SIZE})
        if error:
            st.error(error)
            return []
        st.session_state[PROJECTS_KEY] = (data or {}).get("items", [])
    items: list[dict[str, Any]] = st.session_state[PROJECTS_KEY]
    return items


def _areas(project_id: str) -> list[dict[str, Any]]:
    cache: dict[str, list[dict[str, Any]]] = st.session_state.setdefault(AREAS_KEY, {})
    if project_id not in cache:
        data, error = get_json(f"/projects/{project_id}/areas", {"limit": PAGE_SIZE})
        if error:
            st.error(error)
            return []
        cache[project_id] = (data or {}).get("items", [])
    return cache[project_id]


def _refresh(project_id: str | None = None) -> None:
    st.session_state.pop(PROJECTS_KEY, None)
    if project_id:
        st.session_state.get(AREAS_KEY, {}).pop(project_id, None)


def _create_form() -> None:
    with st.form("new_project", clear_on_submit=True):
        name = st.text_input("Project name", max_chars=120)
        description = st.text_area("Description (optional)", max_chars=2000)
        if st.form_submit_button("Create project"):
            payload = {"name": name.strip(), "description": description.strip() or None}
            _, error = post_json("/projects", payload)
            if error:
                st.error(error)
            else:
                _refresh()
                st.rerun()


def _save_current_area(project_id: str) -> None:
    area = shared_area()
    if area is None:
        st.info("Draw an area on any map page (for example Geo) to save it here.")
        return
    name = st.text_input("Name for the selected area", max_chars=120, key="area_name")
    if st.button("Save the selected area", disabled=not name.strip()):
        _, error = post_json(f"/projects/{project_id}/areas", {"name": name, "geojson": area})
        if error:
            st.error(error)
        else:
            _refresh(project_id)
            st.rerun()


def _area_row(project_id: str, area: dict[str, Any]) -> None:
    name_col, use_col, delete_col = st.columns([3, 1, 1])
    name_col.write(f"**{area['name']}** · {area['created_at'][:10]}")
    if use_col.button("Use", key=f"use_{area['id']}"):
        st.session_state[SHARED_AREA_KEY] = area["geometry"]
        st.session_state.pop(AREA_SUMMARY_KEY, None)
        st.success(f"“{area['name']}” is now the selected area on every map page.")
    if delete_col.button("Delete", key=f"del_area_{area['id']}"):
        _, error = delete_request(f"/projects/{project_id}/areas/{area['id']}")
        if error:
            st.error(error)
        else:
            _refresh(project_id)
            st.rerun()


def _project_detail(project: dict[str, Any]) -> None:
    if project.get("description"):
        st.caption(project["description"])
    st.subheader("Saved areas")
    areas = _areas(project["id"])
    if not areas:
        st.caption("No areas saved in this project yet.")
    for area in areas:
        _area_row(project["id"], area)
    _save_current_area(project["id"])
    with st.expander("Delete this project"):
        st.caption("The project and its areas are hidden; they stay in the database (soft delete).")
        if st.button("Delete project", type="secondary"):
            _, error = delete_request(f"/projects/{project['id']}")
            if error:
                st.error(error)
            else:
                _refresh(project["id"])
                st.rerun()


st.title("📁 Projects")
st.write("Keep your areas in projects and use them again in later sessions.")
projects = _projects()
if st.button("Refresh"):
    _refresh()
    st.rerun()
if projects:
    selected = st.selectbox("Project", projects, format_func=lambda p: p["name"])
    if selected:
        _project_detail(selected)
else:
    st.info("You have no projects yet. Create one below.")
st.subheader("New project")
_create_form()

render_sidebar()
render_disclaimer_banner()
