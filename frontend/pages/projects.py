"""Página de projetos: guardar áreas no Supabase e voltar a usá-las noutra sessão (passo 9)."""

from typing import Any

import streamlit as st

from frontend.components.backend_client import delete_request, get_json, post_json
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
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
        name = st.text_input(t("projects.name"), max_chars=120)
        description = st.text_area(t("projects.description"), max_chars=2000)
        if st.form_submit_button(t("projects.create")):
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
        st.info(t("projects.draw_first"))
        return
    name = st.text_input(t("projects.area_name"), max_chars=120, key="area_name")
    if st.button(t("projects.save_area"), disabled=not name.strip()):
        _, error = post_json(f"/projects/{project_id}/areas", {"name": name, "geojson": area})
        if error:
            st.error(error)
        else:
            _refresh(project_id)
            st.rerun()


def _area_row(project_id: str, area: dict[str, Any]) -> None:
    name_col, use_col, delete_col = st.columns([3, 1, 1])
    name_col.write(f"**{area['name']}** · {area['created_at'][:10]}")
    if use_col.button(t("projects.use"), key=f"use_{area['id']}"):
        st.session_state[SHARED_AREA_KEY] = area["geometry"]
        st.session_state.pop(AREA_SUMMARY_KEY, None)
        st.success(t("projects.now_selected", name=area["name"]))
    if delete_col.button(t("projects.delete"), key=f"del_area_{area['id']}"):
        _, error = delete_request(f"/projects/{project_id}/areas/{area['id']}")
        if error:
            st.error(error)
        else:
            _refresh(project_id)
            st.rerun()


def _project_detail(project: dict[str, Any]) -> None:
    if project.get("description"):
        st.caption(project["description"])
    st.subheader(t("projects.saved_areas"))
    areas = _areas(project["id"])
    if not areas:
        st.caption(t("projects.no_areas"))
    for area in areas:
        _area_row(project["id"], area)
    _save_current_area(project["id"])
    with st.expander(t("projects.delete_project_title")):
        st.caption(t("projects.delete_note"))
        if st.button(t("projects.delete_project"), type="secondary"):
            _, error = delete_request(f"/projects/{project['id']}")
            if error:
                st.error(error)
            else:
                _refresh(project["id"])
                st.rerun()


st.title(t("projects.title"))
st.write(t("projects.intro"))
projects = _projects()
if st.button(t("projects.refresh")):
    _refresh()
    st.rerun()
if projects:
    selected = st.selectbox(t("projects.project"), projects, format_func=lambda p: p["name"])
    if selected:
        _project_detail(selected)
else:
    st.info(t("projects.none"))
st.subheader(t("projects.new"))
_create_form()

render_sidebar()
render_disclaimer_banner()
