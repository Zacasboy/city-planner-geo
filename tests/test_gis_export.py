"""Testes da exportação para SIG: GeoJSON, GeoPackage e Shapefile (T3.4)."""

import io
import json
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import geopandas as gpd
import pyogrio
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.gis_export import MAX_FEATURES, export_layers
from tests.test_frontend_pages import AREA, FOOTPRINT, LOGGED_IN, MORPHOLOGY, _page

AuthHeaders = Callable[[str], dict[str, str]]


def _collection(*geometries: dict[str, Any], **properties: Any) -> dict[str, Any]:
    features = [{"type": "Feature", "geometry": g, "properties": properties} for g in geometries]
    return {"type": "FeatureCollection", "features": features}


AREA_LAYER = _collection(AREA, name="Lote em Alfama", tags=["a", "b"], area_m2=1234.5)
POINT = {"type": "Point", "coordinates": [-9.135, 38.725]}


def _read(tmp_path: Path, name: str, content: bytes, layer: str | None = None) -> gpd.GeoDataFrame:
    path = tmp_path / name
    path.write_bytes(content)
    return gpd.read_file(path, layer=layer, engine="pyogrio")


def test_geopackage_keeps_every_layer_and_attribute(tmp_path: Path) -> None:
    result = export_layers({"area": AREA_LAYER, "points": _collection(POINT)}, "gpkg", "lote")
    assert result.filename == "lote.gpkg"
    path = tmp_path / result.filename
    path.write_bytes(result.content)
    assert sorted(name for name, _ in pyogrio.list_layers(path)) == ["area", "points"]
    area = gpd.read_file(path, layer="area")
    assert area.crs.to_epsg() == 4326
    assert area.loc[0, "name"] == "Lote em Alfama"
    assert json.loads(area.loc[0, "tags"]) == ["a", "b"]
    assert area.geometry[0].bounds == pytest.approx((-9.14, 38.72, -9.13, 38.73))


def test_shapefile_is_a_zip_with_one_shapefile_per_layer(tmp_path: Path) -> None:
    result = export_layers({"area": AREA_LAYER, "points": _collection(POINT)}, "shp", "lote")
    assert result.media_type == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(result.content)).namelist()
    for part in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        assert f"area{part}" in names
        assert f"points{part}" in names
    area = _read(tmp_path, "lote.zip", result.content, layer="area")
    assert area.loc[0, "name"] == "Lote em Alfama"
    assert area.crs.to_epsg() == 4326


def test_single_geojson_layer_is_not_zipped() -> None:
    result = export_layers({"area": AREA_LAYER}, "geojson", "lote")
    assert result.filename == "lote.geojson"
    assert json.loads(result.content)["features"][0]["properties"]["area_m2"] == 1234.5


def test_several_geojson_layers_come_in_a_zip() -> None:
    result = export_layers({"area": AREA_LAYER, "points": _collection(POINT)}, "geojson", "x")
    assert sorted(zipfile.ZipFile(io.BytesIO(result.content)).namelist()) == [
        "area.geojson",
        "points.geojson",
    ]


@pytest.mark.parametrize(
    ("layers", "message"),
    [
        ({"Bad Name": AREA_LAYER}, "Invalid layer name"),
        ({"area": {"type": "FeatureCollection", "features": []}}, "non-empty"),
        ({"area": {"type": "Polygon", "coordinates": []}}, "FeatureCollection"),
        ({"area": _collection({"type": "Polygon"})}, "invalid feature"),
        ({"mixed": _collection(AREA, POINT)}, "Could not write"),
    ],
)
def test_invalid_layers_are_rejected(layers: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        export_layers(layers, "shp", "x")


def test_feature_count_is_limited() -> None:
    too_many = _collection(*([POINT] * (MAX_FEATURES + 1)))
    with pytest.raises(ValueError, match="more than"):
        export_layers({"points": too_many}, "geojson", "x")


def test_export_endpoint_returns_an_attachment(auth_headers: AuthHeaders) -> None:
    response = TestClient(app).post(
        "/export/gpkg?basename=lote_1",
        json={"layers": {"area": AREA_LAYER}},
        headers=auth_headers("user-1"),
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/geopackage+sqlite3"
    assert response.headers["content-disposition"] == 'attachment; filename="lote_1.gpkg"'


@pytest.mark.parametrize(
    ("url", "body", "code"),
    [
        ("/export/kml", {"layers": {"area": AREA_LAYER}}, 422),
        ("/export/gpkg?basename=../etc", {"layers": {"area": AREA_LAYER}}, 422),
        ("/export/gpkg", {"layers": {}}, 422),
        ("/export/shp", {"layers": {"mixed": _collection(AREA, POINT)}}, 400),
    ],
)
def test_export_endpoint_rejects_bad_requests(
    auth_headers: AuthHeaders, url: str, body: dict[str, Any], code: int
) -> None:
    response = TestClient(app).post(url, json=body, headers=auth_headers("user-1"))
    assert response.status_code == code


def test_export_endpoint_requires_login() -> None:
    response = TestClient(app).post("/export/gpkg", json={"layers": {"area": AREA_LAYER}})
    assert response.status_code == 401


def test_morphology_page_exports_area_and_buildings() -> None:
    analysis = MagicMock(status_code=200)
    analysis.json.return_value = MORPHOLOGY | {"footprints": [FOOTPRINT]}
    exported = MagicMock(status_code=200, content=b"GPKG-bytes")
    exported.headers = {"Content-Disposition": 'attachment; filename="morphology.gpkg"'}
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", side_effect=[analysis, exported, exported]) as post,
    ):
        app_test = _page("morphology.py", LOGGED_IN).run()
        app_test.button[0].click().run()
        prepare = next(b for b in app_test.button if b.label == "Prepare file")
        prepare.click().run()
    assert not app_test.exception
    export_call = post.call_args_list[1]
    assert export_call.args[0].endswith("/export/gpkg")
    assert set(export_call.kwargs["json"]["layers"]) == {"area", "buildings"}
    assert export_call.kwargs["params"] == {"basename": "morphology"}
    assert any(b.label == "Download morphology.gpkg" for b in app_test.get("download_button"))
