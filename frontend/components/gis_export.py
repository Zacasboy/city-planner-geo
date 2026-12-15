"""Exportação de camadas para QGIS/ArcGIS (T3.4): GeoJSON, GeoPackage ou Shapefile."""

from typing import Any

import streamlit as st

from frontend.components.backend_client import post_for_file
from frontend.components.i18n import t

FORMATS = {"GeoPackage (.gpkg)": "gpkg", "Shapefile (.zip)": "shp", "GeoJSON": "geojson"}


def polygon_layer(
    geometry: dict[str, Any], properties: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Uma FeatureCollection com uma só geometria, para usar como camada."""
    feature = {"type": "Feature", "geometry": geometry, "properties": properties or {}}
    return {"type": "FeatureCollection", "features": [feature]}


def render_gis_export(layers: dict[str, dict[str, Any]], basename: str, key: str) -> None:
    """Mostra a escolha do formato, pede o ficheiro ao backend e oferece o download.

    Args:
        layers: Nome da camada → FeatureCollection GeoJSON em EPSG:4326.
        basename: Nome base do ficheiro (letras, dígitos, ``_`` e ``-``).
        key: Prefixo único das chaves dos widgets nesta página.
    """
    label = st.selectbox(t("export.format"), list(FORMATS), key=f"{key}_format")
    fmt = FORMATS[label or next(iter(FORMATS))]
    st.caption(t("export.layers", layers=", ".join(layers), note=t(f"export.notes_{fmt}")))
    state_key = f"{key}_file"
    if st.button(t("export.prepare"), key=f"{key}_prepare"):
        with st.spinner(t("export.preparing")):
            result, error = post_for_file(
                f"/export/{fmt}", {"layers": layers}, {"basename": basename}
            )
        if error:
            st.session_state.pop(state_key, None)
            st.error(error)
        else:
            st.session_state[state_key] = {"fmt": fmt, "layers": list(layers), "file": result}
    prepared = st.session_state.get(state_key)
    if prepared and prepared["fmt"] == fmt and prepared["layers"] == list(layers):
        content, filename = prepared["file"]
        st.download_button(
            t("export.download", filename=filename), content, file_name=filename, key=f"{key}_dl"
        )
