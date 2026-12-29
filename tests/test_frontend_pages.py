"""Testes das páginas Streamlit com o AppTest (sem navegador nem backend)."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from streamlit.testing.v1 import AppTest

REPO_ROOT = Path(__file__).resolve().parent.parent
PAGES = REPO_ROOT / "frontend" / "pages"
# Teto, não duração típica: o primeiro import do folium em frio pode demorar.
SCRIPT_TIMEOUT_S = 120

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _page(name: str, user: object | None = None) -> AppTest:
    app = AppTest.from_file(str(PAGES / name), default_timeout=SCRIPT_TIMEOUT_S)
    app.session_state["user"] = user
    app.session_state["access_token"] = "token-de-teste" if user else None
    return app


LOGGED_IN = SimpleNamespace(email="ana@exemplo.pt")


def _without_supabase_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simula a falta de credenciais, mesmo que exista `.streamlit/secrets.toml`."""
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)
    monkeypatch.setattr("frontend.components.supabase_client.get_setting", lambda *_a, **_k: "")


@pytest.mark.parametrize(
    "name",
    [
        "home.py",
        "geo.py",
        "ecology.py",
        "forest.py",
        "morphology.py",
        "structural.py",
        "orchestration.py",
        "materials.py",
        "bim.py",
    ],
)
def test_page_runs_without_exception(name: str) -> None:
    app = _page(name, LOGGED_IN).run()
    assert not app.exception


def test_reports_page_runs_without_exception() -> None:
    app = _page("reports.py", LOGGED_IN).run()
    assert not app.exception
    assert app.title[0].value.endswith("Structural Analysis Reports")


def test_home_page_asks_for_login_when_anonymous() -> None:
    app = _page("home.py").run()
    assert not app.exception
    assert any("log in" in w.value for w in app.warning)


def test_login_without_credentials_stops_with_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    _without_supabase_config(monkeypatch)
    app = _page("login.py").run()
    assert not app.exception
    assert any("credentials not configured" in w.value for w in app.warning)


def test_signup_without_credentials_stops_with_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    _without_supabase_config(monkeypatch)
    app = _page("signup.py").run()
    assert not app.exception
    assert any("credentials not configured" in w.value for w in app.warning)


def test_login_stores_user_and_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "http://fake")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_fake")
    client = MagicMock()
    client.auth.sign_in_with_password.return_value = SimpleNamespace(
        user=LOGGED_IN, session=SimpleNamespace(access_token="acc", refresh_token="ref")
    )
    with patch("frontend.components.supabase_client.create_client", return_value=client):
        app = _page("login.py").run()
        app.text_input[0].set_value("ana@exemplo.pt")
        app.text_input[1].set_value("segredo")
        app.button[0].click().run()
    assert app.session_state["access_token"] == "acc"
    assert app.session_state["user"].email == "ana@exemplo.pt"


def test_login_without_session_does_not_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "http://fake")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_fake")
    client = MagicMock()
    client.auth.sign_in_with_password.return_value = SimpleNamespace(user=LOGGED_IN, session=None)
    with patch("frontend.components.supabase_client.create_client", return_value=client):
        app = _page("login.py").run()
        app.text_input[0].set_value("ana@exemplo.pt")
        app.text_input[1].set_value("segredo")
        app.button[0].click().run()
    assert not app.exception
    assert any("Login failed" in e.value for e in app.error)


def _catalogue_response() -> MagicMock:
    catalogue = MagicMock(status_code=200)
    catalogue.json.return_value = {"profiles": [{"name": "IPE 300"}, {"name": "HEB 200"}]}
    return catalogue


def test_structural_page_shows_backend_results() -> None:
    result = {
        "max_deflection": 0.0417,
        "max_stress": 1.0e6,
        "utilization_ratio": 0.004,
        "details": {"analysis_method": "Analytical", "beam_length_m": 5.0},
    }
    response = MagicMock(status_code=200)
    response.json.return_value = result
    with (
        patch("requests.post", return_value=response) as post,
        patch("requests.get", return_value=_catalogue_response()),
    ):
        app = _page("structural.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    assert post.call_args.kwargs["json"]["youngs_modulus"] == 200e9
    assert post.call_args.kwargs["json"]["include_self_weight"] is True
    assert [m.value for m in app.metric][0] == "41.70 mm"


def test_structural_page_sends_the_chosen_profile() -> None:
    result = {"max_deflection": 0.01, "max_stress": 1.0e8, "utilization_ratio": 0.3}
    post_response = MagicMock(status_code=200)
    post_response.json.return_value = result
    catalogue = MagicMock(status_code=200)
    catalogue.json.return_value = {"profiles": [{"name": "IPE 300"}, {"name": "HEA 200"}]}
    with (
        patch("requests.post", return_value=post_response) as post,
        patch("requests.get", return_value=catalogue) as get,
    ):
        app = _page("structural.py", LOGGED_IN).run()
        app.radio[0].set_value("HEA").run()
        app.button[0].click().run()
    assert not app.exception
    assert app.selectbox[0].options == ["HEA 200"]
    body = post.call_args.kwargs["json"]
    assert body["profile"] == "HEA 200"
    assert "width" not in body
    assert "height" not in body
    assert get.call_count == 1


def test_structural_page_falls_back_to_rectangle_without_catalogue() -> None:
    failure = MagicMock(status_code=503)
    failure.json.return_value = {"error": {"message": "down"}}
    with patch("requests.get", return_value=failure):
        app = _page("structural.py", LOGGED_IN).run()
        app.radio[0].set_value("IPE").run()
    assert not app.exception
    assert any("profile catalogue" in w.value for w in app.warning)
    assert not [s for s in app.selectbox if s.label == "Profile"]
    assert any("screening cannot run" in w.value for w in app.warning)


def _screen(result: dict[str, object]) -> tuple[AppTest, MagicMock]:
    response = MagicMock(status_code=200)
    response.json.return_value = result
    with (
        patch("requests.post", return_value=response) as post,
        patch("requests.get", return_value=_catalogue_response()),
    ):
        app = _page("structural.py", LOGGED_IN).run()
        app.selectbox[0].set_value("HEB 200")
        reuse = [n for n in app.number_input if n.label.startswith("Bow in the web")][0]
        reuse.set_value(9.0)
        app.radio[1].set_value(False)
        app.button[1].click().run()
    return app, post


REUSE_RESULT = {
    "status": "outside_tolerances",
    "profile": "HEB 200",
    "checks": [
        {
            "name": "bow_strong_axis",
            "measured_mm": 9.0,
            "limit_mm": 6.0,
            "utilization_ratio": 1.5,
            "passed": False,
            "reference": "EN 1090-2",
        }
    ],
    "exclusions": ["fire_or_impact"],
    "missing": ["bow_weak_axis_mm"],
    "note": "Geometric screening only",
}


def test_reuse_screening_sends_measurements_and_unknowns() -> None:
    app, post = _screen(REUSE_RESULT)
    assert not app.exception
    assert post.call_args.args[0].endswith("/structural/reuse")
    body = post.call_args.kwargs["json"]
    assert (body["profile"], body["length_m"], body["bow_strong_axis_mm"]) == ("HEB 200", 6.0, 9.0)
    assert body["bow_weak_axis_mm"] is None
    assert body["local_buckling_or_yielding"] is False
    assert body["fire_or_impact"] is None
    assert any("Outside tolerances" in w.value for w in app.warning)
    assert any("Exposed to fire" in e.value for e in app.error)
    assert any("Bow in the flange plane" in i.value for i in app.info)
    assert len(app.dataframe) == 1


def test_reuse_screening_in_portuguese() -> None:
    with patch("requests.get", return_value=_catalogue_response()):
        app = _page("structural.py", LOGGED_IN)
        app.session_state["language"] = "pt"
        app.run()
    assert not app.exception
    assert any(h.value.startswith("♻️ Triagem") for h in app.header)


AREA = {
    "type": "Polygon",
    "coordinates": [
        [[-9.14, 38.72], [-9.14, 38.73], [-9.13, 38.73], [-9.13, 38.72], [-9.14, 38.72]]
    ],
}
AREA_SPECIES = {
    "total_records": 12,
    "records_excluded_by_license": 3,
    "allowed_licenses": ["CC0_1_0", "CC_BY_4_0"],
    "species": [
        {"species_key": 1, "scientific_name": "Passer domesticus", "records": 8},
        {"species_key": 2, "scientific_name": "Turdus merula", "records": 4},
    ],
    "notes": ["Nota de teste."],
}


def test_ecology_page_asks_for_a_polygon_first() -> None:
    with patch("frontend.components.map_selector.render_map_selector", return_value=None):
        app = _page("ecology.py", LOGGED_IN).run()
    assert not app.exception
    assert any("draw a polygon" in i.value for i in app.info)
    assert not any(b.label.startswith("Query") for b in app.button)


def test_ecology_page_queries_backend_with_token_and_shows_results() -> None:
    response = MagicMock(status_code=200)
    response.json.return_value = AREA_SPECIES
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response) as post,
    ):
        app = _page("ecology.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    call = post.call_args
    assert call.args[0].endswith("/ecology/area-species")
    assert call.kwargs["json"]["geojson"] == AREA
    assert call.kwargs["headers"] == {"Authorization": "Bearer token-de-teste"}
    assert [m.value for m in app.metric] == ["2", "12", "3"]
    assert any("observation effort" in c.value for c in app.caption)
    assert len(app.dataframe) == 1


def test_ecology_page_shows_backend_errors() -> None:
    response = MagicMock(status_code=401)
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response),
    ):
        app = _page("ecology.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    assert any("log in" in e.value for e in app.error)
    assert len(app.metric) == 0


def test_ecology_page_rejects_invalid_polygon() -> None:
    with patch(
        "frontend.components.map_selector.render_map_selector",
        return_value={"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [2, 2], [3, 3]]]},
    ):
        app = _page("ecology.py", LOGGED_IN).run()
    assert any("Invalid polygon" in e.value for e in app.error)
    assert not any(b.label.startswith("Query") for b in app.button)


FOREST_OVERLAP = {
    "overlap_area_km2": 0.5,
    "percentage_covered": 42.5,
    "details": {
        "features_count": 1,
        "features": [
            {
                "codigo": "X1",
                "nome": "Mata Teste",
                "tipologia": "Perímetro",
                "regime": "Parcial",
                "overlap_km2": 0.5,
            }
        ],
        "warnings": ["Aviso de teste."],
    },
}


def test_forest_page_asks_for_a_polygon_first() -> None:
    with patch("frontend.components.map_selector.render_map_selector", return_value=None):
        app = _page("forest.py", LOGGED_IN).run()
    assert not app.exception
    assert any("draw a polygon" in i.value for i in app.info)
    assert not any(b.label.startswith("Check") for b in app.button)


def test_forest_page_queries_backend_and_shows_overlap() -> None:
    response = MagicMock(status_code=200)
    response.json.return_value = FOREST_OVERLAP
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response) as post,
    ):
        app = _page("forest.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    call = post.call_args
    assert call.args[0].endswith("/forest/overlap")
    assert call.kwargs["json"] == {"geojson": AREA}
    assert call.kwargs["headers"] == {"Authorization": "Bearer token-de-teste"}
    assert [m.value for m in app.metric] == ["50.00 ha", "42.5 %", "1"]
    assert any("Aviso de teste" in c.value for c in app.caption)
    assert len(app.dataframe) == 1


def test_forest_page_without_overlap_says_so() -> None:
    empty = FOREST_OVERLAP | {
        "overlap_area_km2": 0.0,
        "percentage_covered": 0.0,
        "details": FOREST_OVERLAP["details"] | {"features_count": 0, "features": []},  # type: ignore[dict-item]
    }
    response = MagicMock(status_code=200)
    response.json.return_value = empty
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response),
    ):
        app = _page("forest.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    assert any("No forest-regime area" in i.value for i in app.info)
    assert len(app.dataframe) == 0


def test_forest_page_outside_portugal_shows_no_zero_percent() -> None:
    response = MagicMock(status_code=200)
    response.json.return_value = FOREST_OVERLAP | {"details": {"outside_coverage": True}}
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response),
    ):
        app = _page("forest.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    assert any("only covers mainland Portugal" in i.value for i in app.info)
    assert len(app.metric) == 0


def test_forest_page_shows_backend_errors() -> None:
    response = MagicMock(status_code=503)
    response.json.return_value = {"error": {"message": "DGT unavailable"}}
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response),
    ):
        app = _page("forest.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert any("DGT unavailable" in e.value for e in app.error)
    assert len(app.metric) == 0


MORPHOLOGY = {
    "analysis_area_m2": 100000.0,
    "building_count": 40,
    "density_metrics": {"building_density_per_km2": 400.0, "floor_area_ratio": 0.5},
    "height_metrics": {"average_height_m": 9.0},
    "height_percentiles": {"height_50th_percentile": 9.0},
    "occupation_metrics": {"built_up_percentage": 31.5},
    "building_type_metrics": {"residential_percentage": 50.0, "commercial_percentage": 10.0},
    "data_source_used": "OpenBuildingMap",
    "details": {
        "height_coverage_percent": 19.0,
        "attribution": "OpenBuildingMap (test)",
        "notes": ["Nota de teste"],
    },
}


def test_morphology_page_sends_a_feature_and_shows_metrics() -> None:
    response = MagicMock(status_code=200)
    response.json.return_value = MORPHOLOGY
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response) as post,
    ):
        app = _page("morphology.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    call = post.call_args
    assert call.args[0].endswith("/morphology/analyze")
    assert call.kwargs["json"]["geojson"] == {
        "type": "Feature",
        "geometry": AREA,
        "properties": {},
    }
    assert [m.value for m in app.metric] == ["40", "31.5 %", "400 /km²", "9.0 m"]
    assert any("Only 19 %" in w.value for w in app.warning)
    chart = str(app.get("vega_lite_chart")[0].proto)
    assert "other / unknown" in chart
    assert "40" in chart and "domain" in chart
    assert any("OpenBuildingMap (test)" in c.value for c in app.caption)


def test_morphology_page_uses_dbsm_by_default_and_lets_the_user_pick_obm() -> None:
    response = MagicMock(status_code=200)
    response.json.return_value = MORPHOLOGY
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response) as post,
    ):
        app = _page("morphology.py", LOGGED_IN).run()
        app.button[0].click().run()
        assert post.call_args.kwargs["json"]["data_source"] == "dbsm"
        app.radio[0].set_value("auto").run()
        assert not app.metric
        app.button[0].click().run()
    assert not app.exception
    assert post.call_args.kwargs["json"]["data_source"] == "auto"
    assert app.radio[0].options == ["DBSM (EU-27)", "OpenBuildingMap (worldwide)"]


def test_morphology_page_shows_backend_errors() -> None:
    response = MagicMock(status_code=503)
    response.json.return_value = {"error": {"message": "Building data source unavailable"}}
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response),
    ):
        app = _page("morphology.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert any("unavailable" in e.value for e in app.error)
    assert len(app.metric) == 0


def test_reports_page_sends_the_session_token() -> None:
    analysis = MagicMock(status_code=200)
    analysis.json.return_value = {
        "max_deflection": 0.04,
        "max_stress": 1e6,
        "utilization_ratio": 0.004,
        "details": {},
    }
    created = MagicMock(status_code=201)
    created.json.return_value = {"report_id": "11111111-2222-3333-4444-555555555555"}
    with patch("requests.post", side_effect=[analysis, created]) as post:
        app = _page("reports.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    report_call = post.call_args_list[1]
    assert report_call.args[0].endswith("/reports/structural")
    assert report_call.kwargs["headers"]["Authorization"] == "Bearer token-de-teste"
    assert len(report_call.kwargs["headers"]["Idempotency-Key"]) == 32
    assert "11111111" in app.session_state["last_report_id"]


def test_reports_page_sends_ecology_when_available() -> None:
    analysis = MagicMock(status_code=200)
    analysis.json.return_value = {"max_deflection": 0, "max_stress": 0, "utilization_ratio": 0}
    created = MagicMock(status_code=201)
    created.json.return_value = {"report_id": "11111111-2222-3333-4444-555555555555"}
    ecology = {"total_records": 1, "species": []}
    with patch("requests.post", side_effect=[analysis, created]) as post:
        app = _page("reports.py", LOGGED_IN)
        app.session_state["ecology_result"] = {"polygon": {}, "data": ecology}
        app.run()
        assert app.checkbox[0].value is True
        app.button[0].click().run()
    assert post.call_args_list[1].kwargs["json"]["ecology"] == ecology


def test_reports_page_without_ecology_disables_checkbox() -> None:
    app = _page("reports.py", LOGGED_IN).run()
    assert app.checkbox[0].disabled


def test_app_shows_login_when_anonymous(monkeypatch: pytest.MonkeyPatch) -> None:
    _without_supabase_config(monkeypatch)
    app = AppTest.from_file(
        str(REPO_ROOT / "frontend" / "app.py"), default_timeout=SCRIPT_TIMEOUT_S
    ).run()
    assert not app.exception
    assert app.title[0].value == "Every plot, in its context."


def test_app_shows_home_when_logged_in() -> None:
    app = AppTest.from_file(
        str(REPO_ROOT / "frontend" / "app.py"), default_timeout=SCRIPT_TIMEOUT_S
    )
    app.session_state["user"] = LOGGED_IN
    app.run()
    assert not app.exception
    assert "minutes" in app.title[0].value


def test_anonymous_user_can_navigate_between_login_and_signup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "http://fake")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "fake")
    with patch("frontend.components.supabase_client.create_client", return_value=MagicMock()):
        app = AppTest.from_file(
            str(REPO_ROOT / "frontend" / "app.py"), default_timeout=SCRIPT_TIMEOUT_S
        ).run()
        next(b for b in app.button if "Sign up" in b.label).click().run()
        assert not app.exception
        assert "Sign Up" in app.title[0].value
        next(b for b in app.button if "Login" in b.label).click().run()
        assert not app.exception
        assert app.title[0].value == "Every plot, in its context."


def test_morphology_page_shows_the_typology_and_its_reason() -> None:
    data = MORPHOLOGY | {
        "typology": {
            "type": "compact_urban_fabric",
            "label": "Compact urban fabric",
            "reasons": ["built-up share 40 % (limit 35 %)"],
            "used_height": True,
            "disclaimer": "Rule-based typology (test).",
        }
    }
    response = MagicMock(status_code=200)
    response.json.return_value = data
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=response),
    ):
        app = _page("morphology.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    assert any("Compact urban fabric" in s.value for s in app.subheader)
    assert any("built-up share 40 %" in c.value for c in app.caption)


FOOTPRINT = {
    "id": "a",
    "polygon": [[-9.14, 38.72], [-9.14, 38.7201], [-9.1399, 38.7201], [-9.14, 38.72]],
    "height_m": 12.0,
    "height_known": True,
    "height_source": "obm",
    "building_type": "residential",
    "floors": 4,
}
COMPARISON = {
    "buffer_m": 500,
    "area_building_count": 40,
    "context_building_count": 300,
    "context_area_m2": 800000.0,
    "rows": [
        {
            "metric": "average_height_m",
            "label": "Average height",
            "unit": "m",
            "area_value": 12.0,
            "context_value": 8.0,
            "difference_percent": 50.0,
        },
        {
            "metric": "floor_area_ratio",
            "label": "Floor area ratio",
            "unit": "",
            "area_value": 0.5,
            "context_value": 0.0,
            "difference_percent": None,
        },
    ],
    "notes": ["Surroundings are not the official regional average."],
}


def _mock_responses(*payloads: dict) -> list[MagicMock]:
    responses = []
    for payload in payloads:
        response = MagicMock(status_code=200)
        response.json.return_value = payload
        responses.append(response)
    return responses


def test_morphology_page_sends_include_footprints_and_draws_the_3d_view() -> None:
    data = MORPHOLOGY | {"footprints": [FOOTPRINT]}
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", return_value=_mock_responses(data)[0]) as post,
    ):
        app = _page("morphology.py", LOGGED_IN).run()
        app.button[0].click().run()
    assert not app.exception
    assert post.call_args.kwargs["json"]["include_footprints"] is True
    assert [t.label for t in app.tabs] == [
        "Metrics",
        "3D view",
        "Compare with surroundings",
        "Export (GIS)",
    ]
    assert any("LoD1" in c.value for c in app.caption)
    assert any("under 10 m" in c.value for c in app.caption)


def test_morphology_page_compares_with_the_surroundings() -> None:
    first, second = _mock_responses(MORPHOLOGY | {"footprints": []}, COMPARISON)
    with (
        patch("frontend.components.map_selector.render_map_selector", return_value=AREA),
        patch("requests.post", side_effect=[first, second]) as post,
    ):
        app = _page("morphology.py", LOGGED_IN).run()
        app.button[0].click().run()
        next(b for b in app.button if b.label == "Compare with surroundings").click().run()
    assert not app.exception
    assert post.call_args.args[0].endswith("/morphology/context")
    assert post.call_args.kwargs["json"]["buffer_m"] == 500
    assert post.call_args.kwargs["json"]["data_source"] == "dbsm"
    table = app.dataframe[-1].value
    assert list(table["Difference"]) == ["+50 %", "n/a"]
    assert any("not the official regional average" in c.value for c in app.caption)


def test_building_3d_helpers_colour_and_export() -> None:
    from frontend.components import building_3d

    assert building_3d.height_color(5.0)[:3] == [66, 133, 244]
    assert building_3d.height_color(500.0)[:3] == [217, 48, 38]
    unknown = FOOTPRINT | {"height_known": False, "height_m": 3.0}
    rows = building_3d.layer_rows([FOOTPRINT, unknown], "Height source")
    assert rows[0]["fill_color"] != rows[1]["fill_color"]
    assert "unknown" in rows[1]["info"]
    geojson = building_3d.footprints_geojson([FOOTPRINT, unknown])
    assert '"height_m": null' in geojson and '"height_m": 12.0' in geojson
    assert '"attribution"' not in geojson
    attributed = building_3d.footprints_geojson([FOOTPRINT], "OBM + GBA (CC BY-NC 4.0)")
    assert '"attribution": "OBM + GBA (CC BY-NC 4.0)"' in attributed
    mock = building_3d.layer_rows([FOOTPRINT | {"height_source": "mock"}], "Height source")
    assert mock[0]["fill_color"][:3] == [171, 71, 188]
    state = building_3d.view_state([FOOTPRINT], 55, -25)
    assert abs(state.latitude - 38.72) < 0.01
    assert building_3d.MIN_ZOOM <= state.zoom <= building_3d.MAX_ZOOM
    assert building_3d.view_state([], 0, 0).zoom > 0
    assert len(building_3d.legend_lines("Building type")) == 4


SUGGEST = {
    "category": "structural",
    "basis": "per_m3",
    "carbon_metric": "fossil",
    "sort": "carbon",
    "results": [
        {
            "id": "timber-glulam",
            "name": "Glulam",
            "category": "structural",
            "unit": "kg CO2e per m3",
            "gwp": 120.0,
            "density_kg_m3": 470.0,
            "user_cost": None,
            "dataset": {},
            "notes": [],
        },
        {
            "id": "concrete-c30-37",
            "name": "Concrete C30/37",
            "category": "structural",
            "unit": "kg CO2e per m3",
            "gwp": 280.0,
            "density_kg_m3": 2400.0,
            "user_cost": None,
            "dataset": {},
            "notes": [],
        },
    ],
    "unavailable_on_basis": ["steel-hea"],
    "notes": ["A1-A3 only (test)."],
    "source": {"name": "ÖKOBAUDAT (test)"},
}


def _get_response(payload: dict) -> MagicMock:
    response = MagicMock(status_code=200)
    response.json.return_value = payload
    return response


def test_materials_page_lists_materials_and_sends_costs() -> None:
    with patch("requests.get", return_value=_get_response(SUGGEST)) as get:
        app = _page("materials.py", LOGGED_IN).run()
        assert not app.exception
        assert get.call_args.args[0].endswith("/materials/suggest")
        assert get.call_args.kwargs["params"]["category"] == "structural"
        assert "cost" not in get.call_args.kwargs["params"]
        assert list(app.dataframe[0].value["Material"]) == ["Glulam", "Concrete C30/37"]
        assert any("steel-hea" in c.value for c in app.caption)
        app.text_area[0].set_value("timber-glulam: 900").run()
    assert get.call_args.kwargs["params"]["cost"] == ["timber-glulam:900.0"]
    assert not app.exception


def test_materials_page_rejects_a_malformed_cost_without_calling_the_backend() -> None:
    with patch("requests.get", return_value=_get_response(SUGGEST)) as get:
        app = _page("materials.py", LOGGED_IN).run()
        get.reset_mock()
        app.text_area[0].set_value("sem-valor").run()
    assert any("Invalid cost line" in e.value for e in app.error)
    get.assert_not_called()


def test_materials_page_shows_backend_errors() -> None:
    response = MagicMock(status_code=503)
    response.json.return_value = {"error": {"message": "catalogue offline"}}
    with patch("requests.get", return_value=response):
        app = _page("materials.py", LOGGED_IN).run()
    assert any("catalogue offline" in e.value for e in app.error)


IFC_RESULT = {
    "schema_name": "IFC4",
    "project_name": "Casa",
    "elements_total": 3,
    "total_volume_m3": 50.0,
    "by_class": [
        {
            "ifc_class": "IfcWall",
            "count": 2,
            "volume_m3": 30.0,
            "area_m2": 100.0,
            "length_m": 20.0,
            "volume_declared_count": 2,
            "volume_computed_count": 0,
            "without_volume_count": 0,
            "in_total": True,
        },
        {
            "ifc_class": "IfcBuildingElementProxy",
            "count": 1,
            "volume_m3": 9.0,
            "area_m2": 0.0,
            "length_m": 0.0,
            "volume_declared_count": 1,
            "volume_computed_count": 0,
            "without_volume_count": 0,
            "in_total": False,
        },
    ],
    "by_material": [
        {"material": "Concrete", "composite": False, "count": 2, "volume_m3": 30.0},
        {"material": "Timber", "composite": False, "count": 1, "volume_m3": 20.0},
    ],
    "warnings": ["1 element without volume"],
    "notes": ["Nota IFC"],
}


def _bim_app() -> AppTest:
    app = _page("bim.py", LOGGED_IN).run()
    app.file_uploader[0].upload("casa.ifc", b"ISO-10303-21;", "application/octet-stream")
    return app.run()


def test_bim_page_extracts_quantities_and_estimates_carbon() -> None:
    post = _get_response(IFC_RESULT)
    with (
        patch("requests.post", return_value=post) as sent,
        patch("requests.get", return_value=_get_response(SUGGEST)),
    ):
        app = _bim_app()
        app.button[0].click().run()
        assert not app.exception
        assert sent.call_args.args[0].endswith("/bim/quantities")
        assert sent.call_args.kwargs["params"] == {"include_proxies": "false"}
        assert sent.call_args.kwargs["headers"]["Content-Type"] == "application/octet-stream"
        assert sent.call_args.kwargs["data"] == b"ISO-10303-21;"
        assert [m.value for m in app.metric][:2] == ["3", "50.0 m³"]
        assert any("1 element without volume" in w.value for w in app.warning)
        classes = app.dataframe[0].value
        assert "IfcBuildingElementProxy (not in total)" in classes.index
        next(s for s in app.selectbox if s.label.startswith("Concrete")).select(
            "Concrete C30/37 (concrete-c30-37)"
        ).run()
    assert not app.exception
    assert app.metric[-1].value == "8.4 t CO₂e"
    assert any("20.0 m³ have no material assigned" in w.value for w in app.warning)


def test_bim_page_shows_backend_errors() -> None:
    response = MagicMock(status_code=422)
    response.json.return_value = {"error": {"message": "not a valid IFC"}}
    with patch("requests.post", return_value=response):
        app = _bim_app()
        app.button[0].click().run()
    assert any("not a valid IFC" in e.value for e in app.error)


def test_bim_page_without_upload_shows_no_button() -> None:
    app = _page("bim.py", LOGGED_IN).run()
    assert not app.exception
    assert all(b.label != "Extract quantities" for b in app.button)


def test_bim_carbon_estimate_math_and_unassigned() -> None:
    from frontend.components import bim_carbon

    catalogue = [{"id": "c", "name": "Concrete", "gwp": 250.0}]
    rows, total, unassigned = bim_carbon.estimate(
        IFC_RESULT["by_material"], ["Concrete (c)", bim_carbon.NOT_ASSIGNED], catalogue
    )
    assert total == 7500.0 and unassigned == 20.0
    assert rows[0]["Carbon A1-A3 (kg CO₂e)"] == 7500.0
    assert rows[1]["IFC material"] == "Timber" and rows[1]["Carbon A1-A3 (kg CO₂e)"] is None


def test_csv_export_neutralises_spreadsheet_formulas() -> None:
    import pandas as pd

    from frontend.components.csv_export import to_safe_csv

    table = pd.DataFrame(
        {"name": ['=HYPERLINK("x")', "+1", "-2", "@a", "ok"], "n": [1, 2, 3, 4, 5]}
    )
    lines = to_safe_csv(table).splitlines()[1:]
    assert all(
        line.startswith("'") or line.startswith("\"'") or line.startswith("ok") for line in lines
    )
    assert to_safe_csv(pd.DataFrame({"=x": [1]})).startswith("'=x")
    indexed = pd.DataFrame({"n": [1]}, index=pd.Index(["=A1"], name="IFC class"))
    assert "'=A1" in to_safe_csv(indexed, index=True)


def test_bim_page_ignores_a_stale_result_when_the_file_or_option_changes() -> None:
    post = _get_response(IFC_RESULT)
    with (
        patch("requests.post", return_value=post),
        patch("requests.get", return_value=_get_response(SUGGEST)),
    ):
        app = _bim_app()
        app.button[0].click().run()
        assert len(app.metric) > 0
        app.checkbox[0].check().run()
        assert len(app.metric) == 0
        app.checkbox[0].uncheck().run()
        assert len(app.metric) > 0
        app.file_uploader[0].upload("casa.ifc", b"OTHER BYTES", "application/octet-stream").run()
        assert len(app.metric) == 0


def test_bim_page_survives_duplicate_material_labels_and_empty_models() -> None:
    twin = IFC_RESULT | {
        "by_material": [
            {"material": "Concrete", "composite": False, "count": 1, "volume_m3": 10.0},
            {"material": "Concrete", "composite": True, "count": 1, "volume_m3": 5.0},
        ]
    }
    empty = IFC_RESULT | {"by_class": [], "by_material": [], "elements_total": 0}
    for payload, expect_info in ((twin, False), (empty, True)):
        with (
            patch("requests.post", return_value=_get_response(payload)),
            patch("requests.get", return_value=_get_response(SUGGEST)),
        ):
            app = _bim_app()
            app.button[0].click().run()
        assert not app.exception
        assert any("no building elements" in i.value for i in app.info) is expect_info


def test_bim_page_warns_about_elements_without_volume_and_lists_unassigned_rows() -> None:
    data = IFC_RESULT | {
        "by_class": [IFC_RESULT["by_class"][0] | {"without_volume_count": 2}],
    }
    with (
        patch("requests.post", return_value=_get_response(data)),
        patch("requests.get", return_value=_get_response(SUGGEST)),
    ):
        app = _bim_app()
        app.button[0].click().run()
        next(s for s in app.selectbox if s.label.startswith("Concrete")).select(
            "Concrete C30/37 (concrete-c30-37)"
        ).run()
    assert any("2 elements have no usable volume" in w.value for w in app.warning)
    assert list(app.dataframe[-1].value["IFC material"]) == ["Concrete", "Timber"]


def test_bim_page_refuses_files_over_the_limit() -> None:
    app = _page("bim.py", LOGGED_IN).run()
    big = b"x" * (26 * 1024 * 1024)
    app.file_uploader[0].upload("big.ifc", big, "application/octet-stream")
    with patch("requests.post") as post:
        app.run()
    assert any("larger than 25 MB" in e.value for e in app.error)
    assert all(b.label != "Extract quantities" for b in app.button)
    post.assert_not_called()


def test_materials_page_rejects_non_finite_costs() -> None:
    with patch("requests.get", return_value=_get_response(SUGGEST)):
        app = _page("materials.py", LOGGED_IN).run()
        for text in ("a: nan", "a: inf"):
            app.text_area[0].set_value(text).run()
            assert any("Invalid cost line" in e.value for e in app.error)


def test_backend_client_reports_network_errors_timeouts_and_bad_json() -> None:
    import requests

    from frontend.components import backend_client
    from frontend.components.i18n import t

    with patch("requests.get", side_effect=requests.ConnectionError):
        assert backend_client.get_json("/x") == (None, t(backend_client.UNREACHABLE))
    with patch("requests.post", side_effect=requests.ConnectionError):
        assert backend_client.post_bytes("/x", b"") == (None, t(backend_client.UNREACHABLE))
    with patch("requests.post", side_effect=requests.Timeout):
        assert backend_client.post_bytes("/x", b"") == (None, t(backend_client.TIMED_OUT))
    broken = MagicMock(status_code=200)
    broken.json.side_effect = ValueError("not json")
    with patch("requests.get", return_value=broken):
        assert backend_client.get_json("/x") == (None, t(backend_client.INVALID_RESPONSE))


REPORT_LIST = {
    "items": [
        {"report_id": "aaaaaaaa-0000-0000-0000-000000000001", "created_at": "2026-12-15T10:20:00Z"},
        {"report_id": "bbbbbbbb-0000-0000-0000-000000000002", "created_at": "2026-12-14T09:00:00Z"},
    ],
    "limit": 50,
    "offset": 0,
}


def test_reports_page_lists_reports_saved_in_earlier_sessions() -> None:
    pdf = MagicMock(status_code=200, content=b"%PDF")
    with patch("requests.get", side_effect=[_get_response(REPORT_LIST), pdf]) as get:
        app = _page("reports.py", LOGGED_IN).run()
        assert not app.exception
        assert get.call_args_list[0].args[0].endswith("/reports")
        assert get.call_args_list[0].kwargs["params"] == {"limit": 50}
        assert "2026-12-15 10:20" in app.selectbox[0].options[0]
        next(b for b in app.button if b.label == "Download Report").click().run()
    assert get.call_args_list[1].args[0].endswith("/reports/aaaaaaaa-0000-0000-0000-000000000001")


def test_reports_page_shows_list_errors_and_empty_lists() -> None:
    failing = MagicMock(status_code=503)
    failing.json.return_value = {"error": {"message": "storage offline"}}
    with patch("requests.get", return_value=failing):
        app = _page("reports.py", LOGGED_IN).run()
    assert any("storage offline" in e.value for e in app.error)
    empty = {"items": [], "limit": 50, "offset": 0}
    with patch("requests.get", return_value=_get_response(empty)):
        app = _page("reports.py", LOGGED_IN).run()
    assert any("No reports saved yet" in i.value for i in app.info)


def test_reports_page_reuses_the_idempotency_key_after_a_timeout() -> None:
    import requests as http

    analysis = MagicMock(status_code=200)
    analysis.json.return_value = {"max_deflection": 0, "max_stress": 0, "utilization_ratio": 0}
    created = MagicMock(status_code=201)
    created.json.return_value = {"report_id": "11111111-2222-3333-4444-555555555555"}
    empty = _get_response({"items": [], "limit": 50, "offset": 0})
    with (
        patch("requests.get", return_value=empty),
        patch("requests.post", side_effect=[analysis, http.Timeout(), analysis, created]) as post,
    ):
        app = _page("reports.py", LOGGED_IN).run()
        app.button[0].click().run()
        assert any("same report and not a copy" in e.value for e in app.error)
        app.button[0].click().run()
    keys = [c.kwargs["headers"]["Idempotency-Key"] for c in post.call_args_list[1::2]]
    assert keys[0] == keys[1]
    assert app.session_state["pending_report_keys"] == {}


def test_home_page_links_every_analysis_area() -> None:
    app = _page("home.py", LOGGED_IN).run()
    assert not app.exception
    assert any("Urban planning" in m.value for m in app.markdown)
    assert any(b.label == "Start an analysis" for b in app.button)


def test_skyline_illustration_is_deterministic() -> None:
    from frontend.components.constellation import PARTICLES, skyline_svg

    svg = skyline_svg()
    skyline_svg.cache_clear()
    assert svg == skyline_svg()
    assert svg.count("<polygon") == PARTICLES
