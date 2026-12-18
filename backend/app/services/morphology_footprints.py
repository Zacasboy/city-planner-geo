"""Pegadas dos edifícios em WGS84, para as vistas 3D e para exportação (T2.6)."""

from typing import Any

from backend.app.services.geo_utils import TM06_EPSG, ring_tm06_to_wgs84

Building = dict[str, Any]

MAX_FOOTPRINTS = 6000
DEFAULT_UNKNOWN_HEIGHT_M = 3.0
COORDINATE_DECIMALS = 6


def build_footprints(
    buildings: list[Building], epsg: int = TM06_EPSG
) -> tuple[list[dict[str, Any]], bool]:
    """Converte as pegadas dos edifícios para WGS84.

    Args:
        buildings: Edifícios com o anel ``footprint_m`` em ``epsg`` (por omissão PT-TM06).
        epsg: CRS métrico dos anéis.

    Returns:
        ``(pegadas, truncado)``. Cada pegada tem ``polygon`` (lista de ``[lon, lat]``),
        ``height_m`` (a altura conhecida ou ``DEFAULT_UNKNOWN_HEIGHT_M``), ``height_known``,
        ``height_source``, ``building_type`` e ``floors``. Com mais de ``MAX_FOOTPRINTS``
        edifícios ficam os de maior área de implantação e ``truncado`` é verdadeiro.
    """
    with_ring = [b for b in buildings if b.get("footprint_m")]
    ordered = sorted(with_ring, key=lambda b: b.get("footprint_m2", 0.0), reverse=True)
    kept = ordered[:MAX_FOOTPRINTS]
    footprints = []
    for building in kept:
        known = building.get("height_m") is not None
        ring = ring_tm06_to_wgs84(building["footprint_m"], epsg)
        footprints.append(
            {
                "id": building.get("id"),
                "polygon": [
                    [round(x, COORDINATE_DECIMALS), round(y, COORDINATE_DECIMALS)] for x, y in ring
                ],
                "height_m": building["height_m"] if known else DEFAULT_UNKNOWN_HEIGHT_M,
                "height_known": known,
                "height_source": building.get("height_source"),
                "building_type": building.get("building_type"),
                "floors": building.get("floors"),
            }
        )
    return footprints, len(with_ring) > MAX_FOOTPRINTS
