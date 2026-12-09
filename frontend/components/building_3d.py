"""Vista 3D dos edifícios (PyDeck): pegadas extrudidas pela altura (T2.6).

Representação de blocos (LoD1): não é um modelo realista nem tem sombras; serve para ler
volumes, alturas e a origem dos dados. As alturas desconhecidas aparecem com altura fixa.
"""

import json
import math
from typing import Any

import pydeck as pdk
import streamlit as st

COLOR_MODES = ("Height", "Building type", "Height source")
BASEMAPS = {"Light": "light", "Dark": "dark", "Streets": "road"}
DEFAULT_PITCH = 55
DEFAULT_BEARING = -25
FRAME_PX = 700
TILE_PX = 512
EARTH_CIRCUMFERENCE_M = 40_075_016.0
METERS_PER_DEGREE = 111_320.0
MIN_ZOOM = 11.0
MAX_ZOOM = 19.0
FALLBACK_LAT_LNG = (38.72, -9.14)
OUTLINE_COLOR = [40, 40, 40, 120]
FILL_ALPHA = 235

HEIGHT_CLASSES = (
    (10.0, [66, 133, 244], "🟦", "under 10 m"),
    (20.0, [52, 168, 83], "🟩", "10–20 m"),
    (35.0, [251, 188, 5], "🟨", "20–35 m"),
    (60.0, [255, 112, 67], "🟧", "35–60 m"),
    (math.inf, [217, 48, 38], "🟥", "60 m or more"),
)
TYPE_STYLES = {
    "residential": ([66, 133, 244], "🟦", "residential"),
    "commercial": ([251, 140, 0], "🟧", "commercial"),
    "industrial": ([120, 120, 130], "⬛", "industrial"),
}
OTHER_TYPE_STYLE = ([180, 180, 180], "⬜", "other / unknown")
SOURCE_STYLES = {
    "mock": ([171, 71, 188], "🟪", "simulated height (development data)"),
    "obm": ([46, 125, 50], "🟩", "height from OpenBuildingMap"),
    "gba_estimate": ([251, 140, 0], "🟧", "height estimated (GlobalBuildingAtlas)"),
}
UNKNOWN_SOURCE_STYLE = ([158, 158, 158], "⬜", "height unknown (drawn at 3 m)")


def _with_alpha(color: list[int]) -> list[int]:
    return [*color, FILL_ALPHA]


def height_color(height_m: float) -> list[int]:
    """Cor da classe de altura (sequência discreta, legível a olho nu)."""
    for limit, color, _emoji, _label in HEIGHT_CLASSES:
        if height_m < limit:
            return _with_alpha(color)
    return _with_alpha(HEIGHT_CLASSES[-1][1])


def _fill_color(footprint: dict[str, Any], mode: str) -> list[int]:
    if mode == "Building type":
        style = TYPE_STYLES.get(footprint.get("building_type") or "", OTHER_TYPE_STYLE)
        return _with_alpha(style[0])
    if mode == "Height source":
        if not footprint.get("height_known"):
            return _with_alpha(UNKNOWN_SOURCE_STYLE[0])
        style = SOURCE_STYLES.get(footprint.get("height_source") or "obm", UNKNOWN_SOURCE_STYLE)
        return _with_alpha(style[0])
    return height_color(footprint["height_m"])


def _tooltip_text(footprint: dict[str, Any]) -> str:
    if footprint.get("height_known"):
        height = f"Height: {footprint['height_m']:.1f} m"
    else:
        height = "Height: unknown (drawn at 3 m)"
    if footprint.get("height_source") == "gba_estimate":
        height += " (model estimate)"
    floors = footprint.get("floors")
    lines = [height, f"Floors: {floors}" if floors else "Floors: unknown"]
    return "\n".join([*lines, f"Type: {footprint.get('building_type') or 'unknown'}"])


def layer_rows(footprints: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    """Dados do PolygonLayer: polígono, altura, cor e texto do tooltip."""
    return [
        {
            "polygon": footprint["polygon"],
            "height_m": footprint["height_m"],
            "fill_color": _fill_color(footprint, mode),
            "info": _tooltip_text(footprint),
        }
        for footprint in footprints
    ]


def legend_lines(mode: str) -> list[str]:
    """Linhas da legenda para o modo de cor escolhido."""
    if mode == "Building type":
        styles = [*TYPE_STYLES.values(), OTHER_TYPE_STYLE]
    elif mode == "Height source":
        styles = [*SOURCE_STYLES.values(), UNKNOWN_SOURCE_STYLE]
    else:
        styles = [(color, emoji, label) for _limit, color, emoji, label in HEIGHT_CLASSES]
    return [f"{emoji} {label}" for _color, emoji, label in styles]


def view_state(footprints: list[dict[str, Any]], pitch: int, bearing: int) -> pdk.ViewState:
    """Câmara centrada nas pegadas, com o zoom ajustado à extensão."""
    points = [point for footprint in footprints for point in footprint["polygon"]]
    if not points:
        lat, lng = FALLBACK_LAT_LNG
        return pdk.ViewState(
            latitude=lat, longitude=lng, zoom=MAX_ZOOM - 3, pitch=pitch, bearing=bearing
        )
    lngs = [point[0] for point in points]
    lats = [point[1] for point in points]
    lat = (min(lats) + max(lats)) / 2
    metres_per_lng = METERS_PER_DEGREE * math.cos(math.radians(lat))
    extent_m = max(
        (max(lngs) - min(lngs)) * metres_per_lng, (max(lats) - min(lats)) * METERS_PER_DEGREE, 50.0
    )
    zoom = math.log2(
        FRAME_PX * EARTH_CIRCUMFERENCE_M * math.cos(math.radians(lat)) / (TILE_PX * extent_m)
    )
    return pdk.ViewState(
        latitude=lat,
        longitude=(min(lngs) + max(lngs)) / 2,
        zoom=max(MIN_ZOOM, min(MAX_ZOOM, zoom)),
        pitch=pitch,
        bearing=bearing,
    )


def build_deck(
    footprints: list[dict[str, Any]],
    mode: str,
    pitch: int = DEFAULT_PITCH,
    bearing: int = DEFAULT_BEARING,
    exaggeration: float = 1.0,
    basemap: str = "light",
) -> pdk.Deck:
    """Monta o mapa 3D com os edifícios extrudidos."""
    layer = pdk.Layer(
        "PolygonLayer",
        data=layer_rows(footprints, mode),
        get_polygon="polygon",
        get_elevation="height_m",
        get_fill_color="fill_color",
        get_line_color=OUTLINE_COLOR,
        extruded=True,
        wireframe=True,
        elevation_scale=exaggeration,
        pickable=True,
        auto_highlight=True,
    )
    return pdk.Deck(
        layers=[layer],
        initial_view_state=view_state(footprints, pitch, bearing),
        map_provider="carto",
        map_style=basemap,
        tooltip={"text": "{info}"},
    )


def footprints_geojson(footprints: list[dict[str, Any]], attribution: str = "") -> str:
    """GeoJSON com as pegadas e as alturas, para QGIS, Cesium, Blender ou Unity."""
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [footprint["polygon"]]},
            "properties": {
                "id": footprint.get("id"),
                "height_m": footprint["height_m"] if footprint.get("height_known") else None,
                "height_source": footprint.get("height_source"),
                "floors": footprint.get("floors"),
                "building_type": footprint.get("building_type"),
            },
        }
        for footprint in footprints
    ]
    collection: dict[str, Any] = {"type": "FeatureCollection", "features": features}
    if attribution:
        collection["attribution"] = attribution
    return json.dumps(collection)


def render_building_3d(data: dict[str, Any]) -> None:
    """Mostra a vista 3D, os controlos e a exportação das pegadas."""
    footprints = data.get("footprints") or []
    if not footprints:
        st.info("No building footprints to draw in this area.")
        return
    mode = st.radio("Colour by", COLOR_MODES, horizontal=True)
    col1, col2, col3, col4 = st.columns(4)
    pitch = col1.slider("Tilt", 0, 75, DEFAULT_PITCH)
    bearing = col2.slider("Rotation", -180, 180, DEFAULT_BEARING)
    exaggeration = col3.slider("Height exaggeration", 1.0, 3.0, 1.0, 0.5)
    basemap = col4.selectbox("Basemap", list(BASEMAPS))
    st.pydeck_chart(
        build_deck(footprints, mode, pitch, bearing, exaggeration, BASEMAPS[basemap or "Light"]),
        height=560,
    )
    st.caption("  ·  ".join(legend_lines(mode)))
    unknown = sum(not footprint.get("height_known") for footprint in footprints)
    st.caption(
        f"Simple block model (LoD1): footprints extruded by height, no roofs, textures or shadows. "
        f"{unknown} of {len(footprints)} buildings have no known height and are drawn at 3 m."
    )
    if data["details"].get("footprints_truncated"):
        st.caption(
            f"Only the {len(footprints)} largest footprints are drawn; metrics use all buildings."
        )
    st.download_button(
        "Download footprints with heights (GeoJSON)",
        footprints_geojson(footprints, data["details"].get("attribution", "")),
        file_name="building_footprints.geojson",
        mime="application/geo+json",
    )
