"""Testes das pegadas 3D e da comparação com a envolvente (T2.6)."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from shapely.geometry import MultiPolygon, Polygon, box, shape

from backend.app.main import app
from backend.app.services import morphology_footprints, morphology_service
from backend.app.services.geo_utils import (
    point_tm06_to_wgs84,
    polygon_tm06_to_wgs84,
    polygon_wgs84_to_tm06,
    ring_tm06_to_wgs84,
)
from backend.app.services.morphology_context import ContextRequest
from backend.app.services.morphology_service import MorphologyRequest, MorphologyService
from backend.app.services.obm_source import _footprint_ring

SQUARE = {
    "type": "Feature",
    "geometry": {
        "type": "Polygon",
        "coordinates": [
            [[-9.14, 38.72], [-9.14, 38.73], [-9.13, 38.73], [-9.13, 38.72], [-9.14, 38.72]]
        ],
    },
}
SQUARE_POLYGON_M = polygon_wgs84_to_tm06(shape(SQUARE["geometry"]))
CENTRE_M = SQUARE_POLYGON_M.centroid
BUILDING_SIDE_M = 10.0
LISBON_BOUNDS = (-9.14, 38.72, -9.13, 38.73)


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    morphology_service._cache.clear()
    yield
    morphology_service._cache.clear()


def _building(identifier: str, height_m: float | None, dx: float = 0.0, side: float = 10.0) -> dict:
    x, y = CENTRE_M.x + dx, CENTRE_M.y
    ring = list(box(x, y, x + side, y + side).exterior.coords)
    floors = None if height_m is None else round(height_m / 3)
    return {
        "id": identifier,
        "centroid": [x, y],
        "footprint_m2": side * side,
        "area_m2": side * side * (floors or 1),
        "height_m": height_m,
        "floors": floors,
        "building_type": "residential",
        "footprint_m": [list(point) for point in ring],
    }


def _service(buildings: list[dict]) -> MorphologyService:
    return MorphologyService(fetcher=lambda *_: (buildings, []))


@pytest.mark.asyncio
async def test_footprints_are_only_returned_when_requested() -> None:
    service = _service([_building("a", 9.0)])
    plain = await service.analyze_morphology(MorphologyRequest(geojson=SQUARE))
    assert plain.footprints is None
    wanted = await service.analyze_morphology(
        MorphologyRequest(geojson=SQUARE, include_footprints=True)
    )
    assert wanted.footprints is not None and len(wanted.footprints) == 1


@pytest.mark.asyncio
async def test_footprint_is_a_closed_wgs84_ring_with_height_and_type() -> None:
    service = _service([_building("a", 9.0)])
    response = await service.analyze_morphology(
        MorphologyRequest(geojson=SQUARE, include_footprints=True)
    )
    footprint = (response.footprints or [])[0]
    ring = footprint["polygon"]
    assert ring[0] == ring[-1]
    west, south, east, north = LISBON_BOUNDS
    assert all(west < lng < east and south < lat < north for lng, lat in ring)
    assert Polygon(ring).area > 0
    assert footprint["height_m"] == 9.0
    assert footprint["height_known"] is True
    assert footprint["building_type"] == "residential"


@pytest.mark.asyncio
async def test_unknown_height_gets_a_default_and_is_flagged() -> None:
    service = _service([_building("a", None)])
    response = await service.analyze_morphology(
        MorphologyRequest(geojson=SQUARE, include_footprints=True)
    )
    footprint = (response.footprints or [])[0]
    assert footprint["height_known"] is False
    assert footprint["height_m"] == morphology_footprints.DEFAULT_UNKNOWN_HEIGHT_M


@pytest.mark.asyncio
async def test_footprints_are_truncated_to_the_largest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(morphology_footprints, "MAX_FOOTPRINTS", 2)
    buildings = [
        _building("small", 6.0, dx=0, side=5.0),
        _building("big", 6.0, dx=30, side=20.0),
        _building("medium", 6.0, dx=70, side=10.0),
    ]
    response = await _service(buildings).analyze_morphology(
        MorphologyRequest(geojson=SQUARE, include_footprints=True)
    )
    assert [f["id"] for f in response.footprints or []] == ["big", "medium"]
    assert response.details["footprints_truncated"] is True
    assert response.building_count == 3


@pytest.mark.asyncio
async def test_samples_do_not_carry_the_footprint_ring() -> None:
    response = await _service([_building("a", 9.0)]).analyze_morphology(
        MorphologyRequest(geojson=SQUARE, include_detailed_metrics=True)
    )
    assert all("footprint_m" not in sample for sample in response.details["building_samples"])


@pytest.mark.asyncio
async def test_mock_buildings_have_footprints_too() -> None:
    response = await MorphologyService().analyze_morphology(
        MorphologyRequest(geojson=SQUARE, data_source="mock", include_footprints=True)
    )
    assert response.footprints and len(response.footprints) == response.building_count


def test_ring_conversion_matches_the_point_conversion() -> None:
    ring = [[CENTRE_M.x, CENTRE_M.y], [CENTRE_M.x + 50, CENTRE_M.y + 50]]
    converted = ring_tm06_to_wgs84(ring)
    assert converted[1] == pytest.approx(list(point_tm06_to_wgs84(*ring[1])))


def test_polygon_conversion_keeps_holes() -> None:
    donut = box(0, 0, 100, 100).difference(box(25, 25, 75, 75))
    shifted = Polygon(
        [(x + CENTRE_M.x, y + CENTRE_M.y) for x, y in donut.exterior.coords],
        [[(x + CENTRE_M.x, y + CENTRE_M.y) for x, y in hole.coords] for hole in donut.interiors],
    )
    converted = polygon_tm06_to_wgs84(shifted)
    assert len(converted.interiors) == 1


def test_footprint_ring_uses_the_largest_part_of_a_multipolygon() -> None:
    multi = MultiPolygon([box(0, 0, 1, 1), box(10, 10, 14, 14)])
    ring = _footprint_ring(multi)
    assert Polygon(ring).area == pytest.approx(16.0)
    assert ring[0] == ring[-1]


def _request(buffer_m: int = 500, source: str = "auto") -> ContextRequest:
    return ContextRequest(geojson=SQUARE, buffer_m=buffer_m, data_source=source)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_context_uses_a_ring_and_compares_the_same_metrics() -> None:
    calls: list[float] = []

    def fetcher(_polygon: Any, polygon_m: Any) -> tuple[list[dict], list[str]]:
        calls.append(polygon_m.area)
        inside = [_building("a", 12.0)] if len(calls) == 1 else [_building("b", 6.0, dx=-400)]
        return inside, []

    comparison = await MorphologyService(fetcher=fetcher).compare_with_surroundings(_request())
    assert len(calls) == 2
    assert calls[1] > calls[0]
    assert comparison.area_building_count == comparison.context_building_count == 1
    rows = {row.metric: row for row in comparison.rows}
    assert rows["average_height_m"].area_value == 12.0
    assert rows["average_height_m"].context_value == 6.0
    assert rows["average_height_m"].difference_percent == 100.0
    assert comparison.buffer_m == 500
    assert comparison.notes


@pytest.mark.asyncio
async def test_context_without_buildings_gives_no_percentage() -> None:
    calls = []

    def fetcher(*_args: Any) -> tuple[list[dict], list[str]]:
        calls.append(1)
        return ([_building("a", 9.0)] if len(calls) == 1 else []), []

    comparison = await MorphologyService(fetcher=fetcher).compare_with_surroundings(_request())
    rows = {row.metric: row for row in comparison.rows}
    assert rows["building_density_per_km2"].context_value == 0.0
    assert rows["building_density_per_km2"].difference_percent is None


@pytest.mark.asyncio
async def test_context_ring_that_is_too_large_is_rejected() -> None:
    big = {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [[-9.20, 38.70], [-9.20, 38.74], [-9.15, 38.74], [-9.15, 38.70], [-9.20, 38.70]]
            ],
        },
    }
    request = ContextRequest(geojson=big, buffer_m=1500)
    service = MorphologyService(fetcher=lambda *_: pytest.fail("must not fetch"))
    with pytest.raises(HTTPException) as error:
        await service.compare_with_surroundings(request)
    assert error.value.status_code == 400


@pytest.mark.asyncio
async def test_context_works_with_mock_data() -> None:
    comparison = await MorphologyService().compare_with_surroundings(_request(source="mock"))
    assert comparison.context_building_count > 0
    assert len(comparison.rows) == 8


def test_context_route_validates_buffer_and_requires_auth(
    auth_headers: Callable[[str], dict[str, str]],
) -> None:
    client = TestClient(app)
    body = {"geojson": SQUARE, "data_source": "mock"}
    assert client.post("/morphology/context", json=body).status_code in (401, 403)
    ok = client.post("/morphology/context", json=body, headers=auth_headers("user-1"))
    assert ok.status_code == 200
    assert ok.json()["buffer_m"] == 500
    too_wide = client.post(
        "/morphology/context", json={**body, "buffer_m": 99999}, headers=auth_headers("user-1")
    )
    assert too_wide.status_code == 422


def test_analyze_route_returns_footprints_on_request(
    auth_headers: Callable[[str], dict[str, str]],
) -> None:
    response = TestClient(app).post(
        "/morphology/analyze",
        json={"geojson": SQUARE, "data_source": "mock", "include_footprints": True},
        headers=auth_headers("user-1"),
    )
    assert response.status_code == 200
    assert len(response.json()["footprints"]) == response.json()["building_count"]
