"""Página de análise estrutural.

T1.11: vista estrutural (formulário e resultados).
"""

from typing import Any

import requests
import streamlit as st

from frontend.components.backend_client import get_json
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.settings import REQUEST_TIMEOUT_S, auth_headers, backend_url
from frontend.components.sidebar import render_sidebar

GPA_TO_PA = 1e9
MPA_TO_PA = 1e6
KN_TO_N = 1000
RECTANGULAR = "Rectangular"
PROFILE_FAMILIES = ["IPE", "HEA", "HEB"]
PROFILES_KEY = "steel_profiles"


def _profile_names(family: str) -> list[str]:
    """Nomes dos perfis de uma família, pedidos uma vez ao backend e guardados na sessão."""
    if PROFILES_KEY not in st.session_state:
        result, error = get_json("/structural/profiles")
        if error:
            st.warning(f"Could not load the profile catalogue. {error}")
            return []
        st.session_state[PROFILES_KEY] = [p["name"] for p in (result or {}).get("profiles", [])]
    names: list[str] = st.session_state[PROFILES_KEY]
    return [name for name in names if name.split()[0] == family]


def _show_results(result: dict[str, Any]) -> None:
    st.subheader("Analysis Results")
    deflection_col, stress_col, utilization_col = st.columns(3)
    with deflection_col:
        st.metric(
            "Max Deflection",
            f"{result['max_deflection'] * 1000:.2f} mm",
            help="Maximum downward displacement",
        )
    with stress_col:
        st.metric(
            "Max Stress",
            f"{result['max_stress'] / MPA_TO_PA:.1f} MPa",
            help="Maximum bending stress",
        )
    with utilization_col:
        st.metric(
            "Utilization Ratio",
            f"{result.get('utilization_ratio', 0):.2f}",
            help="Stress/Yield ratio (< 1.0 is safe)",
        )

    details = result.get("details", {})
    with st.expander("Analysis Details"):
        st.write(f"**Analysis Method:** {details.get('analysis_method', 'Unknown')}")
        for key, value in details.items():
            if key != "analysis_method":
                st.write(f"**{key.replace('_', ' ').title()}:** {value}")


def _analyze(beam_data: dict[str, Any]) -> None:
    try:
        with st.spinner("Analyzing beam..."):
            response = requests.post(
                f"{backend_url()}/structural/beam",
                json=beam_data,
                headers=auth_headers(),
                timeout=REQUEST_TIMEOUT_S,
            )
    except requests.exceptions.ConnectionError:
        st.error("Could not connect to backend. Please ensure the backend is running.")
        return
    except requests.exceptions.Timeout:
        st.error("Request timed out. Please try again.")
        return

    if response.status_code == requests.codes.ok:
        _show_results(response.json())
    else:
        st.error(f"Backend error: {response.status_code} - {response.text}")


st.title("🏗️ Structural Analysis - Steel Beam Calculator")

section_type = st.radio(
    "Cross-section",
    [RECTANGULAR, *PROFILE_FAMILIES],
    horizontal=True,
    help="A solid rectangle, or a hot-rolled steel profile (IPE, HEA, HEB)",
)
profile_options = [] if section_type == RECTANGULAR else _profile_names(section_type)

with st.form("beam_analysis_form"):
    st.subheader("Beam Properties")
    col1, col2 = st.columns(2)
    section_fields: dict[str, Any] = {}
    with col1:
        length = st.number_input(
            "Length (m)", min_value=0.1, value=5.0, step=0.1, help="Total length of the beam"
        )
        if profile_options:
            section_fields["profile"] = st.selectbox(
                "Profile", profile_options, help="Properties computed from EN 10365 dimensions"
            )
        else:
            section_fields["width"] = st.number_input(
                "Width (m)",
                min_value=0.01,
                value=0.3,
                step=0.01,
                help="Width of the beam cross-section",
            )
    with col2:
        if not profile_options:
            section_fields["height"] = st.number_input(
                "Height (m)",
                min_value=0.01,
                value=0.5,
                step=0.01,
                help="Height of the beam cross-section",
            )
        youngs_modulus_gpa = st.number_input(
            "Young's Modulus (GPa)",
            min_value=1.0,
            value=200.0,
            step=1.0,
            help="Modulus of elasticity of the material",
        )

    st.subheader("Material Properties")
    col3, col4 = st.columns(2)
    with col3:
        density = st.number_input(
            "Density (kg/m³)",
            min_value=1.0,
            value=7850.0,
            step=10.0,
            help="Density of the beam material",
        )
    with col4:
        yield_stress_mpa = st.number_input(
            "Yield Stress (MPa)",
            min_value=1.0,
            value=250.0,
            step=1.0,
            help="Yield strength of the material",
        )

    st.subheader("Loads and Supports")
    st.info(
        "This form uses a single point load at midspan and simple supports at both ends. "
        "The calculation (finite elements) also accepts other loads and supports through the API."
    )
    point_load_kn = st.number_input(
        "Point Load (kN)",
        min_value=0.0,
        value=10.0,
        step=0.5,
        help="Point load applied at midspan (positive downward)",
    )

    include_self_weight = st.checkbox(
        "Include the beam's self weight",
        value=True,
        help="Adds density x gravity x cross-section area as a uniform load",
    )

    submitted = st.form_submit_button("Analyze Beam", type="primary")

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

render_sidebar()
render_disclaimer_banner()
