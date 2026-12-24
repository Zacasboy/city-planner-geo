"""Painel ecológico.

T1.10: dashboard ecológico com dados reais do GBIF (objetivo O2).
"""

from typing import Any

import pandas as pd
import streamlit as st

from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.ecology_client import fetch_area_species
from frontend.components.i18n import t
from frontend.components.land_cover import render_land_cover
from frontend.components.map_selector import render_map_selector, validate_polygon
from frontend.components.sidebar import render_sidebar

RESULT_KEY = "ecology_result"
CHART_TOP_N = 15

st.title(t("ecology.title"))
st.write(t("ecology.intro"))


def _render_result(data: dict[str, Any]) -> None:
    species = pd.DataFrame(data["species"])
    col1, col2, col3 = st.columns(3)
    limit_suffix = "+" if data.get("species_limit_reached") else ""
    col1.metric(t("ecology.species_found"), f"{len(species)}{limit_suffix}")
    col2.metric(t("ecology.records_used"), data["total_records"])
    col3.metric(t("ecology.records_excluded"), data["records_excluded_by_license"])
    if species.empty:
        st.info(t("ecology.none"))
    else:
        top = species.head(CHART_TOP_N).set_index("scientific_name")["records"]
        st.subheader(t("ecology.top", count=min(CHART_TOP_N, len(species))))
        st.bar_chart(top)
        st.dataframe(
            species[["scientific_name", "records"]],
            hide_index=True,
            width="stretch",
        )
    st.caption(t("ecology.licenses", licenses=" / ".join(data["allowed_licenses"])))
    for note in data["notes"]:
        st.caption(note)


polygon = render_map_selector(key="ecology_map")

if polygon is None:
    st.info(t("map.draw_first"))
else:
    is_valid, error_msg = validate_polygon(polygon)
    if not is_valid:
        st.error(t("map.invalid", error=error_msg))
    else:
        if st.button(t("ecology.query"), type="primary"):
            with st.spinner(t("ecology.querying")):
                data, error = fetch_area_species(polygon)
            if error:
                st.session_state.pop(RESULT_KEY, None)
                st.error(error)
            else:
                st.session_state[RESULT_KEY] = {"polygon": polygon, "data": data}
        stored = st.session_state.get(RESULT_KEY)
        if stored and stored["polygon"] == polygon:
            _render_result(stored["data"])
        render_land_cover(polygon)

render_sidebar()
render_disclaimer_banner()
