"""Análise de morfologia urbana.

T2.1: edifícios do OpenBuildingMap (ODbL), alturas em falta estimadas pelo GlobalBuildingAtlas
(CC BY-NC 4.0, uso não comercial) e métricas (densidade, altura, ocupação).
"""

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from functools import partial
from typing import Any, TypeVar

from cachetools import TTLCache
from fastapi import HTTPException, status
from shapely.geometry import Polygon

from backend.app.services import dbsm_countries, dbsm_source, gba_source
from backend.app.services import morphology_metrics as metrics
from backend.app.services.calibration_service import (
    Calibration,
    calibrate_buildings,
    calibration_details,
)
from backend.app.services.geo_utils import (
    TM06_EPSG,
    is_within_tm06,
    point_tm06_to_wgs84,
    polygon_tm06_to_wgs84,
    polygon_wgs84_to_metric,
    utm_epsg,
)
from backend.app.services.morphology_context import (
    ContextComparison,
    ContextRequest,
    build_comparison,
)
from backend.app.services.morphology_data import (
    Building,
    extract_polygon,
    generate_mock_buildings,
    is_valid_geojson,
)
from backend.app.services.morphology_footprints import build_footprints
from backend.app.services.morphology_models import MorphologyRequest, MorphologyResponse
from backend.app.services.morphology_typology import classify_typology
from backend.app.services.obm_source import ATTRIBUTION, BuildingSourceError

__all__ = ["ContextRequest", "MorphologyRequest", "MorphologyResponse", "MorphologyService"]

T = TypeVar("T")

logger = logging.getLogger(__name__)

MOCK_DATA_SOURCE = "mock/sample"
MOCK_ANALYSIS_METHOD = "Simulated buildings on a grid (development only, not real data)"
OBM_DATA_SOURCE = "OpenBuildingMap"
OBM_ANALYSIS_METHOD = "Building footprints from OpenBuildingMap; metrics computed in EPSG:{epsg}"
OBM_LICENSE = "ODbL-1.0"
GBA_LICENSE = "CC-BY-NC-4.0"
GBA_DATA_SOURCE = "OpenBuildingMap + GlobalBuildingAtlas (estimated heights)"
GBA_HEIGHT_RMSE_M = 5.5
DBSM_SOURCE_REQUEST = "dbsm"
DBSM_DATA_SOURCE = "DBSM R2025 (JRC)"
DBSM_ANALYSIS_METHOD = (
    "Building footprints and heights from the JRC DBSM R2025; metrics in EPSG:{epsg}"
)
DBSM_OUTSIDE_COVERAGE = "The area is outside the DBSM coverage (the 27 EU countries)."
DBSM_LICENSE = "CC-BY-4.0; ODbL-1.0"
DBSM_NOTE = (
    "DBSM heights combine source data and JRC satellite-based estimates; "
    "'use' is only residential / non-residential (non-residential counted as other_or_unknown)."
)
SAMPLE_BUILDINGS = 5
MOCK_SOURCE_REQUEST = "mock"
MAX_REAL_AREA_M2 = 5_000_000
MAX_CONTEXT_AREA_M2 = 20_000_000
FETCH_TIMEOUT_S = 60
CACHE_TTL_SECONDS = 24 * 3600
CACHE_MAX_ENTRIES = 200
PERCENT = 100
FLOOR_AREA_NOTE = (
    "floor_area_ratio is a lower bound: buildings without a known height count as one floor."
)

BuildingFetcher = Callable[[Any, Any, int], tuple[list[Building], list[str]]]
_cache: TTLCache[str, tuple[list[Building], list[str]]] = TTLCache(
    maxsize=CACHE_MAX_ENTRIES, ttl=CACHE_TTL_SECONDS
)


def _cache_key(polygon_m: Polygon, source: str) -> str:
    return f"{source}:{hashlib.sha256(polygon_m.normalize().wkb).hexdigest()}"


def _data_source_label(is_mock: bool, estimated: int, source: str) -> str:
    if is_mock:
        return MOCK_DATA_SOURCE
    if source == DBSM_SOURCE_REQUEST:
        return DBSM_DATA_SOURCE
    return GBA_DATA_SOURCE if estimated else OBM_DATA_SOURCE


def _estimated_height_details(
    estimated: int, total: int, details: dict[str, Any]
) -> dict[str, Any]:
    """Campos extra quando parte das alturas vem de estimativas do GlobalBuildingAtlas."""
    share = round(estimated / total * PERCENT, 1)
    return {
        "buildings_with_estimated_height": estimated,
        "estimated_height_percent": share,
        "attribution": f"{details['attribution']}; {gba_source.ATTRIBUTION}",
        "license": f"{OBM_LICENSE}; heights: {GBA_LICENSE}",
        "notes": [
            *details["notes"],
            f"{share:.0f} % of the buildings have a model-estimated height "
            f"(GlobalBuildingAtlas, global RMSE about {GBA_HEIGHT_RMSE_M} m); "
            "treat height-based figures as indicative. Non-commercial use only.",
        ],
    }


def _dbsm_details(details: dict[str, Any], buildings: list[Building]) -> dict[str, Any]:
    """Atribuição, países lidos e notas quando os edifícios vêm do DBSM (substituem as do OBM)."""
    return {
        "dbsm_countries": sorted({b["country"] for b in buildings if b.get("country")}),
        "attribution": dbsm_source.ATTRIBUTION,
        "license": DBSM_LICENSE,
        "notes": [*details["notes"], DBSM_NOTE],
    }


def _analysis_method(is_mock: bool, source: str, epsg: int) -> str:
    if is_mock:
        return MOCK_ANALYSIS_METHOD
    method = DBSM_ANALYSIS_METHOD if source == DBSM_SOURCE_REQUEST else OBM_ANALYSIS_METHOD
    return method.format(epsg=epsg)


def _project_area(polygon: Polygon, source: str) -> tuple[Polygon, int]:
    """Projeta a área num CRS métrico: PT-TM06 em Portugal, o do país (DBSM) ou o fuso UTM."""
    if source != DBSM_SOURCE_REQUEST:
        epsg = TM06_EPSG if is_within_tm06(polygon) else utm_epsg(polygon)
        return polygon_wgs84_to_metric(polygon, epsg), epsg
    countries = dbsm_countries.countries_for_area(polygon)
    if not countries:
        raise ValueError(DBSM_OUTSIDE_COVERAGE)
    epsg = dbsm_countries.metric_epsg(polygon, countries[0])
    return polygon_wgs84_to_metric(polygon, epsg), epsg


def _parse_area(geojson: dict[str, Any], source: str) -> tuple[Polygon, Polygon, int]:
    """Valida o GeoJSON e devolve a área em WGS84, no CRS métrico e o EPSG desse CRS."""
    if not is_valid_geojson(geojson):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid GeoJSON provided"
        )
    polygon = extract_polygon(geojson)
    if polygon is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract valid polygon from GeoJSON",
        )
    try:
        return polygon, *_project_area(polygon, source)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _check_area(polygon_m: Polygon, limit_m2: float, what: str) -> None:
    if polygon_m.area > limit_m2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{what} too large: the limit is {int(limit_m2)} m²",
        )


def _ring_around(polygon_m: Polygon, buffer_m: float) -> Polygon:
    """Faixa de ``buffer_m`` metros à volta da área (a maior parte, se houver várias)."""
    ring = polygon_m.buffer(buffer_m).difference(polygon_m)
    parts = [g for g in getattr(ring, "geoms", [ring]) if isinstance(g, Polygon)]
    return max(parts, key=lambda g: g.area)


async def _with_error_mapping(work: Awaitable[T]) -> T:
    """Traduz os erros das fontes de dados em respostas HTTP."""
    try:
        return await work
    except HTTPException:
        raise
    except BuildingSourceError as e:
        logger.error("Building source failed: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Building data source unavailable",
        ) from e
    except TimeoutError as e:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="Building data source timed out"
        ) from e
    except Exception as e:
        logger.error("Morphology analysis failed: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Morphology analysis failed",
        ) from e


class MorphologyService:
    """Análise de morfologia com edifícios reais do OpenBuildingMap (ou simulados, em dev)."""

    def __init__(
        self,
        fetcher: BuildingFetcher = gba_source.fetch_buildings_with_heights,
        dbsm_fetcher: BuildingFetcher = dbsm_source.fetch_buildings,
    ) -> None:
        """Cria o serviço; os ``fetcher`` permitem injetar outras fontes de edifícios (testes)."""
        self._fetcher = fetcher
        self._dbsm_fetcher = dbsm_fetcher

    async def close(self) -> None:
        """Fecha o serviço (não faz nada por agora)."""

    async def analyze_morphology(
        self, request: MorphologyRequest, calibration: Calibration | None = None
    ) -> MorphologyResponse:
        """Calcula as métricas de morfologia de uma área.

        Args:
            request: Pedido com o GeoJSON da área e os parâmetros da análise.
            calibration: Correção regional das alturas estimadas, se pedida.

        Returns:
            Métricas de densidade, altura, ocupação e tipologia.

        Raises:
            HTTPException: 400 se o GeoJSON for inválido, 500 se a análise falhar.
        """
        polygon, polygon_m, epsg = _parse_area(request.geojson, request.data_source)
        _check_area(polygon_m, MAX_REAL_AREA_M2, "Area")
        return await _with_error_mapping(
            self._analyze_polygon(polygon, polygon_m, request, epsg, calibration)
        )

    async def compare_with_surroundings(
        self, request: ContextRequest, calibration: Calibration | None = None
    ) -> ContextComparison:
        """Compara uma área com a faixa que a rodeia, medida com os mesmos dados.

        Args:
            request: GeoJSON da área e largura da faixa envolvente.
            calibration: Correção regional, aplicada à área e à envolvente.

        Returns:
            As métricas da área e da envolvente lado a lado.

        Raises:
            HTTPException: 400 se o GeoJSON for inválido ou a faixa for grande demais.
        """
        polygon, polygon_m, epsg = _parse_area(request.geojson, request.data_source)
        _check_area(polygon_m, MAX_REAL_AREA_M2, "Area")
        ring_m = _ring_around(polygon_m, request.buffer_m)
        _check_area(ring_m, MAX_CONTEXT_AREA_M2, "Surroundings (reduce the width or the area)")
        ring = polygon_tm06_to_wgs84(ring_m, epsg)
        morphology_request = MorphologyRequest(
            geojson=request.geojson, data_source=request.data_source, include_detailed_metrics=False
        )

        async def both() -> ContextComparison:
            area, context = await asyncio.gather(
                self._analyze_polygon(polygon, polygon_m, morphology_request, epsg, calibration),
                self._analyze_polygon(ring, ring_m, morphology_request, epsg, calibration),
            )
            return build_comparison(area, context, request.buffer_m)

        return await _with_error_mapping(both())

    async def _load_buildings(
        self, polygon: Polygon, polygon_m: Polygon, request: MorphologyRequest, epsg: int
    ) -> tuple[list[Building], list[str]]:
        """Obtém os edifícios (simulados só se pedido), em coordenadas de ``epsg``."""
        if request.data_source == MOCK_SOURCE_REQUEST:
            return await asyncio.to_thread(generate_mock_buildings, polygon_m), []
        key = _cache_key(polygon_m, f"{request.data_source}:{epsg}")
        fetcher = (
            self._dbsm_fetcher if request.data_source == DBSM_SOURCE_REQUEST else self._fetcher
        )
        fetch = partial(fetcher, polygon, polygon_m, epsg)
        if key not in _cache:
            fetched = await asyncio.wait_for(asyncio.to_thread(fetch), FETCH_TIMEOUT_S)
            if gba_source.UNAVAILABLE in fetched[1]:
                return [dict(b) for b in fetched[0]], fetched[1]  # falha pontual: não guardar
            _cache[key] = fetched
        buildings, missing = _cache[key]
        return [dict(b) for b in buildings], missing

    async def _analyze_polygon(
        self,
        polygon: Polygon,
        polygon_m: Polygon,
        request: MorphologyRequest,
        epsg: int,
        calibration: Calibration | None = None,
    ) -> MorphologyResponse:
        """Analisa uma área; o cálculo corre numa thread para não bloquear o event loop."""
        buildings, missing_tiles = await self._load_buildings(polygon, polygon_m, request, epsg)
        corrected = calibrate_buildings(buildings, calibration) if calibration else 0
        response = await asyncio.to_thread(
            self._build_response, polygon_m, buildings, missing_tiles, request, epsg
        )
        if calibration:
            summary, notes = calibration_details(calibration, polygon, corrected)
            response.details["height_calibration"] = summary
            response.details["notes"] = [*response.details.get("notes", []), *notes]
        return response

    @staticmethod
    def _build_response(
        polygon_m: Polygon,
        buildings: list[Building],
        missing_tiles: list[str],
        request: MorphologyRequest,
        epsg: int = TM06_EPSG,
    ) -> MorphologyResponse:
        """Calcula as métricas; a API devolve coordenadas em WGS84 e áreas em m²."""
        area_m2 = polygon_m.area
        for building in buildings:
            easting, northing = building["centroid"]
            building["centroid"] = list(point_tm06_to_wgs84(easting, northing, epsg))
        is_mock = request.data_source == MOCK_SOURCE_REQUEST
        gba_missing = [t for t in missing_tiles if t.startswith(gba_source.MISSING_PREFIX)]
        missing_tiles = [t for t in missing_tiles if t not in gba_missing]
        estimated = sum(b.get("height_source") == gba_source.HEIGHT_SOURCE_GBA for b in buildings)
        with_height = [b for b in buildings if b.get("height_m") is not None]

        details: dict[str, Any] = {
            "analysis_area_m2": area_m2,
            "building_count": len(buildings),
            "buildings_with_height": len(with_height),
            "height_coverage_percent": (
                round(len(with_height) / len(buildings) * PERCENT, 1) if buildings else 0.0
            ),
            "include_detailed_metrics": request.include_detailed_metrics,
            "timestamp": datetime.now().isoformat(),
        }
        if not is_mock:
            details |= {
                "attribution": ATTRIBUTION,
                "license": OBM_LICENSE,
                "tiles_missing": missing_tiles,
                "notes": [
                    FLOOR_AREA_NOTE,
                    "Height metrics use only buildings with a known height.",
                ],
            }
            if estimated:
                details |= _estimated_height_details(estimated, len(buildings), details)
            if gba_missing:
                details["gba_tiles_missing"] = gba_missing
            if request.data_source == DBSM_SOURCE_REQUEST:
                details |= _dbsm_details(details, buildings)
            details["metric_crs"] = f"EPSG:{epsg}"
        if request.include_detailed_metrics and buildings:
            details["building_samples"] = [
                {k: v for k, v in b.items() if k != "footprint_m"}
                for b in buildings[:SAMPLE_BUILDINGS]
            ]
        footprints = None
        if request.include_footprints:
            footprints, truncated = build_footprints(buildings, epsg)
            details["footprints_count"] = len(footprints)
            if truncated:
                details["footprints_truncated"] = True

        occupation = metrics.occupation_metrics(buildings, area_m2)
        height = metrics.height_metrics(with_height)
        type_metrics = metrics.building_type_metrics(buildings)
        return MorphologyResponse(
            analysis_area_m2=area_m2,
            building_count=len(buildings),
            density_metrics=metrics.density_metrics(buildings, area_m2),
            height_metrics=height,
            height_percentiles=metrics.height_percentiles(with_height),
            occupation_metrics=occupation,
            building_type_metrics=type_metrics,
            typology=classify_typology(
                len(buildings),
                area_m2,
                occupation,
                type_metrics,
                height,
                details["height_coverage_percent"],
            ),
            footprints=footprints,
            data_source_used=_data_source_label(is_mock, estimated, request.data_source),
            analysis_method=_analysis_method(is_mock, request.data_source, epsg),
            details=details,
        )
