"""Cobertura do solo (ESA WorldCover) da área escolhida, em qualquer país."""

from typing import Any

import pandas as pd
import streamlit as st

from frontend.components.backend_client import post_json
from frontend.components.i18n import t

LAND_COVER_PATH = "/ecology/land-cover"
RESULT_KEY = "land_cover_result"
M2_PER_HECTARE = 10_000


def fetch_land_cover(geometry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """Pede ao backend a cobertura do solo de uma área.

    Args:
        geometry: Polígono GeoJSON em EPSG:4326.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    return post_json(LAND_COVER_PATH, {"geojson": geometry})


def _render_result(data: dict[str, Any]) -> None:
    col1, col2 = st.columns(2)
    col1.metric(t("land_cover.vegetation"), f"{data['vegetation_percentage']:.1f} %")
    col2.metric(t("land_cover.area"), f"{data['area_m2'] / M2_PER_HECTARE:.2f} ha")
    if data["classes"]:
        table = pd.DataFrame(
            {
                "class": [t(f"land_cover.class_{item['name']}") for item in data["classes"]],
                "percentage": [item["percentage"] for item in data["classes"]],
                "area_ha": [item["area_m2"] / M2_PER_HECTARE for item in data["classes"]],
            }
        )
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            column_config={
                "class": t("land_cover.class"),
                "percentage": st.column_config.ProgressColumn(
                    t("land_cover.share"), format="%.1f %%", min_value=0, max_value=100
                ),
                "area_ha": st.column_config.NumberColumn("ha", format="%.2f"),
            },
        )
    else:
        st.info(t("land_cover.none"))
    st.caption(data["attribution"])
    for note in data["notes"]:
        st.caption(note)


def render_land_cover(polygon: dict[str, Any]) -> None:
    """Mostra a secção de cobertura do solo de um polígono válido.

    Args:
        polygon: Polígono GeoJSON em EPSG:4326.
    """
    st.subheader(t("land_cover.title"))
    st.write(t("land_cover.intro"))
    if st.button(t("land_cover.query")):
        with st.spinner(t("land_cover.querying")):
            data, error = fetch_land_cover(polygon)
        if error:
            st.session_state.pop(RESULT_KEY, None)
            st.error(error)
        else:
            st.session_state[RESULT_KEY] = {"polygon": polygon, "data": data}
    stored = st.session_state.get(RESULT_KEY)
    if stored and stored["polygon"] == polygon:
        _render_result(stored["data"])
