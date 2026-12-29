"""Testes da calibração regional das alturas estimadas (T3.1), sem rede."""

import json
from collections.abc import Callable, Iterator
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pyarrow as pa
import pytest
import shapely
from cityplanner_sdk import CityPlannerClient
from fastapi.testclient import TestClient
from shapely.geometry import box

from backend.app.api import morphology as morphology_api
from backend.app.main import app
from backend.app.services import calibration_service, gba_source, user_storage
from backend.app.services.height_calibration import (
    MIN_PAIRS,
    NotEnoughPairsError,
    apply_correction,
    fit_calibration,
    match_estimates,
)
from backend.app.services.morphology_service import MorphologyService
from backend.app.services.obm_source import BuildingSourceError
from backend.app.services.regional_data import Measurement
from tests.fixtures.fake_storage import FakeStorage
from tests.test_frontend_pages import AREA, LOGGED_IN, MORPHOLOGY, _page

AuthHeaders = Callable[[str], dict[str, str]]
SLOPE, INTERCEPT = 1.5, 2.0
WEST, SOUTH, STEP, SIZE = -9.140, 38.710, 0.001, 0.0002
COLUMNS = 10
FEATURE = {
    "type": "Feature",
    "properties": {},
    "geometry": shapely.geometry.mapping(box(WEST, SOUTH, WEST + 0.002, SOUTH + 0.002)),
}


def _place(index: int) -> tuple[float, float]:
    return WEST + (index % COLUMNS) * STEP, SOUTH + (index // COLUMNS) * STEP


def _table(heights: list[float]) -> pa.Table:
    rows = []
    for index, height in enumerate(heights):
        x, y = _place(index)
        polygon = shapely.to_wkb(box(x, y, x + SIZE, y + SIZE))
        rows.append({"geometry": polygon, "height": height})
    return pa.Table.from_pylist(rows)


def _measurements(heights: list[float]) -> list[Measurement]:
    places = (_place(index) for index in range(len(heights)))
    return [
        Measurement(x + SIZE / 2, y + SIZE / 2, height)
        for (x, y), height in zip(places, heights, strict=True)
    ]


ESTIMATES = [4.0 + index * 0.4 for index in range(50)]
MEASURED = [SLOPE * height + INTERCEPT for height in ESTIMATES]


# Ajuste ------------------------------------------------------------------------------


def test_recovers_a_known_linear_correction() -> None:
    fit = fit_calibration(*match_estimates(_measurements(MEASURED), [_table(ESTIMATES)]))
    assert (fit.method, fit.pairs, fit.accepted) == ("linear", 50, True)
    assert (fit.slope, fit.intercept_m) == pytest.approx((SLOPE, INTERCEPT))
    assert fit.rmse_after_m == pytest.approx(0, abs=1e-6)
    expected = np.sqrt(np.mean((np.array(ESTIMATES) - np.array(MEASURED)) ** 2))
    assert fit.rmse_before_m == pytest.approx(expected, abs=1e-3)
    assert "blocks" in fit.validation


def test_recovers_a_pure_offset_when_every_estimate_is_equal() -> None:
    fit = fit_calibration(*match_estimates(_measurements([12.0] * 40), [_table([9.0] * 40)]))
    assert (fit.method, fit.slope, fit.intercept_m) == ("offset", 1.0, 3.0)
    assert fit.bias_before_m == -3.0


def test_a_correction_that_does_not_help_is_not_accepted() -> None:
    signs = [1.0 if index % 2 else -1.0 for index in range(50)]
    measured = [height + sign for height, sign in zip(ESTIMATES, signs, strict=True)]
    fit = fit_calibration(*match_estimates(_measurements(measured), [_table(ESTIMATES)]))
    assert fit.rmse_after_m >= fit.rmse_before_m
    assert not fit.accepted


def test_a_negative_slope_is_never_accepted() -> None:
    measured = [60.0 - 2 * height for height in ESTIMATES]
    fit = fit_calibration(*match_estimates(_measurements(measured), [_table(ESTIMATES)]))
    assert fit.slope < 0
    assert not fit.accepted


def test_the_same_data_always_gives_the_same_result() -> None:
    noise = np.random.default_rng(1).normal(0, 2, 50)
    measured = list(np.array(MEASURED) + noise)
    fits = [
        fit_calibration(*match_estimates(_measurements(measured), [_table(ESTIMATES)]))
        for _ in range(2)
    ]
    assert fits[0] == fits[1]


def test_small_areas_use_random_groups() -> None:
    places = np.tile([WEST, SOUTH], (40, 1))
    fit = fit_calibration(np.array(ESTIMATES[:40]), np.array(MEASURED[:40]), places)
    assert "random" in fit.validation


def test_points_outside_buildings_or_without_an_estimate_do_not_count() -> None:
    table = _table([*ESTIMATES[:5], gba_source.NO_DATA_HEIGHT])
    points = [*_measurements([10.0] * 6), Measurement(0.0, 0.0, 10.0)]
    estimates, measured, places = match_estimates(points, [table])
    assert len(estimates) == len(measured) == len(places) == 5
    with pytest.raises(NotEnoughPairsError, match=f"Only 5 .* at least {MIN_PAIRS}"):
        fit_calibration(estimates, measured, places)


def test_several_points_in_one_building_count_once() -> None:
    points = [m for height in (9.0, 10.0, 30.0) for m in _measurements([height])]
    estimates, measured, _ = match_estimates(points, [_table([8.0])])
    assert (list(estimates), list(measured)) == ([8.0], [10.0])


def test_corrected_heights_have_a_floor() -> None:
    assert list(apply_correction(np.array([1.0, 10.0]), 1.0, -5.0)) == [2.0, 5.0]


# API ---------------------------------------------------------------------------------


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeStorage]:
    fake = FakeStorage()
    monkeypatch.setattr(user_storage, "storage_client", lambda: fake)
    monkeypatch.setattr(gba_source, "read_tile", lambda _tile, _bounds: _table(ESTIMATES))
    yield fake


def _csv(heights: list[float]) -> str:
    rows = (f"{m.longitude:.6f},{m.latitude:.6f},{m.height_m}" for m in _measurements(heights))
    return "\n".join(["longitude,latitude,height_m", *rows])


def _upload(client: TestClient, headers: dict[str, str], heights: list[float]) -> str:
    response = client.post("/regional-data/lisboa", content=_csv(heights), headers=headers)
    assert response.status_code == 201
    return str(response.json()["dataset_id"])


def _calibrate(client: TestClient, headers: dict[str, str], dataset_id: str) -> Any:
    body = {"region": "lisboa", "dataset_id": dataset_id}
    return client.post("/calibrations", json=body, headers=headers)


def test_calibrates_and_versions_a_region(storage: FakeStorage, auth_headers: AuthHeaders) -> None:
    client, ana, rui = TestClient(app), auth_headers("ana"), auth_headers("rui")
    dataset_id = _upload(client, ana, MEASURED)
    first = _calibrate(client, ana, dataset_id).json()
    second = _calibrate(client, ana, dataset_id).json()
    assert first["accepted"]
    assert first["slope"] == pytest.approx(SLOPE)
    assert second["version"] > first["version"]
    path = f"ana/gba-heights/lisboa/{first['version']}/calibration.json"
    assert json.loads(storage.files[("models", path)][0])["dataset_id"] == dataset_id
    items = client.get("/calibrations", headers=ana).json()["items"]
    assert [item["version"] for item in items] == [second["version"]]
    assert client.get("/calibrations", headers=rui).json()["items"] == []
    assert _calibrate(client, rui, dataset_id).status_code == 404


def test_a_rejected_calibration_is_not_saved(
    storage: FakeStorage, auth_headers: AuthHeaders
) -> None:
    client, ana = TestClient(app), auth_headers("ana")
    noisy = [height + (1 if i % 2 else -1) for i, height in enumerate(ESTIMATES)]
    result = _calibrate(client, ana, _upload(client, ana, noisy)).json()
    assert (result["accepted"], result["version"]) == (False, None)
    assert client.get("/calibrations", headers=ana).json()["items"] == []


def test_calibration_errors(
    storage: FakeStorage, auth_headers: AuthHeaders, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, ana = TestClient(app), auth_headers("ana")
    few = _calibrate(client, ana, _upload(client, ana, MEASURED[:10]))
    assert few.status_code == 422
    assert "Only 10 measurements" in few.json()["error"]["message"]

    dataset_id = _upload(client, ana, MEASURED)
    monkeypatch.setattr(calibration_service, "MAX_REGION_KM2", 0.1)
    assert "km²" in _calibrate(client, ana, dataset_id).json()["error"]["message"]
    monkeypatch.undo()
    monkeypatch.setattr(user_storage, "storage_client", lambda: storage)

    for error, code in ((BuildingSourceError("down"), 503), (TimeoutError(), 504)):
        monkeypatch.setattr(gba_source, "read_tile", MagicMock(side_effect=error))
        assert _calibrate(client, ana, dataset_id).status_code == code


# Morfologia --------------------------------------------------------------------------


def _buildings(*_args: Any) -> tuple[list[dict[str, Any]], list[str]]:
    common = {"centroid": [0.0, 0.0], "footprint_m2": 100.0, "building_type": "residential"}
    return [
        common | {"id": "known", "height_m": 9.0, "floors": 3, "area_m2": 300.0}
        | {"height_source": "obm"},
        common | {"id": "estimated", "height_m": 10.0, "floors": 3, "area_m2": 300.0}
        | {"height_source": "gba_estimate"},
        common | {"id": "unknown", "height_m": None, "floors": None, "area_m2": 100.0}
        | {"height_source": None},
    ], []  # fmt: skip


@pytest.fixture
def calibrated(
    storage: FakeStorage, auth_headers: AuthHeaders, monkeypatch: pytest.MonkeyPatch
) -> TestClient:
    monkeypatch.setattr(morphology_api, "morphology_service", MorphologyService(_buildings))
    client, ana = TestClient(app), auth_headers("ana")
    assert _calibrate(client, ana, _upload(client, ana, MEASURED)).json()["accepted"]
    return client


def test_morphology_corrects_only_the_estimated_heights(
    calibrated: TestClient, auth_headers: AuthHeaders
) -> None:
    body = {"geojson": FEATURE, "calibration_region": "lisboa"}
    headers = auth_headers("ana")
    data = calibrated.post("/morphology/analyze", json=body, headers=headers).json()
    heights = {b["id"]: b["height_m"] for b in data["details"]["building_samples"]}
    assert heights == {"known": 9.0, "estimated": pytest.approx(17.0), "unknown": None}
    floors = {b["id"]: b["floors"] for b in data["details"]["building_samples"]}
    assert floors["estimated"] == 6
    assert data["details"]["height_calibration"]["buildings_corrected"] == 1
    assert data["details"]["buildings_with_estimated_height"] == 1
    assert any("'lisboa' calibration" in note for note in data["details"]["notes"])

    plain = calibrated.post("/morphology/analyze", json={"geojson": FEATURE}, headers=headers)
    assert plain.json()["height_metrics"]["max_height_m"] == 10.0
    assert "height_calibration" not in plain.json()["details"]


def test_context_uses_the_same_calibration(
    calibrated: TestClient, auth_headers: AuthHeaders
) -> None:
    body = {"geojson": FEATURE, "buffer_m": 200, "calibration_region": "lisboa"}
    response = calibrated.post("/morphology/context", json=body, headers=auth_headers("ana"))
    rows = {row["label"]: row for row in response.json()["rows"]}
    assert rows["Average height"]["area_value"] == 13.0
    assert rows["Average height"]["context_value"] == 13.0


def test_an_area_outside_the_measured_region_is_flagged(
    calibrated: TestClient, auth_headers: AuthHeaders
) -> None:
    far = FEATURE | {"geometry": shapely.geometry.mapping(box(-8.62, 41.15, -8.619, 41.151))}
    body = {"geojson": far, "calibration_region": "lisboa"}
    data = calibrated.post("/morphology/analyze", json=body, headers=auth_headers("ana")).json()
    assert any("outside the region" in note for note in data["details"]["notes"])


def test_morphology_calibration_errors(calibrated: TestClient, auth_headers: AuthHeaders) -> None:
    body = {"geojson": FEATURE, "calibration_region": "lisboa"}
    other = calibrated.post("/morphology/analyze", json=body, headers=auth_headers("rui"))
    assert other.status_code == 404
    dbsm = body | {"data_source": "dbsm"}
    wrong = calibrated.post("/morphology/analyze", json=dbsm, headers=auth_headers("ana"))
    assert wrong.status_code == 422


def test_sdk_calibrates(storage: FakeStorage, make_token: Callable[..., str]) -> None:
    with CityPlannerClient(
        "http://testserver", token=make_token("ana"), http_client=TestClient(app)
    ) as client:
        dataset_id = client.upload_heights("lisboa", _csv(MEASURED))["dataset_id"]
        assert client.calibrate_heights("lisboa", dataset_id)["accepted"]


# Páginas -----------------------------------------------------------------------------


CALIBRATION = {
    "region": "lisboa",
    "pairs": 50,
    "rmse_before_m": 6.123,
    "rmse_after_m": 4.2,
    "accepted": True,
    "created_at": "2026-12-29T10:00:00Z",
}
DATASET = {
    "dataset_id": "d1",
    "region": "lisboa",
    "created_at": "2026-12-29T09:00:00Z",
    "size_bytes": 100,
}


def _response(payload: dict[str, Any]) -> MagicMock:
    response = MagicMock(status_code=200)
    response.json.return_value = payload
    return response


def _get(url: str, **_kwargs: Any) -> MagicMock:
    return _response({"items": [CALIBRATION if url.endswith("/calibrations") else DATASET]})


@pytest.mark.parametrize(
    ("accepted", "kind", "text"),
    [(True, "success", "from 6.12 m to 4.20 m"), (False, "warning", "Not saved")],
)
def test_regional_page_calibrates(accepted: bool, kind: str, text: str) -> None:
    result = _response(CALIBRATION | {"accepted": accepted})
    with (
        patch("requests.get", side_effect=_get),
        patch("requests.post", return_value=result) as post,
    ):
        page = _page("regional_data.py", LOGGED_IN).run()
        assert list(page.dataframe[0].value["Region"]) == ["lisboa"]
        next(b for b in page.button if b.label == "Calibrate").click().run()
    assert not page.exception
    assert post.call_args.kwargs["json"] == {"region": "lisboa", "dataset_id": "d1"}
    assert text in getattr(page, kind)[0].value


def test_morphology_page_sends_the_chosen_calibration() -> None:
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.get", side_effect=_get),
        patch("requests.post", return_value=_response(MORPHOLOGY)) as post,
    ):
        page = _page("morphology.py", LOGGED_IN).run()
        assert not page.checkbox  # o DBSM não usa alturas estimadas pelo GBA
        page.radio[0].set_value("auto").run()
        page.checkbox[0].check().run()
        page.button[0].click().run()
    assert not page.exception
    assert post.call_args.kwargs["json"]["calibration_region"] == "lisboa"
    assert page.metric
