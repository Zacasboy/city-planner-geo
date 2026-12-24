"""Testes da cobertura do solo com tiles WorldCover sintéticos (sem rede)."""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np
import pytest
import rasterio
from fastapi import HTTPException
from rasterio.errors import RasterioIOError
from rasterio.transform import from_origin
from rasterio.windows import Window
from shapely.geometry import MultiPolygon, box, mapping

from backend.app.services import land_cover_service, land_cover_source
from backend.app.services.geo_area import WGS84_GEOD
from backend.app.services.land_cover_service import LandCoverRequest, analyse_land_cover

STEP = 1 / land_cover_source.PIXELS_PER_DEG
TREE, BUILT, WATER = 10, 50, 80
# Área de 40 × 20 píxeis em Luanda, no tile S09E012, com o canto noroeste em (COL, ROW).
COL, ROW = 14_640, 33_960
WEST, NORTH = 12 + COL * STEP, -6 - ROW * STEP


def _pixels(left: int, top: int, width: int, height: int) -> Any:
    return box(
        WEST + left * STEP,
        NORTH - (top + height) * STEP,
        WEST + (left + width) * STEP,
        NORTH - top * STEP,
    )


def _write_tile(folder: Path, tile: str, west: int, north: int, blocks: list[Any]) -> None:
    size = land_cover_source.TILE_PIXELS
    path = folder / land_cover_source.FILE_TEMPLATE.format(tile=tile)
    options = {"driver": "GTiff", "count": 1, "dtype": "uint8", "crs": "EPSG:4326", "nodata": 0}
    options |= {"tiled": True, "blockxsize": 1024, "blockysize": 1024, "compress": "deflate"}
    transform = from_origin(west, north, STEP, STEP)
    with rasterio.open(
        path, "w", width=size, height=size, transform=transform, sparse_ok=True, **options
    ) as dataset:
        for column, row, values in blocks:
            window = Window(column, row, values.shape[1], values.shape[0])
            dataset.write(values, 1, window=window)


@pytest.fixture(scope="module")
def tiles(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("worldcover")
    values = np.full((20, 40), BUILT, dtype=np.uint8)
    values[:, :10] = TREE
    edge = np.full((20, 10), WATER, dtype=np.uint8)
    last = land_cover_source.TILE_PIXELS - 10
    _write_tile(folder, "S09E012", 12, -6, [(COL, ROW, values), (last, ROW, edge)])
    _write_tile(folder, "S09E015", 15, -6, [(0, ROW, np.full((20, 10), TREE, dtype=np.uint8))])
    return folder


@pytest.fixture(autouse=True)
def local_source(tiles: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    land_cover_service._cache.clear()

    def local_url(tile: str) -> str:
        return str(tiles / land_cover_source.FILE_TEMPLATE.format(tile=tile))

    monkeypatch.setattr(land_cover_source, "tile_url", local_url)


def _request(area: Any) -> LandCoverRequest:
    return LandCoverRequest(geojson=dict(mapping(area)))


@pytest.mark.parametrize(
    ("west", "south", "name"),
    [(12, -9, "S09E012"), (-48, -24, "S24W048"), (0, 0, "N00E000"), (-9, 36, "N36W009")],
)
def test_tile_name_uses_the_southwest_corner(west: int, south: int, name: str) -> None:
    assert land_cover_source.tile_name(west, south) == name


def test_tile_url_base_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    monkeypatch.setenv("WORLDCOVER_BASE_URL", "https://example.test/wc/")
    url = land_cover_source.tile_url("S09E012")
    assert url == ("/vsicurl/https://example.test/wc/ESA_WorldCover_10m_2021_v200_S09E012_Map.tif")


@pytest.mark.asyncio
async def test_shares_and_areas_of_each_class() -> None:
    area = _pixels(0, 0, 40, 20)
    result = await analyse_land_cover(_request(area))
    assert [(c.name, c.percentage) for c in result.classes] == [
        ("built_up", 75.0),
        ("tree_cover", 25.0),
    ]
    geodesic_m2 = abs(WGS84_GEOD.geometry_area_perimeter(area)[0])
    assert result.area_m2 == pytest.approx(geodesic_m2, abs=0.1)
    assert sum(c.area_m2 for c in result.classes) == pytest.approx(geodesic_m2, abs=0.2)
    assert result.vegetation_percentage == 25.0
    assert result.no_data_percentage == 0
    assert "CC BY 4.0" in result.attribution
    assert len(result.notes) == 2


@pytest.mark.asyncio
async def test_only_pixels_inside_the_polygons_count() -> None:
    area = MultiPolygon([_pixels(0, 0, 5, 5), _pixels(20, 10, 5, 5)])
    result = await analyse_land_cover(_request(area))
    assert {c.name: c.percentage for c in result.classes} == {"built_up": 50.0, "tree_cover": 50.0}


@pytest.mark.asyncio
async def test_area_across_two_tiles_joins_both() -> None:
    area = box(15 - 5 * STEP, NORTH - 10 * STEP, 15 + 5 * STEP, NORTH)
    result = await analyse_land_cover(_request(area))
    assert {c.code: c.percentage for c in result.classes} == {WATER: 50.0, TREE: 50.0}


@pytest.mark.asyncio
async def test_plot_smaller_than_a_pixel_uses_the_pixel_it_touches() -> None:
    area = _pixels(2, 2, 1, 1).buffer(-0.45 * STEP).buffer(0)
    shifted = box(*(v + 0.3 * STEP for v in area.bounds))
    result = await analyse_land_cover(_request(shifted))
    assert [(c.name, c.percentage) for c in result.classes] == [("tree_cover", 100.0)]


@pytest.mark.asyncio
async def test_missing_tile_is_reported_as_no_data() -> None:
    error = RasterioIOError("HTTP response code: 404")
    with patch.object(land_cover_source.rasterio, "open", side_effect=error):
        result = await analyse_land_cover(_request(box(-20.01, 0.01, -20.0, 0.02)))
    assert result.classes == []
    assert result.no_data_percentage == 100.0
    assert land_cover_service.NO_DATA_NOTE in result.notes


@pytest.mark.asyncio
async def test_second_request_comes_from_the_cache() -> None:
    request = _request(_pixels(0, 0, 40, 20))
    first = await analyse_land_cover(request)
    with patch.object(land_cover_source, "count_classes") as count:
        assert await analyse_land_cover(request) == first
    count.assert_not_called()


@pytest.mark.parametrize(
    ("area", "message"),
    [
        (box(13, -9, 13.2, -8.8), "100 km²"),
        (MultiPolygon([box(0, 0, 0.001, 0.001), box(5, 5, 5.001, 5.001)]), "extensa"),
    ],
)
@pytest.mark.asyncio
async def test_too_large_areas_are_rejected(area: Any, message: str) -> None:
    with pytest.raises(HTTPException) as caught:
        await analyse_land_cover(_request(area))
    assert caught.value.status_code == 422
    assert message in caught.value.detail


@pytest.mark.asyncio
async def test_invalid_geojson_is_rejected() -> None:
    with pytest.raises(HTTPException) as caught:
        await analyse_land_cover(LandCoverRequest(geojson={"type": "Point"}))
    assert caught.value.status_code == 422


@pytest.mark.asyncio
async def test_source_failure_is_unavailable() -> None:
    error = RasterioIOError("HTTP response code: 500")
    with (
        patch.object(land_cover_source.rasterio, "open", side_effect=error),
        pytest.raises(HTTPException) as caught,
    ):
        await analyse_land_cover(_request(_pixels(0, 0, 4, 4)))
    assert caught.value.status_code == 503


@pytest.mark.asyncio
async def test_slow_source_times_out() -> None:
    with (
        patch.object(land_cover_source, "count_classes", side_effect=TimeoutError),
        pytest.raises(HTTPException) as caught,
    ):
        await analyse_land_cover(_request(_pixels(0, 0, 4, 4)))
    assert caught.value.status_code == 504
