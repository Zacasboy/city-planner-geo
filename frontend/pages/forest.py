"""Painel florestal.

T1.10: sobreposição de uma área com o regime florestal (DGT), com dados reais.
"""

from typing import Any

import pandas as pd
import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.forest_client import fetch_forest_overlap
from frontend.components.i18n import t
from frontend.components.map_selector import render_map_selector, validate_polygon
from frontend.components.sidebar import render_sidebar

RESULT_KEY = "forest_result"
HECTARES_PER_KM2 = 100
FEATURE_COLUMNS = ["codigo", "nome", "tipologia", "regime", "overlap_ha"]

st.title(t("forest.title"))
st.write(t("forest.intro"))


def _render_result(data: dict[str, Any]) -> None:
    if data["details"].get("outside_coverage"):
        st.info(t("forest.outside"))
        return
    col1, col2, col3 = st.columns(3)
    col1.metric(t("forest.overlap"), f"{data['overlap_area_km2'] * HECTARES_PER_KM2:.2f} ha")
    col2.metric(t("forest.share"), f"{data['percentage_covered']:.1f} %")
    col3.metric(t("forest.areas"), data["details"]["features_count"])
    features = pd.DataFrame(data["details"]["features"])
    if features.empty:
        st.info(t("forest.none"))
    else:
        features["overlap_ha"] = features["overlap_km2"] * HECTARES_PER_KM2
        st.dataframe(
            features[FEATURE_COLUMNS].sort_values("overlap_ha", ascending=False),
            hide_index=True,
            width="stretch",
        )
    for warning in data["details"]["warnings"]:
        st.caption(warning)


polygon = render_map_selector(key="forest_map")

if polygon is None:
    st.info(t("map.draw_first"))
else:
    is_valid, error_msg = validate_polygon(polygon)
    if not is_valid:
        st.error(t("map.invalid", error=error_msg))
    else:
        if st.button(t("forest.check"), type="primary"):
            with st.spinner(t("forest.querying")):
                data, error = fetch_forest_overlap(polygon)
            if error:
                st.session_state.pop(RESULT_KEY, None)
                st.error(error)
            else:
                st.session_state[RESULT_KEY] = {"polygon": polygon, "data": data}
        stored = st.session_state.get(RESULT_KEY)
        if stored and stored["polygon"] == polygon:
            _render_result(stored["data"])

render_sidebar()
render_disclaimer_banner()
