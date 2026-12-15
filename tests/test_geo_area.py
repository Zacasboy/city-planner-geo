"""Testes de ``POST /geo/area`` e da área partilhada entre páginas (passo 4)."""

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.geo_area import EXAMPLE_AREA, summarize_area
from tests.test_frontend_pages import LOGGED_IN, _page

AuthHeaders = Callable[[str], dict[str, str]]
# 0,004° x 0,003° em Lisboa: cerca de 347,5 m x 333,1 m.
EXPECTED_LISBON_AREA_M2 = 115_822
PARIS = {
    "type": "Polygon",
    "coordinates": [[[2.0, 48.0], [2.0, 48.01], [2.01, 48.01], [2.01, 48.0], [2.0, 48.0]]],
}
BOWTIE = {
    "type": "Polygon",
    "coordinates": [
        [[-9.14, 38.73], [-9.13, 38.74], [-9.13, 38.73], [-9.14, 38.74], [-9.14, 38.73]]
    ],
}


def test_summary_measures_a_lisbon_block() -> None:
    summary = summarize_area(EXAMPLE_AREA)
    assert summary.area_m2 == pytest.approx(EXPECTED_LISBON_AREA_M2, rel=1e-3)
    assert summary.perimeter_m == pytest.approx(1361.6, rel=1e-3)
    assert summary.centroid.lng == pytest.approx(-9.14)
    assert summary.bbox == pytest.approx([-9.142, 38.736, -9.138, 38.739])
    assert summary.within_mainland_portugal is True


def test_summary_works_outside_portugal() -> None:
    summary = summarize_area(PARIS)
    assert summary.within_mainland_portugal is False
    assert summary.area_m2 > 0


def test_self_intersecting_polygon_is_repaired() -> None:
    summary = summarize_area(BOWTIE)
    assert summary.geometry["type"] == "MultiPolygon"
    assert summary.area_m2 > 0


def test_area_endpoint(auth_headers: AuthHeaders) -> None:
    response = TestClient(app).post(
        "/geo/area", json={"geojson": EXAMPLE_AREA}, headers=auth_headers("user-1")
    )
    assert response.status_code == 200
    assert response.json()["area_m2"] == pytest.approx(EXPECTED_LISBON_AREA_M2, rel=1e-3)


@pytest.mark.parametrize(
    "geojson",
    [{"type": "Point", "coordinates": [-9.1, 38.7]}, {"type": "Polygon", "coordinates": [[]]}],
)
def test_area_endpoint_rejects_non_areas(auth_headers: AuthHeaders, geojson: dict) -> None:
    response = TestClient(app).post(
        "/geo/area", json={"geojson": geojson}, headers=auth_headers("user-1")
    )
    assert response.status_code == 400


def test_area_endpoint_requires_login() -> None:
    assert TestClient(app).post("/geo/area", json={"geojson": EXAMPLE_AREA}).status_code == 401


def _drawn(geometry: dict[str, Any] | None) -> dict[str, Any]:
    return {"all_drawings": [{"geometry": geometry}] if geometry else None}


def _summary(inside: bool = True) -> MagicMock:
    response = MagicMock(status_code=200)
    response.json.return_value = summarize_area(EXAMPLE_AREA if inside else PARIS).model_dump()
    return response


def test_geo_page_sends_the_area_and_shares_it() -> None:
    with (
        patch("frontend.components.map_selector.st_folium", return_value=_drawn(EXAMPLE_AREA)),
        patch("requests.post", return_value=_summary()) as post,
    ):
        app = _page("geo.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    assert post.call_args.args[0].endswith("/geo/area")
    assert post.call_args.kwargs["json"] == {"geojson": EXAMPLE_AREA}
    assert any("11.58 ha" in s.value for s in app.success)
    assert app.metric[0].value == "11.58 ha"
    assert app.session_state["shared_area"] == EXAMPLE_AREA
    assert not app.warning


def test_geo_page_warns_outside_portugal() -> None:
    with (
        patch("frontend.components.map_selector.st_folium", return_value=_drawn(PARIS)),
        patch("requests.post", return_value=_summary(inside=False)),
    ):
        app = _page("geo.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert any("outside mainland Portugal" in w.value for w in app.warning)


def test_geo_page_shows_backend_errors() -> None:
    failure = MagicMock(status_code=400)
    failure.json.return_value = {"error": {"message": "A área não contém nenhum polígono"}}
    with (
        patch("frontend.components.map_selector.st_folium", return_value=_drawn(EXAMPLE_AREA)),
        patch("requests.post", return_value=failure),
    ):
        app = _page("geo.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert any("nenhum polígono" in e.value for e in app.error)
    assert "shared_area_summary" not in app.session_state


def test_other_pages_reuse_the_shared_area() -> None:
    with patch("frontend.components.map_selector.st_folium", return_value=_drawn(None)):
        app = _page("ecology.py", LOGGED_IN)
        app.session_state["shared_area"] = EXAMPLE_AREA
        app.run()
    assert not app.exception
    assert any("selected earlier" in c.value for c in app.caption)
    assert any(b.label.startswith("Query") for b in app.button)


def test_new_drawing_replaces_the_shared_area() -> None:
    with patch("frontend.components.map_selector.st_folium", return_value=_drawn(PARIS)):
        app = _page("forest.py", LOGGED_IN)
        app.session_state["shared_area"] = EXAMPLE_AREA
        app.session_state["shared_area_summary"] = {"area_m2": 1}
        app.run()
    assert app.session_state["shared_area"] == PARIS
    assert "shared_area_summary" not in app.session_state


def test_clear_button_forgets_the_area() -> None:
    with patch("frontend.components.map_selector.st_folium", return_value=_drawn(None)):
        app = _page("geo.py", LOGGED_IN)
        app.session_state["shared_area"] = EXAMPLE_AREA
        app.run()
        clear = next(b for b in app.button if b.label == "Clear selected area")
        clear.click().run()
    assert "shared_area" not in app.session_state
    assert any("draw a polygon" in i.value for i in app.info)
