"""Testes da leitura do DBSM R2025 com um GeoPackage sintético (sem rede)."""

import sqlite3
from pathlib import Path

import geopandas as gpd
import pytest
from pyproj import Transformer
from shapely.geometry import box

from backend.app.services import dbsm_source, morphology_service
from backend.app.services.geo_utils import polygon_wgs84_to_tm06
from backend.app.services.morphology_models import MorphologyRequest
from backend.app.services.morphology_service import MorphologyService

WEST, SOUTH, EAST, NORTH = -9.140, 38.720, -9.130, 38.730
INDEX_LAYER = "dbsm-test-pvpotential-R2025"
LAYER = "dbsm-test-R2025"
BUILDING_SIDE_M = 10.0


def _square_3035(lon: float, lat: float) -> object:
    to_3035 = Transformer.from_crs(4326, dbsm_source.DBSM_EPSG, always_xy=True)
    x, y = to_3035.transform(lon, lat)
    return box(x, y, x + BUILDING_SIDE_M, y + BUILDING_SIDE_M)


def _rename_layer(path: Path, old: str, new: str) -> None:
    """Reproduz o ficheiro da JRC: a camada mudou de nome, a R-tree não."""
    with sqlite3.connect(path) as db:
        db.execute(f'ALTER TABLE "{old}" RENAME TO "{new}"')
        db.execute("UPDATE gpkg_contents SET table_name = ? WHERE table_name = ?", (new, old))
        db.execute(
            "UPDATE gpkg_geometry_columns SET table_name = ? WHERE table_name = ?", (new, old)
        )
        db.execute("UPDATE gpkg_extensions SET table_name = ? WHERE table_name = ?", (new, old))


@pytest.fixture(scope="module")
def gpkg(tmp_path_factory: pytest.TempPathFactory) -> str:
    frame = gpd.GeoDataFrame(
        {
            "unique_id": ["inside-res", "inside-nonres", "outside", "no-height"],
            "source": ["osm", "msb", "osm", "eub"],
            "height": [12.0, 4.5, 30.0, None],
            "use": [1, 2, 1, 1],
        },
        geometry=[
            _square_3035(-9.135, 38.725),
            _square_3035(-9.134, 38.726),
            _square_3035(-9.100, 38.700),
            _square_3035(-9.136, 38.724),
        ],
        crs=f"EPSG:{dbsm_source.DBSM_EPSG}",
    )
    path = tmp_path_factory.mktemp("dbsm") / "dbsm-test.gpkg"
    frame.to_file(path, layer=INDEX_LAYER, driver="GPKG", engine="pyogrio")
    _rename_layer(path, INDEX_LAYER, LAYER)
    dbsm_source._layout.cache_clear()
    return str(path)


def _area() -> tuple:
    polygon = box(WEST, SOUTH, EAST, NORTH)
    return polygon, polygon_wgs84_to_tm06(polygon)


def test_layout_finds_the_index_despite_the_renamed_layer(gpkg: str) -> None:
    assert dbsm_source._layout(gpkg) == (LAYER, f"rtree_{INDEX_LAYER}_geom")


def test_reads_only_buildings_inside_the_area(gpkg: str) -> None:
    polygon, polygon_m = _area()
    buildings, missing = dbsm_source.fetch_buildings(polygon, polygon_m, urls={"PT": gpkg})

    assert missing == []
    by_source = {b["source"]: b for b in buildings}
    assert set(by_source) == {"dbsm/osm", "dbsm/msb", "dbsm/eub"}
    residential = by_source["dbsm/osm"]
    assert residential["building_type"] == "residential"
    assert residential["height_m"] == 12.0
    assert residential["floors"] == 4
    assert residential["footprint_m2"] == pytest.approx(100.0, rel=0.01)
    assert residential["area_m2"] == pytest.approx(400.0, rel=0.01)
    assert by_source["dbsm/msb"]["building_type"] == "other_or_unknown"
    assert by_source["dbsm/msb"]["floors"] == 2
    assert by_source["dbsm/eub"]["height_m"] is None
    assert by_source["dbsm/eub"]["floors"] is None


def test_unreadable_file_raises_source_error(tmp_path: Path) -> None:
    polygon, polygon_m = _area()
    with pytest.raises(dbsm_source.BuildingSourceError):
        dbsm_source.fetch_buildings(polygon, polygon_m, urls={"PT": str(tmp_path / "missing.gpkg")})


def test_dataset_url_uses_the_portugal_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DBSM_BASE_URL", raising=False)
    assert dbsm_source.dataset_url() == (
        f"/vsicurl/{dbsm_source.BASE_URL}/dbsm-portugal-R2025.gpkg"
    )
    monkeypatch.setenv("DBSM_BASE_URL", "https://mirror.example/dbsm/")
    assert (
        dbsm_source.dataset_url() == "/vsicurl/https://mirror.example/dbsm/dbsm-portugal-R2025.gpkg"
    )


@pytest.mark.asyncio
async def test_service_uses_dbsm_when_requested(gpkg: str) -> None:
    morphology_service._cache.clear()
    service = MorphologyService(
        fetcher=lambda *_: pytest.fail("OBM must not be used"),
        dbsm_fetcher=lambda polygon, polygon_m, epsg: dbsm_source.fetch_buildings(
            polygon, polygon_m, epsg, urls={"PT": gpkg}
        ),
    )
    ring = [[WEST, SOUTH], [EAST, SOUTH], [EAST, NORTH], [WEST, NORTH], [WEST, SOUTH]]
    geojson = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}}
    response = await service.analyze_morphology(
        MorphologyRequest(geojson=geojson, data_source="dbsm")
    )
    morphology_service._cache.clear()

    assert response.data_source_used == "DBSM R2025 (JRC)"
    assert response.building_count == 3
    assert response.details["license"] == "CC-BY-4.0; ODbL-1.0"
    assert "CC BY 4.0" in response.details["attribution"]
    assert "ODbL" in response.details["attribution"]
    assert response.details["height_coverage_percent"] == 66.7
    assert response.details["dbsm_countries"] == ["PT"]
    assert response.details["metric_crs"] == "EPSG:3763"
    assert response.building_type_metrics["residential_percentage"] == pytest.approx(66.67)
