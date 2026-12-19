"""Testes da expansão do DBSM à UE-27 (T4.1): país da área, CRS métrico e fronteiras."""

from pathlib import Path

import geopandas as gpd
import pytest
from fastapi import HTTPException
from pyproj import Geod, Transformer
from shapely.geometry import Polygon, box

from backend.app.services import dbsm_countries, dbsm_source, morphology_service
from backend.app.services.geo_utils import polygon_wgs84_to_metric, utm_epsg
from backend.app.services.morphology_models import MorphologyRequest
from backend.app.services.morphology_service import MorphologyService

BERLIN = box(13.400, 52.515, 13.410, 52.522)
LISBON = box(-9.140, 38.720, -9.130, 38.730)
FUNCHAL = box(-16.915, 32.645, -16.905, 32.652)
BADAJOZ = box(-6.980, 38.875, -6.970, 38.882)
STRASBOURG_KEHL = box(7.790, 48.570, 7.800, 48.578)
OSLO = box(10.740, 59.910, 10.750, 59.915)
BUILDING_SIDE_M = 10.0
GEOD = Geod(ellps="WGS84")
# Nomes copiados da listagem da JRC (per-country/, ficheiros de 2025-12-12).
JRC_FILES = {
    "dbsm-austria-R2025.gpkg", "dbsm-belgium-R2025.gpkg", "dbsm-bulgaria-R2025.gpkg",
    "dbsm-croatia-R2025.gpkg", "dbsm-cyprus-R2025.gpkg", "dbsm-czechia-R2025.gpkg",
    "dbsm-denmark-R2025.gpkg", "dbsm-estonia-R2025.gpkg", "dbsm-finland-R2025.gpkg",
    "dbsm-france-R2025.gpkg", "dbsm-germany-R2025.gpkg", "dbsm-greece-R2025.gpkg",
    "dbsm-hungary-R2025.gpkg", "dbsm-ireland-R2025.gpkg", "dbsm-italy-R2025.gpkg",
    "dbsm-latvia-R2025.gpkg", "dbsm-lithuania-R2025.gpkg", "dbsm-luxembourg-R2025.gpkg",
    "dbsm-malta-R2025.gpkg", "dbsm-netherlands-R2025.gpkg", "dbsm-poland-R2025.gpkg",
    "dbsm-portugal-R2025.gpkg", "dbsm-romania-R2025.gpkg", "dbsm-slovakia-R2025.gpkg",
    "dbsm-slovenia-R2025.gpkg", "dbsm-spain-R2025.gpkg", "dbsm-sweden-R2025.gpkg",
}  # fmt: skip


def _gpkg(path: Path, centers: list[tuple[float, float]], heights: list[float]) -> str:
    to_3035 = Transformer.from_crs(4326, dbsm_source.DBSM_EPSG, always_xy=True)
    squares = []
    for lon, lat in centers:
        x, y = to_3035.transform(lon, lat)
        squares.append(box(x, y, x + BUILDING_SIDE_M, y + BUILDING_SIDE_M))
    frame = gpd.GeoDataFrame(
        {"source": ["osm"] * len(centers), "height": heights, "use": [1] * len(centers)},
        geometry=squares,
        crs=f"EPSG:{dbsm_source.DBSM_EPSG}",
    )
    frame.to_file(path, layer="dbsm-test-R2025", driver="GPKG", engine="pyogrio")
    dbsm_source._layout.cache_clear()
    return str(path)


def _feature(polygon: Polygon) -> dict:
    return {"type": "Feature", "geometry": polygon.__geo_interface__, "properties": {}}


def test_file_names_match_the_jrc_listing() -> None:
    names = {dbsm_countries.country_file(code) for code in dbsm_countries.COUNTRY_NAMES}
    assert names == JRC_FILES


@pytest.mark.parametrize(
    ("area", "expected"),
    [(LISBON, ["PT"]), (BERLIN, ["DE"]), (FUNCHAL, ["PT"]), (BADAJOZ, ["ES"]), (OSLO, [])],
)
def test_country_comes_from_the_area_location(area: Polygon, expected: list[str]) -> None:
    assert dbsm_countries.countries_for_area(area) == expected


def test_area_on_a_border_reads_both_countries_main_one_first() -> None:
    countries = dbsm_countries.countries_for_area(STRASBOURG_KEHL)
    assert set(countries) == {"FR", "DE"}


@pytest.mark.parametrize(
    ("area", "country", "epsg"),
    [(LISBON, "PT", 3763), (FUNCHAL, "PT", 3035), (BADAJOZ, "ES", 3035), (BERLIN, "DE", 3035)],
)
def test_metric_crs_is_tm06_only_in_mainland_pt(area: Polygon, country: str, epsg: int) -> None:
    assert dbsm_countries.metric_epsg(area, country) == epsg


def test_border_area_merges_buildings_from_both_files(tmp_path: Path) -> None:
    files = {
        "FR": _gpkg(tmp_path / "fr.gpkg", [(7.792, 48.572)], [9.0]),
        "DE": _gpkg(tmp_path / "de.gpkg", [(7.798, 48.576)], [15.0]),
    }
    polygon_m = polygon_wgs84_to_metric(STRASBOURG_KEHL, 3035)
    buildings, _ = dbsm_source.fetch_buildings(STRASBOURG_KEHL, polygon_m, 3035, urls=files)

    assert sorted(b["country"] for b in buildings) == ["DE", "FR"]
    assert len({b["id"] for b in buildings}) == len(buildings)
    assert {b["id"].split(":")[1] for b in buildings} == {"fr", "de"}


def test_area_outside_the_eu_raises_source_error() -> None:
    polygon_m = polygon_wgs84_to_metric(OSLO, 3035)
    with pytest.raises(dbsm_source.BuildingSourceError):
        dbsm_source.fetch_buildings(OSLO, polygon_m, 3035)


@pytest.mark.asyncio
async def test_berlin_area_is_measured_in_laea(tmp_path: Path) -> None:
    gpkg = _gpkg(tmp_path / "de.gpkg", [(13.404, 52.518), (13.406, 52.519)], [12.0, 21.0])
    morphology_service._cache.clear()
    service = MorphologyService(
        fetcher=lambda *_: pytest.fail("OBM must not be used"),
        dbsm_fetcher=lambda polygon, polygon_m, epsg: dbsm_source.fetch_buildings(
            polygon, polygon_m, epsg, urls={"DE": gpkg}
        ),
    )
    request = MorphologyRequest(
        geojson=_feature(BERLIN), data_source="dbsm", include_footprints=True
    )
    response = await service.analyze_morphology(request)
    morphology_service._cache.clear()

    geodesic_m2 = abs(GEOD.geometry_area_perimeter(BERLIN)[0])
    assert response.analysis_area_m2 == pytest.approx(geodesic_m2, rel=1e-3)
    assert response.building_count == 2
    assert response.details["metric_crs"] == "EPSG:3035"
    assert response.details["dbsm_countries"] == ["DE"]
    assert "EPSG:3035" in response.analysis_method
    lon, lat = response.footprints[0]["polygon"][0]
    assert BERLIN.contains(box(lon - 1e-6, lat - 1e-6, lon + 1e-6, lat + 1e-6))


@pytest.mark.asyncio
async def test_dbsm_area_outside_the_eu_is_a_bad_request() -> None:
    request = MorphologyRequest(geojson=_feature(OSLO), data_source="dbsm")
    with pytest.raises(HTTPException) as error:
        await MorphologyService().analyze_morphology(request)
    assert error.value.status_code == 400
    assert "27 EU countries" in error.value.detail


@pytest.mark.asyncio
async def test_auto_source_outside_portugal_is_measured_in_utm() -> None:
    seen: list[int] = []

    def fetcher(_polygon: Polygon, _polygon_m: Polygon, epsg: int) -> tuple[list, list]:
        seen.append(epsg)
        return [], []

    morphology_service._cache.clear()
    luanda = box(13.230, -8.820, 13.240, -8.812)
    request = MorphologyRequest(geojson=_feature(luanda), data_source="auto")
    response = await MorphologyService(fetcher=fetcher).analyze_morphology(request)
    morphology_service._cache.clear()

    geodesic_m2 = abs(GEOD.geometry_area_perimeter(luanda)[0])
    assert seen == [32733]
    assert response.details["metric_crs"] == "EPSG:32733"
    assert response.analysis_area_m2 == pytest.approx(geodesic_m2, rel=2e-3)


@pytest.mark.parametrize(
    ("lon", "lat", "epsg"),
    [(-9.14, 38.72, 32629), (13.40, 52.52, 32633), (13.23, -8.82, 32733), (-46.63, -23.55, 32723)],
)
def test_utm_zone_comes_from_the_area_centroid(lon: float, lat: float, epsg: int) -> None:
    assert utm_epsg(box(lon, lat, lon + 0.01, lat + 0.01)) == epsg
