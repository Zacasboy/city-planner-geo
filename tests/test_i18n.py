"""Testes das traduções da interface (T3.5)."""

import re
import string
from pathlib import Path

import pytest

from frontend.components.i18n import LANGUAGES, catalog, detect_language
from tests.test_frontend_pages import LOGGED_IN, _page

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
KEY_USE = re.compile(r"""\bt\(\s*f?["']([a-z_]+\.[a-z_{}]+)["']""")


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_every_language_has_every_key_with_the_same_placeholders() -> None:
    english = catalog("en")
    for language in LANGUAGES:
        texts = catalog(language)
        assert texts.keys() == english.keys(), language
        for key, text in texts.items():
            assert _fields(text) == _fields(english[key]), (language, key)
            assert text.strip(), (language, key)


def test_every_key_used_in_the_code_exists() -> None:
    used: set[str] = set()
    for path in FRONTEND.rglob("*.py"):
        used |= set(KEY_USE.findall(path.read_text(encoding="utf-8")))
    static = {key for key in used if "{" not in key}
    assert static, "no translated texts found"
    assert static <= catalog("en").keys(), static - catalog("en").keys()
    for template in used - static:  # export.notes_{fmt}
        prefix = template.split("{")[0]
        assert any(key.startswith(prefix) for key in catalog("en")), template


@pytest.mark.parametrize(
    ("locale", "language"),
    [("pt-PT", "pt"), ("pt-BR", "pt"), ("en-GB", "en"), ("fr-FR", "en"), (None, "en"), ("", "en")],
)
def test_browser_locale_detection(locale: str | None, language: str) -> None:
    assert detect_language(locale) == language


def test_portuguese_interface() -> None:
    app = _page("home.py", LOGGED_IN)
    app.session_state["language"] = "pt"
    app.run()
    assert not app.exception
    assert app.title[0].value == "Analise um lote em minutos, não em dias."
    assert any(b.label == "Sair" for b in app.button)


def test_language_selector_switches_and_survives_logout() -> None:
    app = _page("home.py", LOGGED_IN).run()
    assert app.title[0].value.endswith("not days.")
    selector = next(s for s in app.selectbox if s.key == "language_selector")
    selector.set_value("pt").run()
    assert app.session_state["language"] == "pt"
    assert app.title[0].value.endswith("não em dias.")
    next(b for b in app.button if b.label == "Sair").click().run()
    assert app.session_state["language"] == "pt"


@pytest.mark.parametrize(
    ("page", "title"),
    [
        ("ecology.py", "🌱 Painel ecológico"),
        ("forest.py", "🌲 Painel florestal"),
        ("morphology.py", "🏙️ Morfologia urbana"),
    ],
)
def test_translated_pages_render_in_portuguese(page: str, title: str) -> None:
    app = _page(page, LOGGED_IN)
    app.session_state["language"] = "pt"
    app.run()
    assert not app.exception
    assert app.title[0].value == title
    assert any("polígono" in info.value for info in app.info)


def test_3d_legend_and_tooltip_follow_the_language(monkeypatch: pytest.MonkeyPatch) -> None:
    from frontend.components import building_3d, i18n

    monkeypatch.setattr(i18n, "current_language", lambda: "pt")
    footprint = {"polygon": [[0, 0]], "height_m": 3.0, "height_known": False}
    assert "🟦 habitação" in building_3d.legend_lines("Building type")
    info = building_3d.layer_rows([footprint], "Height")[0]["info"]
    assert info.startswith("Altura: desconhecida")
    assert "Pisos: desconhecido" in info


def test_materials_page_in_portuguese_sends_the_same_parameters() -> None:
    from unittest.mock import patch

    from tests.test_frontend_pages import SUGGEST, _get_response

    with patch("requests.get", return_value=_get_response(SUGGEST)) as get:
        app = _page("materials.py", LOGGED_IN)
        app.session_state["language"] = "pt"
        app.run()
    assert not app.exception
    assert app.title[0].value == "🧱 Materiais"
    params = get.call_args.kwargs["params"]
    assert (params["basis"], params["carbon_metric"]) == ("per_m3", "fossil")
    assert list(app.dataframe[0].value["Material"]) == ["Glulam", "Concrete C30/37"]
    assert "Densidade (kg/m³)" in app.dataframe[0].value.columns


def test_ifc_page_in_portuguese() -> None:
    app = _page("bim.py", LOGGED_IN)
    app.session_state["language"] = "pt"
    app.run()
    assert not app.exception
    assert app.title[0].value == "🏢 Quantidades IFC"


def test_structural_page_in_portuguese_keeps_the_section_values() -> None:
    app = _page("structural.py", LOGGED_IN)
    app.session_state["language"] = "pt"
    app.run()
    assert not app.exception
    assert app.title[0].value.startswith("🏗️ Análise estrutural")
    section = next(r for r in app.radio if r.label == "Secção")
    assert section.value == "Rectangular"
    assert any(b.label == "Analisar viga" for b in app.button)


def test_reports_and_orchestration_pages_in_portuguese() -> None:
    app = _page("reports.py", LOGGED_IN)
    app.session_state["language"] = "pt"
    app.session_state["report_list"] = []
    app.run()
    assert not app.exception
    assert app.title[0].value == "📋 Relatórios de análise estrutural"
    labels = [box.label for box in app.checkbox]
    assert labels[0] == "Contexto ecológico (GBIF): corre primeiro a página Análise ecológica"
    orchestration = _page("orchestration.py", LOGGED_IN)
    orchestration.session_state["language"] = "pt"
    orchestration.run()
    assert not orchestration.exception
    assert any("GET /analysis/{id}" in text.value for text in orchestration.markdown)


def test_backend_client_errors_follow_the_language(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock, patch

    from frontend.components import backend_client, i18n
    from frontend.components.map_selector import validate_polygon

    monkeypatch.setattr(i18n, "current_language", lambda: "pt")
    failed = MagicMock(status_code=503)
    failed.json.return_value = {"error": {"message": "GBIF down"}}
    with patch("requests.get", return_value=failed):
        assert backend_client.get_json("/x") == (None, "Erro do backend 503: GBIF down")
    assert validate_polygon({"type": "Point"}) == (False, "Geometria de polígono inválida")
