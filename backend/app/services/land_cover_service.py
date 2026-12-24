"""Cobertura do solo de uma área em qualquer país — ``POST /ecology/land-cover``.

Contexto ecológico global (ESA WorldCover 2021): serve onde não há fonte oficial integrada,
como o regime florestal fora de Portugal. Não é informação oficial nem delimita condicionantes.
"""

import asyncio
import hashlib
import logging
from typing import Any

from cachetools import TTLCache
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from backend.app.openapi_docs import EXAMPLE_POLYGON
from backend.app.services import land_cover_source
from backend.app.services.geo_area import WGS84_GEOD
from backend.app.services.geo_utils import parse_area
from backend.app.services.land_cover_source import CLASS_NAMES, NO_DATA, LandCoverSourceError

router = APIRouter()
logger = logging.getLogger(__name__)

SOURCE_NAME = "ESA WorldCover 2021 v200"
SOURCE_YEAR = 2021
RESOLUTION_M = 10
MAX_AREA_M2 = 100_000_000
FETCH_TIMEOUT_S = 45
CACHE_TTL_SECONDS = 24 * 3600  # Rules R2: TTL >= 24 h
CACHE_MAX_ENTRIES = 500
VEGETATION_CLASSES = frozenset(
    {"tree_cover", "shrubland", "grassland", "herbaceous_wetland", "mangroves", "moss_lichen"}
)
ATTRIBUTION = (
    "© ESA WorldCover project / Contains modified Copernicus Sentinel data (2021) "
    "processed by ESA WorldCover consortium, CC BY 4.0"
)
ACCURACY_NOTE = (
    "Mapa global de 2021 com 10 m de resolução e 76,7 % de exatidão global; a exatidão local pode "
    "ser menor, sobretudo entre árvores, arbustos e savana."
)
SCOPE_NOTE = (
    "Cobertura do solo é contexto, não informação oficial: não delimita floresta legal, áreas "
    "protegidas nem condicionantes."
)
NO_DATA_NOTE = "Parte da área não tem dados (mar aberto ou fora da cobertura do mapa)."

_cache: TTLCache[str, dict[int, int]] = TTLCache(maxsize=CACHE_MAX_ENTRIES, ttl=CACHE_TTL_SECONDS)


class LandCoverRequest(BaseModel):
    """Área a analisar."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"geojson": EXAMPLE_POLYGON}]})

    geojson: dict[str, Any]


class LandCoverClass(BaseModel):
    """Uma classe de cobertura do solo dentro da área."""

    code: int = Field(description="ESA WorldCover class code")
    name: str
    area_m2: float
    percentage: float


class LandCoverResponse(BaseModel):
    """Cobertura do solo da área, da classe maior para a menor."""

    area_m2: float
    classes: list[LandCoverClass]
    vegetation_percentage: float = Field(description="All vegetated classes except cropland")
    no_data_percentage: float
    source: str = SOURCE_NAME
    year: int = SOURCE_YEAR
    resolution_m: int = RESOLUTION_M
    attribution: str = ATTRIBUTION
    notes: list[str]


def _polygonal(area: BaseGeometry) -> MultiPolygon:
    """Só as partes poligonais (``make_valid`` pode deixar linhas ou pontos)."""
    parts = [p for g in getattr(area, "geoms", [area]) for p in getattr(g, "geoms", [g])]
    return MultiPolygon([p for p in parts if isinstance(p, Polygon)])


def _summarise(counts: dict[int, int], area_m2: float) -> LandCoverResponse:
    total = sum(counts.values())
    classes = [
        LandCoverClass(
            code=code,
            name=CLASS_NAMES.get(code, "unknown"),
            area_m2=round(area_m2 * pixels / total, 1),
            percentage=round(100 * pixels / total, 2),
        )
        for code, pixels in sorted(counts.items(), key=lambda item: item[1], reverse=True)
        if code != NO_DATA
    ]
    vegetated = sum(n for code, n in counts.items() if CLASS_NAMES.get(code) in VEGETATION_CLASSES)
    missing = counts.get(NO_DATA, 0)
    return LandCoverResponse(
        area_m2=round(area_m2, 1),
        classes=classes,
        vegetation_percentage=round(100 * vegetated / total, 2),
        no_data_percentage=round(100 * missing / total, 2),
        notes=[ACCURACY_NOTE, SCOPE_NOTE, *([NO_DATA_NOTE] if missing else [])],
    )


async def _counts(area: MultiPolygon) -> dict[int, int]:
    key = hashlib.sha256(area.wkb).hexdigest()
    if key not in _cache:
        _cache[key] = await asyncio.wait_for(
            asyncio.to_thread(land_cover_source.count_classes, area), FETCH_TIMEOUT_S
        )
    return _cache[key]


async def analyse_land_cover(request: LandCoverRequest) -> LandCoverResponse:
    """Mede a cobertura do solo de uma área em qualquer país.

    Raises:
        HTTPException: 422 área inválida ou demasiado grande, 503 fonte indisponível, 504 timeout.
    """
    try:
        area = _polygonal(parse_area(request.geojson))
        area_m2 = abs(WGS84_GEOD.geometry_area_perimeter(area)[0])
        if area_m2 > MAX_AREA_M2:
            raise ValueError(f"A área excede o limite de {MAX_AREA_M2 // 1_000_000} km².")
        counts = await _counts(area)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT, detail="ESA WorldCover took too long to respond"
        ) from exc
    except LandCoverSourceError as exc:
        logger.error("WorldCover read failed: %s", exc.__cause__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return _summarise(counts, area_m2)


@router.post("/land-cover", summary="Land cover of an area, in any country")
async def land_cover_endpoint(request: LandCoverRequest) -> LandCoverResponse:
    """Land cover (ESA WorldCover 2021, 10 m) inside a GeoJSON polygon in EPSG:4326, up to 100 km².

    Works worldwide. It is context, not official information.
    """
    return await analyse_land_cover(request)
