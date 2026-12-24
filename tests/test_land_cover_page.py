"""Testes da secção de cobertura do solo da página Ecology."""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from streamlit.testing.v1 import AppTest

from tests.test_frontend_pages import AREA, LOGGED_IN, _page

LAND_COVER = {
    "area_m2": 48_700.0,
    "classes": [
        {"code": 50, "name": "built_up", "area_m2": 36_525.0, "percentage": 75.0},
        {"code": 10, "name": "tree_cover", "area_m2": 12_175.0, "percentage": 25.0},
    ],
    "vegetation_percentage": 25.0,
    "no_data_percentage": 0.0,
    "attribution": "© ESA WorldCover project",
    "notes": ["Nota de teste."],
}


def _run(payload: dict[str, Any], status: int = 200, language: str = "en") -> tuple[AppTest, Any]:
    response = MagicMock(status_code=status)
    response.json.return_value = payload
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response) as post,
    ):
        app = _page("ecology.py", LOGGED_IN)
        app.session_state["language"] = language
        app.run()
        app.button[1].click().run()
    assert not app.exception
    return app, post


@pytest.mark.parametrize(
    ("language", "names"),
    [("en", ["Built-up", "Tree cover"]), ("pt", ["Construído", "Árvores"])],
)
def test_shows_each_class_in_the_chosen_language(language: str, names: list[str]) -> None:
    app, post = _run(LAND_COVER, language=language)
    assert post.call_args.args[0].endswith("/ecology/land-cover")
    assert post.call_args.kwargs["json"] == {"geojson": AREA}
    assert [m.value for m in app.metric] == ["25.0 %", "4.87 ha"]
    table = app.dataframe[0].value
    assert list(table["class"]) == names
    assert list(table["percentage"]) == [75.0, 25.0]
    captions = [c.value for c in app.caption]
    assert "© ESA WorldCover project" in captions
    assert "Nota de teste." in captions


def test_area_without_data_says_so() -> None:
    app, _ = _run(LAND_COVER | {"classes": [], "vegetation_percentage": 0.0})
    assert any("no land cover data" in i.value for i in app.info)
    assert len(app.dataframe) == 0


def test_backend_error_is_shown() -> None:
    app, _ = _run({"error": {"message": "Could not read ESA WorldCover"}}, status=503)
    assert any("Could not read ESA WorldCover" in e.value for e in app.error)
    assert len(app.metric) == 0
