"""Morfologia urbana.

T2.1/T2.7: métricas de uma área a partir dos edifícios do OpenBuildingMap.
T2.6: vista 3D (PyDeck) e comparação com a faixa envolvente.
T4.1: fonte DBSM (JRC) nos 27 países da UE, por omissão.
"""

import json
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from frontend.components.building_3d import footprints_geojson, render_building_3d
from frontend.components.calibration import calibration_selector
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.gis_export import polygon_layer, render_gis_export
from frontend.components.i18n import t
from frontend.components.map_selector import render_map_selector, validate_polygon
from frontend.components.morphology_client import fetch_context, fetch_morphology
from frontend.components.sidebar import render_sidebar

RESULT_KEY = "morphology_result"
LOW_HEIGHT_COVERAGE_PERCENT = 50
HECTARES_PER_M2 = 1e-4
PERCENT_TOTAL = 100.0
CONTEXT_KEY = "morphology_context"
BUFFER_OPTIONS = (250, 500, 1000, 1500)
DEFAULT_BUFFER_M = 500
SOURCES = ("dbsm", "auto")

st.title(t("morphology.title"))
st.write(t("morphology.intro"))


def _summary_table(data: dict[str, Any]) -> pd.DataFrame:
    rows = {
        "Area (ha)": data["analysis_area_m2"] * HECTARES_PER_M2,
        "Buildings": data["building_count"],
        **data["density_metrics"],
        **data["height_metrics"],
        **data["height_percentiles"],
        "built_up_percentage": data["occupation_metrics"]["built_up_percentage"],
        **data["building_type_metrics"],
    }
    return pd.DataFrame({"metric": list(rows), "value": list(rows.values())})


def _render_type_chart(metrics: dict[str, float]) -> None:
    """Percentagem de edifícios por tipo, com o resto como "other / unknown"."""
    types = {name.removesuffix("_percentage"): value for name, value in metrics.items()}
    types[t("morphology.other_unknown")] = max(0.0, PERCENT_TOTAL - sum(types.values()))
    chart = (
        alt.Chart(pd.DataFrame({"type": list(types), "percent": list(types.values())}))
        .mark_bar()
        .encode(
            x=alt.X("type:N", sort=None, title=None),
            y=alt.Y(
                "percent:Q",
                title=t("morphology.pct_buildings"),
                scale=alt.Scale(domain=[0, PERCENT_TOTAL]),
            ),
        )
    )
    st.altair_chart(chart, width="stretch")


def _format_difference(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.0f} %"


def _comparison_table(comparison: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                t("morphology.col_metric"): row["label"],
                t("morphology.col_unit"): row["unit"],
                t("morphology.col_area"): row["area_value"],
                t("morphology.col_surroundings"): row["context_value"],
                t("morphology.col_difference"): _format_difference(row["difference_percent"]),
            }
            for row in comparison["rows"]
        ]
    )


def _render_comparison(polygon: dict[str, Any], data_source: str, region: str | None) -> None:
    """Compara a área com a faixa que a rodeia (não é a média oficial da região)."""
    buffer_m = st.select_slider(t("morphology.buffer"), BUFFER_OPTIONS, value=DEFAULT_BUFFER_M)
    if st.button(t("morphology.compare")):
        with st.spinner(t("morphology.reading_surroundings")):
            comparison, error = fetch_context(polygon, buffer_m, data_source, region)
        if error:
            st.session_state.pop(CONTEXT_KEY, None)
            st.error(error)
        else:
            st.session_state[CONTEXT_KEY] = {
                "polygon": polygon,
                "source": (data_source, region),
                "data": comparison,
            }
    stored = st.session_state.get(CONTEXT_KEY)
    if not stored or (stored["polygon"], stored.get("source")) != (polygon, (data_source, region)):
        return
    comparison = stored["data"]
    st.caption(
        t(
            "morphology.compare_counts",
            area=comparison["area_building_count"],
            context=comparison["context_building_count"],
            buffer=comparison["buffer_m"],
        )
    )
    st.dataframe(_comparison_table(comparison), hide_index=True, width="stretch")
    for note in comparison["notes"]:
        st.caption(note)


def _render_export(polygon: dict[str, Any], data: dict[str, Any]) -> None:
    attribution = data["details"].get("attribution", data["data_source_used"])
    layers = {"area": polygon_layer(polygon, {"area_m2": data["analysis_area_m2"]})}
    footprints = data.get("footprints") or []
    if footprints:
        layers["buildings"] = json.loads(footprints_geojson(footprints, attribution))
    render_gis_export(layers, "morphology", key="morphology_export")
    st.caption(t("morphology.data", attribution=attribution))


def _render_result(data: dict[str, Any]) -> None:
    details = data["details"]
    coverage = details["height_coverage_percent"]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t("morphology.buildings"), data["building_count"])
    col2.metric(
        t("morphology.built_up"), f"{data['occupation_metrics']['built_up_percentage']:.1f} %"
    )
    col3.metric(
        t("morphology.density"), f"{data['density_metrics']['building_density_per_km2']:.0f} /km²"
    )
    col4.metric(t("morphology.avg_height"), f"{data['height_metrics']['average_height_m']:.1f} m")
    if data["building_count"] and coverage < LOW_HEIGHT_COVERAGE_PERCENT:
        st.warning(t("morphology.low_coverage", coverage=f"{coverage:.0f}"))
    typology = data.get("typology")
    if typology:
        st.subheader(t("morphology.type", label=typology["label"]))
        reasons = "; ".join(typology["reasons"])
        st.caption(t("morphology.because", reasons=reasons, disclaimer=typology["disclaimer"]))
    _render_type_chart(data["building_type_metrics"])
    st.dataframe(_summary_table(data), hide_index=True, width="stretch")
    st.download_button(
        t("morphology.download_csv"),
        _summary_table(data).to_csv(index=False),
        file_name="morphology_metrics.csv",
        mime="text/csv",
    )
    for note in details.get("notes", []):
        st.caption(note)
    st.caption(
        t("morphology.data", attribution=details.get("attribution", data["data_source_used"]))
    )


polygon = render_map_selector(key="morphology_map")

if polygon is None:
    st.info(t("map.draw_first"))
else:
    is_valid, error_msg = validate_polygon(polygon)
    if not is_valid:
        st.error(t("map.invalid", error=error_msg))
    else:
        source = st.radio(
            t("morphology.source"),
            SOURCES,
            format_func=lambda name: t(f"morphology.source_{name}"),
            horizontal=True,
        )
        region = calibration_selector() if source == "auto" else None
        if st.button(t("morphology.analyse"), type="primary"):
            with st.spinner(t("morphology.reading")):
                data, error = fetch_morphology(polygon, source, region)
            if error:
                st.session_state.pop(RESULT_KEY, None)
                st.error(error)
            else:
                st.session_state[RESULT_KEY] = {
                    "polygon": polygon,
                    "source": (source, region),
                    "data": data,
                }
        stored = st.session_state.get(RESULT_KEY)
        if stored and (stored["polygon"], stored.get("source")) == (polygon, (source, region)):
            overview_tab, view_3d_tab, compare_tab, export_tab = st.tabs(
                [
                    t("morphology.tab_metrics"),
                    t("morphology.tab_3d"),
                    t("morphology.compare"),
                    t("morphology.tab_export"),
                ]
            )
            with overview_tab:
                _render_result(stored["data"])
            with view_3d_tab:
                render_building_3d(stored["data"])
            with compare_tab:
                _render_comparison(polygon, source, region)
            with export_tab:
                _render_export(polygon, stored["data"])

render_sidebar()
render_disclaimer_banner()
