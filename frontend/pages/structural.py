"""Página de análise estrutural.

T1.11: vista estrutural (formulário e resultados).
"""

from typing import Any

import requests
import streamlit as st

from frontend.components.backend_client import get_json
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.settings import REQUEST_TIMEOUT_S, auth_headers, backend_url
from frontend.components.sidebar import render_sidebar
from frontend.components.steel_reuse import render_steel_reuse

GPA_TO_PA = 1e9
MPA_TO_PA = 1e6
KN_TO_N = 1000
RECTANGULAR = "Rectangular"
PROFILE_FAMILIES = ["IPE", "HEA", "HEB"]
PROFILES_KEY = "steel_profiles"


def _catalogue() -> list[str]:
    """Nomes de todos os perfis, pedidos uma vez ao backend e guardados na sessão."""
    if PROFILES_KEY not in st.session_state:
        result, error = get_json("/structural/profiles")
        if error:
            st.warning(t("structural.catalogue_error", error=error))
            return []
        st.session_state[PROFILES_KEY] = [p["name"] for p in (result or {}).get("profiles", [])]
    names: list[str] = st.session_state[PROFILES_KEY]
    return names


def _profile_names(family: str) -> list[str]:
    """Nomes dos perfis de uma família."""
    return [name for name in _catalogue() if name.split()[0] == family]


def _show_results(result: dict[str, Any]) -> None:
    st.subheader(t("structural.results"))
    deflection_col, stress_col, utilization_col = st.columns(3)
    with deflection_col:
        st.metric(
            t("structural.max_deflection"),
            f"{result['max_deflection'] * 1000:.2f} mm",
            help=t("structural.max_deflection_help"),
        )
    with stress_col:
        st.metric(
            t("structural.max_stress"),
            f"{result['max_stress'] / MPA_TO_PA:.1f} MPa",
            help=t("structural.max_stress_help"),
        )
    with utilization_col:
        st.metric(
            t("structural.utilization"),
            f"{result.get('utilization_ratio', 0):.2f}",
            help=t("structural.utilization_help"),
        )

    details = result.get("details", {})
    with st.expander(t("structural.details")):
        method = details.get("analysis_method", t("structural.unknown"))
        st.write(t("structural.method", method=method))
        for key, value in details.items():
            if key != "analysis_method":
                st.write(f"**{key.replace('_', ' ').title()}:** {value}")


def _analyze(beam_data: dict[str, Any]) -> None:
    try:
        with st.spinner(t("structural.analyzing")):
            response = requests.post(
                f"{backend_url()}/structural/beam",
                json=beam_data,
                headers=auth_headers(),
                timeout=REQUEST_TIMEOUT_S,
            )
    except requests.exceptions.ConnectionError:
        st.error(t("structural.no_connection"))
        return
    except requests.exceptions.Timeout:
        st.error(t("structural.timeout"))
        return

    if response.status_code == requests.codes.ok:
        _show_results(response.json())
    else:
        st.error(t("structural.backend_error", status=response.status_code, text=response.text))


st.title(t("structural.title"))

section_type = st.radio(
    t("structural.cross_section"),
    [RECTANGULAR, *PROFILE_FAMILIES],
    horizontal=True,
    format_func=lambda option: t("structural.rectangular") if option == RECTANGULAR else option,
    help=t("structural.cross_section_help"),
)
profile_options = [] if section_type == RECTANGULAR else _profile_names(section_type)

with st.form("beam_analysis_form"):
    st.subheader(t("structural.beam_properties"))
    col1, col2 = st.columns(2)
    section_fields: dict[str, Any] = {}
    with col1:
        length = st.number_input(
            t("structural.length"),
            min_value=0.1,
            value=5.0,
            step=0.1,
            help=t("structural.length_help"),
        )
        if profile_options:
            section_fields["profile"] = st.selectbox(
                t("structural.profile"), profile_options, help=t("structural.profile_help")
            )
        else:
            section_fields["width"] = st.number_input(
                t("structural.width"),
                min_value=0.01,
                value=0.3,
                step=0.01,
                help=t("structural.width_help"),
            )
    with col2:
        if not profile_options:
            section_fields["height"] = st.number_input(
                t("structural.height"),
                min_value=0.01,
                value=0.5,
                step=0.01,
                help=t("structural.height_help"),
            )
        youngs_modulus_gpa = st.number_input(
            t("structural.youngs"),
            min_value=1.0,
            value=200.0,
            step=1.0,
            help=t("structural.youngs_help"),
        )

    st.subheader(t("structural.material_properties"))
    col3, col4 = st.columns(2)
    with col3:
        density = st.number_input(
            t("structural.density"),
            min_value=1.0,
            value=7850.0,
            step=10.0,
            help=t("structural.density_help"),
        )
    with col4:
        yield_stress_mpa = st.number_input(
            t("structural.yield"),
            min_value=1.0,
            value=250.0,
            step=1.0,
            help=t("structural.yield_help"),
        )

    st.subheader(t("structural.loads"))
    st.info(t("structural.loads_info"))
    point_load_kn = st.number_input(
        t("structural.point_load"),
        min_value=0.0,
        value=10.0,
        step=0.5,
        help=t("structural.point_load_help"),
    )

    include_self_weight = st.checkbox(
        t("structural.self_weight"),
        value=True,
        help=t("structural.self_weight_help"),
    )

    submitted = st.form_submit_button(t("structural.analyze"), type="primary")

if submitted:
    _analyze(
        {
            "length": length,
            **section_fields,
            "youngs_modulus": youngs_modulus_gpa * GPA_TO_PA,
            "density": density,
            "yield_stress": yield_stress_mpa * MPA_TO_PA,
            "include_self_weight": include_self_weight,
            "point_loads": [{"position": length / 2, "magnitude": point_load_kn * KN_TO_N}],
            "supports": [
                {"position": 0.0, "type": "pin"},
                {"position": length, "type": "roller"},
            ],
        }
    )

st.divider()
render_steel_reuse(_catalogue())
render_sidebar()
render_disclaimer_banner()
