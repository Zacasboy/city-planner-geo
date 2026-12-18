"""Gera as fronteiras simplificadas dos 27 países da UE usadas para escolher o ficheiro DBSM.

Uso:
    python scripts/build_eu_countries.py <ne_10m_admin_0_countries.geojson> [saida.geojson]

Fonte: Natural Earth 1:10m Admin 0 Countries (domínio público),
https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_10m_admin_0_countries.geojson.
Corta a Europa (inclui Açores, Madeira, Canárias e Chipre), simplifica e arredonda as
coordenadas: chega para saber em que país está uma área, não para medir fronteiras (o serviço
lê também os países vizinhos a menos de ``dbsm_countries.BORDER_TOLERANCE_DEG``).
"""

import json
import sys
from pathlib import Path
from typing import Any

from shapely.geometry import box, mapping, shape

OUTPUT = Path("backend/app/data/eu_countries.geojson")
EU_COUNTRIES = (
    "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE"
).split()
EUROPE_BBOX = box(-32.0, 26.0, 45.0, 72.0)
SIMPLIFY_TOLERANCE_DEG = 0.005
COORDINATE_DECIMALS = 3
MIN_ARGS = 2
OUTPUT_ARG = 2
SOURCE = "Natural Earth 1:10m Admin 0 Countries (public domain), simplified"


def _round(coordinates: object) -> object:
    if isinstance(coordinates, (list, tuple)) and coordinates and isinstance(coordinates[0], float):
        return [round(value, COORDINATE_DECIMALS) for value in coordinates]
    return [_round(part) for part in coordinates]  # type: ignore[attr-defined]


def build(source: Path) -> dict[str, object]:
    """Lê o GeoJSON do Natural Earth e devolve uma FeatureCollection só com a UE na Europa."""
    countries = json.loads(source.read_text(encoding="utf-8"))["features"]
    features: list[dict[str, Any]] = []
    for feature in countries:
        code = feature["properties"]["ISO_A2_EH"]
        if code not in EU_COUNTRIES:
            continue
        geometry = shape(feature["geometry"]).intersection(EUROPE_BBOX)
        simplified = geometry.simplify(SIMPLIFY_TOLERANCE_DEG, preserve_topology=True)
        geojson = mapping(simplified)
        rounded = {"type": geojson["type"], "coordinates": _round(geojson["coordinates"])}
        features.append({"type": "Feature", "properties": {"iso_a2": code}, "geometry": rounded})
    missing = set(EU_COUNTRIES) - {f["properties"]["iso_a2"] for f in features}
    if missing:
        raise SystemExit(f"Países em falta no ficheiro de origem: {sorted(missing)}")
    features.sort(key=lambda f: f["properties"]["iso_a2"])
    return {"type": "FeatureCollection", "source": SOURCE, "features": features}


def main() -> None:
    """Ponto de entrada da linha de comandos."""
    if len(sys.argv) < MIN_ARGS:
        raise SystemExit(__doc__)
    output = Path(sys.argv[OUTPUT_ARG]) if len(sys.argv) > OUTPUT_ARG else OUTPUT
    collection = build(Path(sys.argv[1]))
    output.write_text(json.dumps(collection, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
