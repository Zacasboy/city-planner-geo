"""Shared geometry helpers for services that receive GeoJSON areas."""

from functools import lru_cache
from typing import Any

from pyproj import CRS, Transformer
from shapely.geometry import Polygon, shape
from shapely.geometry.base import BaseGeometry
from shapely.validation import make_valid

SUPPORTED_AREA_TYPES = ("Polygon", "MultiPolygon")
WGS84_EPSG = 4326
TM06_EPSG = 3763
UTM_NORTH_BASE = 32600
UTM_SOUTH_BASE = 32700
UTM_ZONES = 60
UTM_ZONE_WIDTH_DEG = 6


@lru_cache(maxsize=8)
def _transformer(source_epsg: int, target_epsg: int) -> Transformer:
    return Transformer.from_crs(source_epsg, target_epsg, always_xy=True)


def tm06_bounds() -> tuple[float, float, float, float]:
    """Limites (oeste, sul, este, norte) em WGS84 da validade do EPSG:3763."""
    bounds: tuple[float, float, float, float] = CRS.from_epsg(TM06_EPSG).area_of_use.bounds  # type: ignore[union-attr]
    return bounds


def is_within_tm06(polygon: Polygon) -> bool:
    """Indica se o polígono (WGS84) está dentro da área de validade do EPSG:3763."""
    west, south, east, north = tm06_bounds()
    minx, miny, maxx, maxy = polygon.bounds
    return minx >= west and maxx <= east and miny >= south and maxy <= north


def polygon_wgs84_to_tm06(polygon: Polygon) -> Polygon:
    """Projeta um polígono de WGS84 (lon, lat) para PT-TM06 (metros).

    Args:
        polygon: Polígono em EPSG:4326, com coordenadas (longitude, latitude).

    Returns:
        O polígono válido em EPSG:3763; se a correção da geometria der várias partes,
        devolve a de maior área.

    Raises:
        ValueError: Se o polígono estiver fora da área de validade do EPSG:3763
            (Portugal continental).
    """
    if not is_within_tm06(polygon):
        raise ValueError(
            "A área está fora da zona de validade do EPSG:3763 (Portugal continental)."
        )
    return polygon_wgs84_to_metric(polygon, TM06_EPSG)


def utm_epsg(polygon: Polygon) -> int:
    """EPSG do fuso UTM (WGS 84) que contém o centroide de um polígono em WGS84."""
    centroid = polygon.centroid
    zone = min(UTM_ZONES, int((centroid.x + 180) // UTM_ZONE_WIDTH_DEG) + 1)
    return (UTM_NORTH_BASE if centroid.y >= 0 else UTM_SOUTH_BASE) + zone


def polygon_wgs84_to_metric(polygon: Polygon, epsg: int) -> Polygon:
    """Projeta um polígono de WGS84 para um CRS métrico e corrige a geometria.

    Args:
        polygon: Polígono em EPSG:4326, com coordenadas (longitude, latitude).
        epsg: CRS projetado de destino (ex.: 3763 ou 3035).

    Returns:
        O polígono válido no CRS de destino; se a correção der várias partes, a de maior área.

    Raises:
        ValueError: Se a geometria corrigida não tiver nenhum polígono.
    """
    xs, ys = polygon.exterior.xy
    easting, northing = _transformer(WGS84_EPSG, epsg).transform(list(xs), list(ys))
    projected = Polygon(zip(easting, northing, strict=True))
    fixed = make_valid(projected)
    parts = [g for g in getattr(fixed, "geoms", [fixed]) if isinstance(g, Polygon)]
    if not parts:
        raise ValueError("A área não contém nenhum polígono válido.")
    return max(parts, key=lambda g: g.area)


def point_tm06_to_wgs84(
    easting: float, northing: float, epsg: int = TM06_EPSG
) -> tuple[float, float]:
    """Converte um ponto de PT-TM06 (ou de outro CRS métrico) para WGS84 (lon, lat)."""
    lng, lat = _transformer(epsg, WGS84_EPSG).transform(easting, northing)
    return float(lng), float(lat)


def parse_area(geojson: dict[str, Any]) -> BaseGeometry:
    """Parse a GeoJSON Polygon/MultiPolygon (or Feature of one) in EPSG:4326.

    Args:
        geojson: GeoJSON geometry or Feature.

    Returns:
        A valid, non-empty shapely geometry.

    Raises:
        ValueError: If the input is not a usable polygonal area.
    """
    geometry = geojson.get("geometry") if geojson.get("type") == "Feature" else geojson
    if not isinstance(geometry, dict) or geometry.get("type") not in SUPPORTED_AREA_TYPES:
        raise ValueError("A área deve ser um Polygon ou MultiPolygon GeoJSON.")
    try:
        area = make_valid(shape(geometry))
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError(f"GeoJSON inválido: {exc}") from exc
    polygons = [g for g in getattr(area, "geoms", [area]) if g.geom_type in SUPPORTED_AREA_TYPES]
    if area.is_empty or not polygons:
        raise ValueError("A área não contém nenhum polígono válido.")
    return area


def ring_tm06_to_wgs84(ring: list[list[float]], epsg: int = TM06_EPSG) -> list[list[float]]:
    """Converte um anel de PT-TM06 (ou de outro CRS métrico) para ``[[lon, lat], ...]``."""
    eastings = [point[0] for point in ring]
    northings = [point[1] for point in ring]
    lngs, lats = _transformer(epsg, WGS84_EPSG).transform(eastings, northings)
    return [[float(lng), float(lat)] for lng, lat in zip(lngs, lats, strict=True)]


def polygon_tm06_to_wgs84(polygon: Polygon, epsg: int = TM06_EPSG) -> Polygon:
    """Converte um polígono (com furos) de PT-TM06 (ou de outro CRS métrico) para WGS84."""
    exterior = ring_tm06_to_wgs84([list(point) for point in polygon.exterior.coords], epsg)
    holes = [
        ring_tm06_to_wgs84([list(point) for point in hole.coords], epsg)
        for hole in polygon.interiors
    ]
    return Polygon(exterior, holes)
