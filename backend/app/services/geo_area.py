"""Validação e medição de uma área desenhada (``POST /geo/area``).

A área e o perímetro são geodésicos (elipsoide WGS84), por isso servem dentro e fora de Portugal.
"""

from typing import Any

from pydantic import BaseModel, Field
from pyproj import Geod
from shapely.geometry import mapping

from backend.app.services.geo_utils import parse_area, polygon_wgs84_to_tm06

WGS84_GEOD = Geod(ellps="WGS84")
EXAMPLE_AREA = {
    "type": "Polygon",
    "coordinates": [
        [[-9.142, 38.736], [-9.142, 38.739], [-9.138, 38.739], [-9.138, 38.736], [-9.142, 38.736]]
    ],
}


class AreaRequest(BaseModel):
    """Área a validar, em GeoJSON WGS84 (EPSG:4326)."""

    geojson: dict[str, Any] = Field(
        ...,
        description="GeoJSON Polygon, MultiPolygon or Feature of one, in EPSG:4326",
        examples=[EXAMPLE_AREA],
    )


class Centroid(BaseModel):
    """Centroide em WGS84."""

    lng: float
    lat: float


class AreaSummary(BaseModel):
    """Área corrigida e as suas medidas."""

    geometry: dict[str, Any] = Field(..., description="Valid geometry after make_valid (EPSG:4326)")
    area_m2: float = Field(..., description="Geodesic area in m^2")
    perimeter_m: float = Field(..., description="Geodesic perimeter in meters")
    centroid: Centroid
    bbox: list[float] = Field(..., description="[west, south, east, north] in degrees")
    within_mainland_portugal: bool = Field(
        ..., description="True if the area is inside the PT-TM06 (EPSG:3763) validity zone"
    )


def _in_mainland_portugal(geometry: Any) -> bool:
    parts = getattr(geometry, "geoms", [geometry])
    try:
        for part in parts:
            if part.geom_type == "Polygon":
                polygon_wgs84_to_tm06(part)
    except ValueError:
        return False
    return True


def summarize_area(geojson: dict[str, Any]) -> AreaSummary:
    """Valida uma área GeoJSON e calcula a área, o perímetro, o centroide e a caixa.

    Args:
        geojson: Polygon, MultiPolygon ou Feature de um deles, em EPSG:4326.

    Returns:
        A geometria corrigida com ``make_valid`` e as suas medidas (área em m²).

    Raises:
        ValueError: Se o GeoJSON não for uma área poligonal utilizável.
    """
    geometry = parse_area(geojson)
    area_m2, perimeter_m = WGS84_GEOD.geometry_area_perimeter(geometry)
    centroid = geometry.centroid
    return AreaSummary(
        geometry=dict(mapping(geometry)),
        area_m2=abs(area_m2),
        perimeter_m=perimeter_m,
        centroid=Centroid(lng=centroid.x, lat=centroid.y),
        bbox=list(geometry.bounds),
        within_mainland_portugal=_in_mainland_portugal(geometry),
    )
