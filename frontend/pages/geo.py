"""Página de seleção da área de análise.

T1.9: MapSelector (desenho de polígono, validação, envio). A área aceite pelo backend fica
disponível nas páginas Ecology, Forest e Morphology.
"""

from typing import Any

import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.gis_export import polygon_layer, render_gis_export
from frontend.components.i18n import t
from frontend.components.map_selector import (
    AREA_SUMMARY_KEY,
    M2_PER_HECTARE,
    clear_shared_area,
    render_map_selector,
    send_polygon_to_backend,
    shared_area,
    validate_polygon,
)
from frontend.components.sidebar import render_sidebar


def _show_summary(summary: dict[str, Any]) -> None:
    area_col, perimeter_col, centroid_col = st.columns(3)
    area_col.metric(t("geo.area"), f"{summary['area_m2'] / M2_PER_HECTARE:.2f} ha")
    perimeter_col.metric(t("geo.perimeter"), f"{summary['perimeter_m']:,.0f} m")
    centroid = summary["centroid"]
    centroid_col.metric(t("geo.centroid"), f"{centroid['lat']:.5f}, {centroid['lng']:.5f}")
    if not summary["within_mainland_portugal"]:
        st.warning(t("geo.outside_portugal"))


st.title(t("geo.title"))
st.write(t("geo.intro"))

polygon_geojson = render_map_selector(key="geo_map")

if polygon_geojson:
    is_valid, error_msg = validate_polygon(polygon_geojson)
    if is_valid:
        with st.expander(t("geo.coordinates")):
            st.json(polygon_geojson)
        if st.button(t("geo.send"), type="primary"):
            success, msg = send_polygon_to_backend(polygon_geojson)
            (st.success if success else st.error)(msg)
        summary = st.session_state.get(AREA_SUMMARY_KEY)
        if summary:
            _show_summary(summary)
            with st.expander(t("geo.export")):
                area_layer = polygon_layer(summary["geometry"], {"area_m2": summary["area_m2"]})
                render_gis_export({"area": area_layer}, "area", key="geo_export")
    else:
        st.error(t("geo.invalid", error=error_msg))
else:
    st.info(t("geo.draw_first"))

if shared_area() is not None and st.button(t("geo.clear")):
    clear_shared_area()
    st.rerun()

render_sidebar()
render_disclaimer_banner()
