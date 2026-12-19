"""Países cobertos pelo DBSM R2025 e escolha do ficheiro e do CRS métrico de uma área (T4.1).

A JRC publica um GeoPackage por país da UE-27, todos com o mesmo esquema (``height``, ``use``,
``source``, ...) e em EPSG:3035 (verificado nos 27 ficheiros de 2025-12-12). O país vem da
localização da área: fronteiras simplificadas do Natural Earth (domínio público), geradas por
``scripts/build_eu_countries.py``. Como são aproximadas, uma área a menos de
``BORDER_TOLERANCE_DEG`` de uma fronteira lê também o país vizinho; cada ficheiro só tem os
edifícios do seu país, por isso juntar as leituras não duplica edifícios.

CRS das métricas: PT-TM06 (EPSG:3763) em Portugal continental, como manda a regra R1; nos
outros países (e nos Açores e na Madeira, fora da validade do EPSG:3763) usa-se o próprio
EPSG:3035 do DBSM, que é de áreas iguais em toda a Europa, por isso a ocupação do solo e as
densidades medidas em m² são comparáveis entre países.
"""

import json
from functools import lru_cache
from pathlib import Path

from shapely.geometry import Polygon, shape
from shapely.geometry.base import BaseGeometry

from backend.app.services.geo_utils import TM06_EPSG, is_within_tm06

BOUNDARIES_PATH = Path(__file__).resolve().parents[1] / "data" / "eu_countries.geojson"
BORDER_TOLERANCE_DEG = 0.02
LAEA_EUROPE_EPSG = 3035
PORTUGAL = "PT"
FILE_TEMPLATE = "dbsm-{name}-R2025.gpkg"
COUNTRY_NAMES = {
    "AT": "austria",
    "BE": "belgium",
    "BG": "bulgaria",
    "HR": "croatia",
    "CY": "cyprus",
    "CZ": "czechia",
    "DK": "denmark",
    "EE": "estonia",
    "FI": "finland",
    "FR": "france",
    "DE": "germany",
    "GR": "greece",
    "HU": "hungary",
    "IE": "ireland",
    "IT": "italy",
    "LV": "latvia",
    "LT": "lithuania",
    "LU": "luxembourg",
    "MT": "malta",
    "NL": "netherlands",
    "PL": "poland",
    "PT": "portugal",
    "RO": "romania",
    "SK": "slovakia",
    "SI": "slovenia",
    "ES": "spain",
    "SE": "sweden",
}


def country_file(country: str) -> str:
    """Nome do GeoPackage DBSM de um país (código ISO 3166-1 alfa-2, ex.: ``"PT"``)."""
    return FILE_TEMPLATE.format(name=COUNTRY_NAMES[country])


@lru_cache(maxsize=1)
def _boundaries() -> tuple[tuple[str, BaseGeometry], ...]:
    collection = json.loads(BOUNDARIES_PATH.read_text(encoding="utf-8"))
    return tuple(
        (feature["properties"]["iso_a2"], shape(feature["geometry"]))
        for feature in collection["features"]
        if feature["properties"]["iso_a2"] in COUNTRY_NAMES
    )


def countries_for_area(polygon_wgs84: Polygon) -> list[str]:
    """Países do DBSM cujos ficheiros podem ter edifícios dentro da área.

    Args:
        polygon_wgs84: Área em EPSG:4326 (lon, lat).

    Returns:
        Códigos ISO dos países a menos de ``BORDER_TOLERANCE_DEG`` da área, o que tem mais área
        em comum primeiro; lista vazia se a área estiver fora da UE-27.
    """
    near = polygon_wgs84.buffer(BORDER_TOLERANCE_DEG)
    candidates = [(code, geom) for code, geom in _boundaries() if geom.intersects(near)]
    candidates.sort(key=lambda item: item[1].intersection(polygon_wgs84).area, reverse=True)
    return [code for code, _ in candidates]


def metric_epsg(polygon_wgs84: Polygon, country: str) -> int:
    """CRS métrico das contas de uma área cujo país principal é ``country``.

    Args:
        polygon_wgs84: Área em EPSG:4326 (lon, lat).
        country: País principal da área (o primeiro de ``countries_for_area``).

    Returns:
        EPSG:3763 para áreas portuguesas dentro da validade do PT-TM06; EPSG:3035 nas outras.
    """
    if country == PORTUGAL and is_within_tm06(polygon_wgs84):
        return TM06_EPSG
    return LAEA_EUROPE_EPSG
