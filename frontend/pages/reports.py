"""Página de relatórios PDF.

T1.12: relatório PDF (Jinja2 + WeasyPrint, upload para Storage, `GET /reports/{id}`).
"""

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

import requests
import streamlit as st

from frontend.components.backend_client import get_json
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import current_language, t
from frontend.components.report_context import (
    ecology_for_report,
    land_cover_for_report,
    materials_for_report,
    morphology_for_report,
)
from frontend.components.settings import REQUEST_TIMEOUT_S, auth_headers, backend_url
from frontend.components.sidebar import render_sidebar

GPA_TO_PA = 1e9
MPA_TO_PA = 1e6
KN_TO_N = 1000
SHORT_ID_LENGTH = 8
LIST_PAGE_SIZE = 50
REPORT_LIST_KEY = "report_list"
PENDING_KEYS = "pending_report_keys"


CONTEXT_SECTIONS = {
    "ecology": ("reports.section_ecology", "nav.ecology", ecology_for_report),
    "land_cover": ("reports.section_land_cover", "nav.ecology", land_cover_for_report),
    "morphology": ("reports.section_morphology", "nav.morphology", morphology_for_report),
    "materials": ("reports.section_materials", "nav.materials", materials_for_report),
}


def _context_checkbox(label_key: str, page_key: str, data: dict[str, Any] | None) -> bool:
    section, page = t(label_key), t(page_key)
    return st.checkbox(
        (
            t("reports.include", section=section)
            if data
            else t("reports.run_first", section=section, page=page)
        ),
        value=data is not None,
        disabled=data is None,
        help=t("reports.include_help", page=page),
    )


def _connection_error() -> None:
    st.error(t("reports.no_connection"))


def _idempotency_key(payload: dict[str, Any]) -> tuple[str, str]:
    """Chave reutilizada enquanto o mesmo pedido não tiver sucesso (evita cópias após timeout)."""
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    pending: dict[str, str] = st.session_state.setdefault(PENDING_KEYS, {})
    return fingerprint, pending.setdefault(fingerprint, uuid.uuid4().hex)


def _generate_report(beam_data: dict[str, Any], context: dict[str, Any]) -> None:
    """Analisa a viga no backend e pede o relatório PDF com esse resultado.

    Args:
        beam_data: Pedido de `/structural/beam`.
        context: Secções opcionais (`CONTEXT_SECTIONS`), None se excluídas.
    """
    fingerprint, key = _idempotency_key(
        {"beam_data": beam_data, "language": current_language(), **context}
    )
    try:
        with st.spinner(t("reports.generating")):
            analysis = requests.post(
                f"{backend_url()}/structural/beam",
                json=beam_data,
                headers=auth_headers(),
                timeout=REQUEST_TIMEOUT_S,
            )
            if analysis.status_code != requests.codes.ok:
                st.error(
                    t("reports.analysis_failed", status=analysis.status_code, text=analysis.text)
                )
                return
            analysis_results = analysis.json()
            response = requests.post(
                f"{backend_url()}/reports/structural",
                json={
                    "beam_data": beam_data,
                    "analysis_results": analysis_results,
                    "language": current_language(),
                    **context,
                },
                headers=auth_headers() | {"Idempotency-Key": key},
                timeout=REQUEST_TIMEOUT_S,
            )
    except requests.exceptions.ConnectionError:
        _connection_error()
        return
    except requests.exceptions.Timeout:
        st.error(t("reports.timeout_retry"))
        return

    if response.status_code != requests.codes.created:
        st.error(t("reports.generate_failed", status=response.status_code, text=response.text))
        return
    report_id = response.json()["report_id"]
    st.session_state[PENDING_KEYS].pop(fingerprint, None)
    st.session_state.generated_reports[report_id] = {
        "timestamp": datetime.now().isoformat(),
        "type": "backend",
        "data": {"beam_data": beam_data, "analysis_results": analysis_results},
    }
    st.session_state.last_report_id = report_id
    st.session_state.pop(REPORT_LIST_KEY, None)
    st.success(t("reports.generated", report_id=report_id))
    st.info(t("reports.generated_info", report_id=report_id))


def _download_report(report_id: str) -> None:
    try:
        with st.spinner(t("reports.downloading")):
            response = requests.get(
                f"{backend_url()}/reports/{report_id}",
                headers=auth_headers(),
                timeout=REQUEST_TIMEOUT_S,
            )
    except requests.exceptions.ConnectionError:
        _connection_error()
        return
    except requests.exceptions.Timeout:
        st.error(t("reports.timeout"))
        return

    if response.status_code == requests.codes.ok:
        st.download_button(
            label=t("reports.download_pdf"),
            data=response.content,
            file_name=f"report_{report_id}.pdf",
            mime="application/pdf",
        )
    else:
        st.error(t("reports.download_failed", status=response.status_code, text=response.text))


def _load_report_list() -> list[dict[str, Any]] | None:
    """Lê do backend os relatórios guardados do utilizador (uma vez por sessão ou a pedido)."""
    if REPORT_LIST_KEY not in st.session_state:
        data, error = get_json("/reports", {"limit": LIST_PAGE_SIZE})
        if error:
            st.error(error)
            return None
        st.session_state[REPORT_LIST_KEY] = (data or {}).get("items", [])
    items: list[dict[str, Any]] = st.session_state[REPORT_LIST_KEY]
    return items


def _report_label(item: dict[str, Any]) -> str:
    created = (item.get("created_at") or "")[:16].replace("T", " ")
    return f"{created or t('reports.unknown_date')} · {item['report_id'][:SHORT_ID_LENGTH]}…"


def _show_existing_reports() -> None:
    if st.button(t("reports.refresh")):
        st.session_state.pop(REPORT_LIST_KEY, None)
    items = _load_report_list()
    if items is None:
        return
    if not items:
        st.info(t("reports.none"))
        return
    st.caption(t("reports.recent", count=len(items)))
    report_ids = [item["report_id"] for item in items]
    last_id = st.session_state.last_report_id
    selected = st.selectbox(
        t("reports.select"),
        options=items,
        index=report_ids.index(last_id) if last_id in report_ids else 0,
        format_func=_report_label,
    )
    st.write(t("reports.report_id", report_id=selected["report_id"]))
    session_info = st.session_state.generated_reports.get(selected["report_id"])
    details_col, download_col = st.columns(2)
    with details_col:
        if session_info and st.button(t("reports.view_details")):
            st.json(session_info)
    with download_col:
        if st.button(t("reports.download")):
            _download_report(selected["report_id"])


st.title(t("reports.title"))

st.session_state.setdefault("generated_reports", {})
st.session_state.setdefault("last_report_id", None)

st.subheader(t("reports.new"))
st.info(t("reports.new_info"))

with st.form("manual_report_form"):
    col1, col2 = st.columns(2)
    with col1:
        beam_length = st.number_input(t("reports.beam_length"), min_value=0.1, value=5.0, step=0.1)
        beam_width = st.number_input(t("reports.beam_width"), min_value=0.01, value=0.3, step=0.01)
        beam_height = st.number_input(
            t("reports.beam_height"), min_value=0.01, value=0.5, step=0.01
        )
    with col2:
        youngs_modulus_gpa = st.number_input(
            t("structural.youngs"), min_value=1.0, value=200.0, step=1.0
        )
        density = st.number_input(t("structural.density"), min_value=1.0, value=7850.0, step=10.0)
        yield_stress_mpa = st.number_input(
            t("structural.yield"), min_value=1.0, value=250.0, step=1.0
        )
    point_load_kn = st.number_input(t("structural.point_load"), min_value=0.0, value=10.0, step=0.5)
    st.caption(t("reports.add_context"))
    chosen = {
        name: _context_checkbox(label, page, loader())
        for name, (label, page, loader) in CONTEXT_SECTIONS.items()
    }
    submitted = st.form_submit_button(t("reports.generate"), type="secondary")

if submitted:
    _generate_report(
        {
            "length": beam_length,
            "width": beam_width,
            "height": beam_height,
            "youngs_modulus": youngs_modulus_gpa * GPA_TO_PA,
            "density": density,
            "yield_stress": yield_stress_mpa * MPA_TO_PA,
            "point_loads": [{"position": beam_length / 2, "magnitude": point_load_kn * KN_TO_N}],
            "supports": [
                {"position": 0.0, "type": "pin"},
                {"position": beam_length, "type": "roller"},
            ],
        },
        {name: CONTEXT_SECTIONS[name][2]() if wanted else None for name, wanted in chosen.items()},
    )

st.subheader(t("reports.existing"))
_show_existing_reports()

with st.expander(t("reports.how_to")):
    st.markdown(t("reports.how_to_text"))

render_sidebar()
render_disclaimer_banner()
