"""Testes da página Projects (passo 9) com o AppTest e o backend simulado."""

from typing import Any
from unittest.mock import MagicMock, patch

from tests.test_frontend_pages import AREA, LOGGED_IN, _page

PROJECT = {
    "id": "p1",
    "name": "Lote Alfama",
    "description": "Estudo prévio",
    "created_at": "2026-12-15T10:00:00Z",
    "updated_at": "2026-12-15T10:00:00Z",
}
SAVED = {
    "id": "a1",
    "project_id": "p1",
    "name": "Quarteirão",
    "geometry": AREA,
    "created_at": "2026-12-15T10:05:00Z",
}


def _response(payload: dict[str, Any] | None, code: int = 200) -> MagicMock:
    response = MagicMock(status_code=code)
    response.json.return_value = payload
    return response


def _get(url: str, **_kwargs: Any) -> MagicMock:
    if url.endswith("/areas"):
        return _response({"items": [SAVED], "limit": 50, "offset": 0})
    return _response({"items": [PROJECT], "limit": 50, "offset": 0})


def test_lists_projects_and_uses_a_saved_area() -> None:
    with patch("requests.get", side_effect=_get):
        app = _page("projects.py", LOGGED_IN).run()
        assert not app.exception
        assert app.selectbox[0].value["name"] == "Lote Alfama"
        assert any("Quarteirão" in m.value for m in app.markdown)
        next(b for b in app.button if b.label == "Use").click().run()
    assert app.session_state["shared_area"] == AREA
    assert any("selected area on every map page" in s.value for s in app.success)


def test_saves_the_selected_area() -> None:
    with (
        patch("requests.get", side_effect=_get),
        patch("requests.post", return_value=_response(SAVED, 201)) as post,
    ):
        app = _page("projects.py", LOGGED_IN)
        app.session_state["shared_area"] = AREA
        app.run()
        app.text_input(key="area_name").set_value("Novo lote").run()
        next(b for b in app.button if b.label == "Save the selected area").click().run()
    assert not app.exception
    assert post.call_args.args[0].endswith("/projects/p1/areas")
    assert post.call_args.kwargs["json"] == {"name": "Novo lote", "geojson": AREA}


def test_creates_a_project_when_there_is_none() -> None:
    empty = _response({"items": [], "limit": 50, "offset": 0})
    with (
        patch("requests.get", return_value=empty),
        patch("requests.post", return_value=_response(PROJECT, 201)) as post,
    ):
        app = _page("projects.py", LOGGED_IN).run()
        assert any("no projects yet" in i.value for i in app.info)
        app.text_input[0].set_value("Lote Alfama")
        next(b for b in app.button if b.label == "Create project").click().run()
    assert post.call_args.kwargs["json"] == {"name": "Lote Alfama", "description": None}


def test_deletes_an_area() -> None:
    with (
        patch("requests.get", side_effect=_get),
        patch("requests.delete", return_value=_response(None, 204)) as delete,
    ):
        app = _page("projects.py", LOGGED_IN).run()
        next(b for b in app.button if b.label == "Delete").click().run()
    assert not app.exception
    assert delete.call_args.args[0].endswith("/projects/p1/areas/a1")


def test_shows_backend_errors() -> None:
    failure = _response({"error": {"message": "down"}}, 503)
    with patch("requests.get", return_value=failure):
        app = _page("projects.py", LOGGED_IN).run()
    assert any("down" in e.value for e in app.error)
