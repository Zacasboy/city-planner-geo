"""Seletor de área no mapa.

T1.9: MapSelector (desenho de polígono, validação, envio). A última área válida fica na sessão
e é reutilizada pelas outras páginas até o utilizador desenhar outra.
"""

from typing import Any

import folium
import streamlit as st
from folium.plugins import Draw
from streamlit_folium import st_folium

from frontend.components.backend_client import post_json

LISBON_CENTER = [38.7223, -9.1393]
DEFAULT_ZOOM = 12
MIN_POLYGON_POINTS = 4  # o primeiro e o último ponto coincidem
SHARED_AREA_KEY = "shared_area"
AREA_SUMMARY_KEY = "shared_area_summary"
M2_PER_HECTARE = 10_000
SHARED_AREA_STYLE = {"color": "#e5883b", "weight": 2, "dashArray": "6 4", "fillOpacity": 0.1}


def _draw_tool() -> Draw:
    return Draw(
        export=True,
        filename="my_data",
        position="topleft",
        draw_options={
            "polyline": False,
            "rectangle": False,
            "circle": False,
            "marker": False,
            "circlemarker": False,
            "polygon": {
                "allowIntersection": False,
                "drawError": {"color": "#e1e100", "message": "Overlapping not allowed"},
                "shapeOptions": {"color": "#6bc2e5", "weight": 2, "opacity": 1},
            },
        },
        edit_options={"edit": False, "remove": True},
    )


def render_map_selector(key: str = "map_selector") -> dict[str, Any] | None:
    """Mostra um mapa com ferramentas de desenho de polígonos.

    Args:
        key: Chave do componente Streamlit.

    Returns:
        A geometria GeoJSON do último polígono desenhado, ou None.
    """
    shared = shared_area()
    folium_map = folium.Map(location=LISBON_CENTER, zoom_start=DEFAULT_ZOOM, tiles="OpenStreetMap")
    if shared is not None:
        folium.GeoJson(
            shared, name="Selected area", style_function=lambda _: SHARED_AREA_STYLE
        ).add_to(folium_map)
        folium_map.fit_bounds(_bounds(shared))
    _draw_tool().add_to(folium_map)
    map_data = st_folium(folium_map, width=700, height=500, key=key)

    drawings = (map_data or {}).get("all_drawings")
    if not drawings:
        if shared is not None:
            st.caption("Using the area selected earlier (dashed). Draw a polygon to replace it.")
        return shared

    geometry: dict[str, Any] = drawings[-1]["geometry"]
    if geometry["type"] != "Polygon":
        st.info("Please draw a polygon.")
        return None
    if len(geometry["coordinates"][0]) < MIN_POLYGON_POINTS:
        st.warning("Drawn polygon is too small (less than 4 points). Please draw a larger polygon.")
        return None
    if geometry != shared:
        st.session_state[SHARED_AREA_KEY] = geometry
        st.session_state.pop(AREA_SUMMARY_KEY, None)
    return geometry


def _bounds(geometry: dict[str, Any]) -> list[list[float]]:
    ring = geometry["coordinates"][0]
    lngs = [point[0] for point in ring]
    lats = [point[1] for point in ring]
    return [[min(lats), min(lngs)], [max(lats), max(lngs)]]


def shared_area() -> dict[str, Any] | None:
    """Devolve a área selecionada nesta sessão (em qualquer página), ou None."""
    area: dict[str, Any] | None = st.session_state.get(SHARED_AREA_KEY)
    return area


def clear_shared_area() -> None:
    """Esquece a área selecionada e as suas medidas."""
    st.session_state.pop(SHARED_AREA_KEY, None)
    st.session_state.pop(AREA_SUMMARY_KEY, None)


def validate_polygon(polygon_geojson: dict[str, Any] | None) -> tuple[bool, str]:
    """Valida a geometria de um polígono GeoJSON.

    Args:
        polygon_geojson: Geometria do tipo Polygon.

    Returns:
        Um par (é_válido, mensagem_de_erro); a mensagem é vazia se for válido.
    """
    if not polygon_geojson or polygon_geojson.get("type") != "Polygon":
        return False, "Invalid polygon geometry"
    try:
        coords = polygon_geojson["coordinates"][0]
    except (KeyError, IndexError, TypeError) as e:
        return False, f"Validation error: {e}"
    if len(coords) < MIN_POLYGON_POINTS:
        return False, "Polygon must have at least 4 points"
    if coords[0] != coords[-1]:
        return False, "Polygon must be closed (first and last points must match)"
    return True, ""


def send_polygon_to_backend(polygon_geojson: dict[str, Any]) -> tuple[bool, str]:
    """Valida e mede a área no backend (``POST /geo/area``) e guarda-a para as outras páginas.

    Args:
        polygon_geojson: Geometria validada no cliente.

    Returns:
        Um par (sucesso, mensagem). As medidas ficam em ``st.session_state["shared_area_summary"]``.
    """
    summary, error = post_json("/geo/area", {"geojson": polygon_geojson})
    if error or summary is None:
        return False, error or "The backend returned no result."
    st.session_state[SHARED_AREA_KEY] = polygon_geojson
    st.session_state[AREA_SUMMARY_KEY] = summary
    hectares = summary["area_m2"] / M2_PER_HECTARE
    return True, f"Area accepted: {summary['area_m2']:,.0f} m² ({hectares:.2f} ha)"
