"""Modelos IFC.

T2.7: quantidades (volume, área, comprimento) de um ficheiro IFC e carbono incorporado A1-A3
com os materiais do catálogo que o utilizador atribuir a cada material do modelo.
"""

import hashlib
from typing import Any

import pandas as pd
import streamlit as st

from frontend.components.bim_carbon import NOT_ASSIGNED, estimate, label
from frontend.components.csv_export import to_safe_csv
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.materials_client import fetch_catalogue_per_m3, fetch_ifc_quantities
from frontend.components.sidebar import render_sidebar

RESULT_KEY = "bim_result"
CATALOGUE_KEY = "bim_catalogue"
MAX_IFC_MB = 25
BYTES_PER_MB = 1024 * 1024
KG_PER_TONNE = 1000.0
CLASS_COLUMNS = {
    "ifc_class": "IFC class",
    "count": "Elements",
    "volume_m3": "Volume (m³)",
    "area_m2": "Area (m²)",
    "length_m": "Length (m)",
    "without_volume_count": "Without volume",
}

st.title("🏢 IFC Quantities")
st.write(
    f"Upload an IFC model (up to {MAX_IFC_MB} MB) to get volumes, areas and lengths per element "
    "class and per material, and an estimate of embodied carbon (A1-A3)."
)


def _class_table(data: dict[str, Any]) -> pd.DataFrame:
    if not data["by_class"]:
        return pd.DataFrame(
            columns=[name for name in CLASS_COLUMNS.values() if name != "IFC class"]
        )
    table = pd.DataFrame(data["by_class"])
    table["IFC class"] = [
        name if in_total else f"{name} (not in total)"
        for name, in_total in zip(table["ifc_class"], table["in_total"], strict=True)
    ]
    columns = {name: title for name, title in CLASS_COLUMNS.items() if name != "ifc_class"}
    return table.set_index("IFC class")[list(columns)].rename(columns=columns)


def _render_quantities(data: dict[str, Any]) -> None:
    col1, col2, col3 = st.columns(3)
    col1.metric("Elements", data["elements_total"])
    col2.metric("Total volume", f"{data['total_volume_m3']:.1f} m³")
    col3.metric("Schema", data["schema_name"])
    if data["project_name"]:
        st.caption(f"Project: {data['project_name']}")
    for warning in data["warnings"]:
        st.warning(warning)
    classes = _class_table(data)
    if classes.empty:
        st.info("This model has no building elements with quantities.")
        return
    st.dataframe(classes, width="stretch")
    st.download_button(
        "Download quantities per class (CSV)",
        to_safe_csv(classes, index=True),
        file_name="ifc_quantities.csv",
        mime="text/csv",
    )
    for note in data["notes"]:
        st.caption(note)


def _load_catalogue(carbon_metric: str) -> list[dict[str, Any]]:
    cached = st.session_state.get(CATALOGUE_KEY)
    if cached and cached["metric"] == carbon_metric:
        return list(cached["materials"])
    materials, error = fetch_catalogue_per_m3(carbon_metric)
    if error:
        st.error(error)
        return []
    st.session_state[CATALOGUE_KEY] = {"metric": carbon_metric, "materials": materials}
    return materials


def _render_carbon(data: dict[str, Any]) -> None:
    st.subheader("Embodied carbon (A1-A3)")
    st.caption(
        "Choose the catalogue material that best matches each IFC material. Production stages "
        "only: no transport, construction, use or end of life. Composite materials need a "
        "judgement call; leave them unassigned if unsure."
    )
    metric = st.radio("Carbon", ["fossil", "total"], horizontal=True)
    catalogue = _load_catalogue(metric or "fossil")
    if not catalogue or not data["by_material"]:
        return
    options = [NOT_ASSIGNED, *(label(material) for material in catalogue)]
    assignments = [
        st.selectbox(
            f"{item['material']} ({item['volume_m3']:.1f} m³)",
            options,
            key=f"assign_{position}_{item['material']}",
        )
        or NOT_ASSIGNED
        for position, item in enumerate(data["by_material"])
    ]
    rows, total_kg, unassigned_m3 = estimate(data["by_material"], assignments, catalogue)
    if unassigned_m3 >= sum(item["volume_m3"] for item in data["by_material"]):
        st.info("Assign at least one material to see the carbon estimate.")
        return
    table = pd.DataFrame(rows)
    st.dataframe(table, hide_index=True, width="stretch")
    st.metric("Embodied carbon A1-A3", f"{total_kg / KG_PER_TONNE:.1f} t CO₂e")
    if unassigned_m3 > 0:
        st.warning(f"{unassigned_m3:.1f} m³ have no material assigned and are not counted.")
    without_volume = sum(row["without_volume_count"] for row in data["by_class"])
    if without_volume:
        st.warning(
            f"{without_volume} elements have no usable volume and are not in this estimate, "
            "so the real figure is higher."
        )
    st.download_button(
        "Download carbon estimate (CSV)",
        to_safe_csv(table),
        file_name="ifc_carbon_a1_a3.csv",
        mime="text/csv",
    )


def _signature(content: bytes, proxies: bool) -> str:
    return f"{hashlib.sha256(content).hexdigest()}:{proxies}"


uploaded = st.file_uploader("IFC file", type=["ifc"])
include_proxies = st.checkbox(
    "Include IfcBuildingElementProxy in the total (often placeholders; off by default)"
)
content = uploaded.getvalue() if uploaded is not None else b""
too_big = len(content) > MAX_IFC_MB * BYTES_PER_MB
if too_big:
    st.error(f"This file is larger than {MAX_IFC_MB} MB, the upload limit.")
if uploaded is not None and not too_big and st.button("Extract quantities", type="primary"):
    with st.spinner("Reading the model..."):
        result, error = fetch_ifc_quantities(content, include_proxies)
    if error or result is None:
        st.session_state.pop(RESULT_KEY, None)
        st.error(error)
    else:
        st.session_state[RESULT_KEY] = {
            "signature": _signature(content, include_proxies),
            "data": result,
        }
stored = st.session_state.get(RESULT_KEY)
if (
    stored
    and uploaded is not None
    and not too_big
    and stored["signature"] == _signature(content, include_proxies)
):
    _render_quantities(stored["data"])
    _render_carbon(stored["data"])

render_sidebar()
render_disclaimer_banner()
