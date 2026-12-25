"""Testes do SDK Python (T3.3): contra a própria API (TestClient) e com respostas simuladas."""

import json
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest
from cityplanner_sdk import CityPlannerClient, CityPlannerError
from cityplanner_sdk import client as sdk_client
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.geo_area import EXAMPLE_AREA

BEAM = {
    "length": 6.0,
    "profile": "IPE 300",
    "youngs_modulus": 210e9,
    "density": 7850,
    "yield_stress": 355e6,
    "uniform_load": 10_000,
    "supports": [{"position": 0, "type": "pin"}, {"position": 6.0, "type": "roller"}],
}


@pytest.fixture
def api(make_token: Callable[..., str]) -> Iterator[CityPlannerClient]:
    with CityPlannerClient(
        "http://testserver", token=make_token("user-1"), http_client=TestClient(app)
    ) as client:
        yield client


def _mocked(handler: Callable[[httpx.Request], httpx.Response], **kwargs: Any) -> CityPlannerClient:
    transport = httpx.MockTransport(handler)
    return CityPlannerClient(
        "https://api.example",
        api_key="cpg_test",
        http_client=httpx.Client(transport=transport),
        **kwargs,
    )


def test_beam_with_a_profile_against_the_api(api: CityPlannerClient) -> None:
    result = api.analyze_beam(**BEAM)
    assert result["details"]["profile"] == "IPE 300"
    assert 0 < result["utilization_ratio"] < 1


def test_steel_reuse_against_the_api(api: CityPlannerClient) -> None:
    result = api.check_steel_reuse(profile="heb200", length_m=6, bow_weak_axis_mm=9)
    assert (result["profile"], result["status"]) == ("HEB 200", "outside_tolerances")
    assert "fire_or_impact" in result["missing"]


def test_catalogue_area_and_export_against_the_api(api: CityPlannerClient) -> None:
    assert len(api.steel_profiles()) == 52
    assert api.measure_area(EXAMPLE_AREA)["within_mainland_portugal"] is True
    layer = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": EXAMPLE_AREA, "properties": {"name": "lote"}}
    ]}  # fmt: skip
    content = api.export({"area": layer}, fmt="geojson", basename="lote")
    assert json.loads(content)["features"][0]["properties"]["name"] == "lote"


def test_api_errors_raise_with_request_id(api: CityPlannerClient) -> None:
    with pytest.raises(CityPlannerError) as raised:
        api.analyze_beam(**(BEAM | {"profile": "IPE 999"}))
    assert raised.value.status_code == 422
    assert raised.value.request_id


def test_api_key_header_and_morphology_feature() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"building_count": 3})

    assert _mocked(handler).morphology(EXAMPLE_AREA)["building_count"] == 3
    assert seen[0].headers["X-API-Key"] == "cpg_test"
    assert "Authorization" not in seen[0].headers
    assert json.loads(seen[0].content)["geojson"]["type"] == "Feature"


def test_report_sends_the_idempotency_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"report_id": "r1"})

    assert _mocked(handler).create_report(BEAM, {}, idempotency_key="lote-12-viga") == "r1"
    assert seen[0].headers["Idempotency-Key"] == "lote-12-viga"


def test_retries_respect_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr(sdk_client.time, "sleep", waits.append)
    answers = iter([
        httpx.Response(429, headers={"Retry-After": "7"}, json={"error": {"message": "slow"}}),
        httpx.Response(503, json={"error": {"message": "down"}}),
        httpx.Response(200, json={"profiles": []}),
    ])  # fmt: skip
    assert _mocked(lambda _r: next(answers)).steel_profiles() == []
    assert waits == [7, 2.0]


def test_gives_up_after_the_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sdk_client.time, "sleep", lambda _s: None)
    limited = httpx.Response(
        429, headers={"Retry-After": "30", "X-Request-ID": "abc"}, json={"error": {"message": "x"}}
    )
    with pytest.raises(CityPlannerError) as raised:
        _mocked(lambda _r: limited, retries=1).steel_profiles()
    assert raised.value.retry_after_s == 30
    assert raised.value.request_id == "abc"


def test_non_json_errors_are_reported() -> None:
    with pytest.raises(CityPlannerError, match="Bad gateway"):
        _mocked(lambda _r: httpx.Response(400, text="Bad gateway"), retries=0).steel_profiles()


@pytest.mark.parametrize("credentials", [{}, {"api_key": "k", "token": "t"}])
def test_exactly_one_credential(credentials: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="exactly one"):
        CityPlannerClient("https://api.example", **credentials)
