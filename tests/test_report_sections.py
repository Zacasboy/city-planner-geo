"""Relatório PDF com morfologia urbana e materiais (passo 8, PRD F7)."""

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.app.api import reports as reports_api
from backend.app.main import app
from backend.app.services import reports_service
from backend.app.services.report_context import (
    LandCoverContext,
    MaterialsContext,
    MorphologyContext,
)
from backend.app.services.reports_service import ReportsService
from tests.test_frontend_pages import LOGGED_IN, MORPHOLOGY, _page
from tests.test_land_cover_page import LAND_COVER
from tests.test_reports_service import BEAM, RESULTS

AuthHeaders = Callable[[str], dict[str, str]]
TYPOLOGY = {
    "label": "Compact <b>block</b>",
    "reasons": ["40 buildings"],
    "disclaimer": "Indicative",
}
MATERIALS = {
    "category": "structural",
    "basis": "per_m3",
    "carbon_metric": "fossil",
    "sort": "carbon",
    "results": [
        {
            "id": "c",
            "name": "Concrete C30/37",
            "unit": "kg CO2e per m3",
            "gwp": 250.1,
            "dataset": {},
        },
        {"id": "g", "name": "Glulam", "unit": "kg CO2e per m3", "gwp": 80.5, "user_cost": 90.0},
    ],
    "notes": ["Values per declared unit."],
    "source": {"name": "ÖKOBAUDAT", "release": "2024-II", "module": "A1-A3"},
}
LAND_COVER_CONTEXT = LAND_COVER | {"source": "ESA WorldCover 2021 v200", "no_data_percentage": 2.0}
MORPHOLOGY_CONTEXT = MORPHOLOGY | {"typology": TYPOLOGY, "attribution": "OpenBuildingMap (test)"}


async def _html(monkeypatch: pytest.MonkeyPatch, **sections: Any) -> str:
    rendered: dict[str, str] = {}

    def fake_render(html: str) -> bytes:
        rendered["html"] = html
        return b"%PDF-fake"

    monkeypatch.setattr(reports_service, "supabase", MagicMock())
    monkeypatch.setattr(ReportsService, "_render_pdf", staticmethod(fake_render))
    await ReportsService().generate_structural_report(BEAM, RESULTS, user_id="u", **sections)
    return rendered["html"]


@pytest.mark.asyncio
async def test_morphology_and_materials_sections(monkeypatch: pytest.MonkeyPatch) -> None:
    morphology = MorphologyContext.model_validate(MORPHOLOGY_CONTEXT).model_dump()
    materials = MaterialsContext.model_validate(MATERIALS).model_dump()
    html = await _html(monkeypatch, morphology=morphology, materials=materials)
    assert "Urban Morphology" in html
    assert "10.00 ha" in html
    assert "Floor area ratio" in html
    assert "Compact &lt;b&gt;block&lt;/b&gt;" in html
    assert "OpenBuildingMap (test)" in html
    assert "Materials (embodied carbon A1-A3)" in html
    assert "Concrete C30/37" in html
    assert "90.00" in html
    assert "ÖKOBAUDAT · 2024-II · A1-A3" in html


@pytest.mark.asyncio
async def test_sections_are_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    html = await _html(monkeypatch)
    assert "Urban Morphology" not in html
    assert "Materials (embodied" not in html
    assert "Land cover" not in html


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("en", ["Land cover", "Built-up", "Tree cover", "Without data", "not official"]),
        (
            "pt",
            ["Cobertura do solo", "Construído", "Árvores", "Sem dados", "não informação oficial"],
        ),
    ],
)
@pytest.mark.asyncio
async def test_land_cover_section(
    monkeypatch: pytest.MonkeyPatch, language: str, expected: list[str]
) -> None:
    land_cover = LandCoverContext.model_validate(LAND_COVER_CONTEXT).model_dump()
    html = await _html(monkeypatch, land_cover=land_cover, language=language)
    for text in [*expected, "4.87 ha", "75.0 %", "3.65", "© ESA WorldCover project"]:
        assert text in html
    assert "Nota de teste" not in html


@pytest.mark.asyncio
async def test_land_cover_without_classes_or_with_an_unknown_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty = LandCoverContext.model_validate(LAND_COVER_CONTEXT | {"classes": []}).model_dump()
    assert "Share of the area" not in await _html(monkeypatch, land_cover=empty)
    new = LAND_COVER_CONTEXT | {
        "classes": [{"name": "new_<b>class</b>", "area_m2": 1, "percentage": 100}]
    }
    html = await _html(monkeypatch, land_cover=LandCoverContext.model_validate(new).model_dump())
    assert "new &lt;b&gt;class&lt;/b&gt;" in html


def test_every_land_cover_class_has_a_report_text() -> None:
    from backend.app.services.land_cover_source import CLASS_NAMES
    from backend.app.services.report_text import report_texts

    assert {f"land_cover.{name}" for name in CLASS_NAMES.values()} <= report_texts("en").keys()


def test_contexts_drop_unknown_fields_and_footprints() -> None:
    context = MorphologyContext.model_validate(MORPHOLOGY_CONTEXT | {"footprints": [{"id": 1}]})
    assert "footprints" not in context.model_dump()


def test_endpoint_passes_sections_to_the_service(
    monkeypatch: pytest.MonkeyPatch, auth_headers: AuthHeaders
) -> None:
    generate = MagicMock(return_value="11111111-2222-3333-4444-555555555555")

    async def fake_generate(**kwargs: Any) -> str:
        return str(generate(**kwargs))

    monkeypatch.setattr(reports_api.reports_service, "generate_structural_report", fake_generate)
    response = TestClient(app).post(
        "/reports/structural",
        json={
            "beam_data": BEAM,
            "analysis_results": RESULTS,
            "morphology": MORPHOLOGY_CONTEXT,
            "materials": MATERIALS,
            "land_cover": LAND_COVER_CONTEXT,
        },
        headers=auth_headers("user-1"),
    )
    assert response.status_code == 201
    kwargs = generate.call_args.kwargs
    assert kwargs["morphology"]["building_count"] == 40
    assert kwargs["materials"]["results"][1]["user_cost"] == 90.0
    assert kwargs["land_cover"]["classes"][0]["percentage"] == 75.0


def test_endpoint_limits_section_sizes(auth_headers: AuthHeaders) -> None:
    too_long = MATERIALS | {"notes": ["x"] * 11}
    response = TestClient(app).post(
        "/reports/structural",
        json={"beam_data": BEAM, "analysis_results": RESULTS, "materials": too_long},
        headers=auth_headers("user-1"),
    )
    assert response.status_code == 422


def test_reports_page_sends_morphology_and_materials() -> None:
    analysis = MagicMock(status_code=200)
    analysis.json.return_value = {"max_deflection": 0, "max_stress": 0, "utilization_ratio": 0}
    created = MagicMock(status_code=201)
    created.json.return_value = {"report_id": "11111111-2222-3333-4444-555555555555"}
    morphology = MORPHOLOGY | {"footprints": [{"id": 1}], "typology": TYPOLOGY}
    with patch("requests.post", side_effect=[analysis, created]) as post:
        page = _page("reports.py", LOGGED_IN)
        page.session_state["morphology_result"] = {"polygon": {}, "data": morphology}
        page.session_state["materials_result"] = MATERIALS
        page.session_state["land_cover_result"] = {"polygon": {}, "data": LAND_COVER_CONTEXT}
        page.run()
        labels = [c.label for c in page.checkbox]
        assert labels[0].startswith("Ecological context (GBIF): run the Ecological Analysis page")
        assert [c.value for c in page.checkbox] == [False, True, True, True]
        page.button[0].click().run()
    body = post.call_args_list[1].kwargs["json"]
    assert body["ecology"] is None
    assert body["land_cover"]["vegetation_percentage"] == 25.0
    assert body["morphology"]["attribution"] == "OpenBuildingMap (test)"
    assert "footprints" not in body["morphology"]
    assert body["materials"]["results"][0]["name"] == "Concrete C30/37"


def test_materials_page_keeps_the_last_result() -> None:
    response = MagicMock(status_code=200)
    response.json.return_value = MATERIALS | {"unavailable_on_basis": []}
    with patch("requests.get", return_value=response):
        page = _page("materials.py", LOGGED_IN).run()
    assert page.session_state["materials_result"]["category"] == "structural"


@pytest.mark.asyncio
async def test_report_in_portuguese(monkeypatch: pytest.MonkeyPatch) -> None:
    morphology = MorphologyContext.model_validate(MORPHOLOGY_CONTEXT).model_dump()
    html = await _html(monkeypatch, morphology=morphology, language="pt")
    assert '<html lang="pt">' in html
    assert "Relatório de análise de viga" in html
    assert "Detalhes da análise" in html
    assert "Índice de construção" in html
    assert "apoio móvel a 5 m" in html
    assert "Estes resultados são uma estimativa preliminar" in html
    assert "Analysis Results" not in html
    assert "Compact &lt;b&gt;block&lt;/b&gt;" in html


def test_report_texts_have_the_same_keys_and_placeholders() -> None:
    import string

    from backend.app.services.report_text import _load

    def fields(text: str) -> set[str]:
        return {name for _, name, _, _ in string.Formatter().parse(text) if name}

    english, portuguese = _load("en"), _load("pt")
    assert english.keys() == portuguese.keys()
    for key, text in english.items():
        assert fields(text) == fields(portuguese[key]), key


def test_report_request_rejects_unknown_language(auth_headers: AuthHeaders) -> None:
    body = {"beam_data": BEAM, "analysis_results": RESULTS, "language": "fr"}
    response = TestClient(app).post("/reports/structural", json=body, headers=auth_headers("u1"))
    assert response.status_code == 422
