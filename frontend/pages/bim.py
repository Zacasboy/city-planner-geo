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
from frontend.components.i18n import t
from frontend.components.materials_client import fetch_catalogue_per_m3, fetch_ifc_quantities
from frontend.components.sidebar import render_sidebar

RESULT_KEY = "bim_result"
CATALOGUE_KEY = "bim_catalogue"
MAX_IFC_MB = 25
BYTES_PER_MB = 1024 * 1024
KG_PER_TONNE = 1000.0
CLASS_COLUMNS = {
    "count": "bim.col_elements",
    "volume_m3": "bim.col_volume",
    "area_m2": "bim.col_area",
    "length_m": "bim.col_length",
    "without_volume_count": "bim.col_without_volume",
}

st.title(t("bim.title"))
st.write(t("bim.intro", max_mb=MAX_IFC_MB))


def _class_table(data: dict[str, Any]) -> pd.DataFrame:
    columns = {name: t(key) for name, key in CLASS_COLUMNS.items()}
    if not data["by_class"]:
        return pd.DataFrame(columns=list(columns.values()))
    table = pd.DataFrame(data["by_class"])
    class_column = t("bim.col_class")
    table[class_column] = [
        name if in_total else t("bim.not_in_total", name=name)
        for name, in_total in zip(table["ifc_class"], table["in_total"], strict=True)
    ]
    return table.set_index(class_column)[list(columns)].rename(columns=columns)


def _render_quantities(data: dict[str, Any]) -> None:
    col1, col2, col3 = st.columns(3)
    col1.metric(t("bim.col_elements"), data["elements_total"])
    col2.metric(t("bim.total_volume"), f"{data['total_volume_m3']:.1f} m³")
    col3.metric(t("bim.schema"), data["schema_name"])
    if data["project_name"]:
        st.caption(t("bim.project", name=data["project_name"]))
    for warning in data["warnings"]:
        st.warning(warning)
    classes = _class_table(data)
    if classes.empty:
        st.info(t("bim.no_elements"))
        return
    st.dataframe(classes, width="stretch")
    st.download_button(
        t("bim.download_quantities"),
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
    st.subheader(t("bim.carbon_title"))
    st.caption(t("bim.carbon_intro"))
    metric = st.radio(
        t("materials.carbon"),
        ["fossil", "total"],
        horizontal=True,
        format_func=lambda name: t(f"materials.metric_{name}"),
    )
    catalogue = _load_catalogue(metric or "fossil")
    if not catalogue or not data["by_material"]:
        return
    options = [NOT_ASSIGNED, *(label(material) for material in catalogue)]
    assignments = [
        st.selectbox(
            f"{item['material']} ({item['volume_m3']:.1f} m³)",
            options,
            format_func=lambda option: t("bim.not_assigned") if option == NOT_ASSIGNED else option,
            key=f"assign_{position}_{item['material']}",
        )
        or NOT_ASSIGNED
        for position, item in enumerate(data["by_material"])
    ]
    rows, total_kg, unassigned_m3 = estimate(data["by_material"], assignments, catalogue)
    if unassigned_m3 >= sum(item["volume_m3"] for item in data["by_material"]):
        st.info(t("bim.assign_first"))
        return
    table = pd.DataFrame(rows)
    st.dataframe(table, hide_index=True, width="stretch")
    st.metric(t("bim.carbon_total"), f"{total_kg / KG_PER_TONNE:.1f} t CO₂e")
    if unassigned_m3 > 0:
        st.warning(t("bim.unassigned", volume=f"{unassigned_m3:.1f}"))
    without_volume = sum(row["without_volume_count"] for row in data["by_class"])
    if without_volume:
        st.warning(t("bim.without_volume", count=without_volume))
    st.download_button(
        t("bim.download_carbon"),
        to_safe_csv(table),
        file_name="ifc_carbon_a1_a3.csv",
        mime="text/csv",
    )


def _signature(content: bytes, proxies: bool) -> str:
    return f"{hashlib.sha256(content).hexdigest()}:{proxies}"


uploaded = st.file_uploader(t("bim.file"), type=["ifc"])
include_proxies = st.checkbox(t("bim.proxies"))
content = uploaded.getvalue() if uploaded is not None else b""
too_big = len(content) > MAX_IFC_MB * BYTES_PER_MB
if too_big:
    st.error(t("bim.too_big", max_mb=MAX_IFC_MB))
if uploaded is not None and not too_big and st.button(t("bim.extract"), type="primary"):
    with st.spinner(t("bim.reading")):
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
