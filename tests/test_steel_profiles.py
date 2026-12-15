"""Testes do catálogo de perfis IPE/HEA/HEB contra valores tabelados (T1.6c)."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.main import app
from backend.app.services.steel_profiles import get_profile, profile_names
from backend.app.services.structural_models import BeamRequest
from backend.app.services.structural_service import StructuralService

CM2_TO_M2 = 1e-4
CM4_TO_M4 = 1e-8
TABLE_TOLERANCE = 0.01
# Valores tabelados de catálogo (A em cm², Iy em cm⁴), arredondados como publicados.
PUBLISHED = {
    "IPE": {
        80: (7.64, 80.1), 100: (10.3, 171), 120: (13.2, 318), 140: (16.4, 541),
        160: (20.1, 869), 180: (23.9, 1317), 200: (28.5, 1943), 220: (33.4, 2772),
        240: (39.1, 3892), 270: (45.9, 5790), 300: (53.8, 8356), 330: (62.6, 11770),
        360: (72.7, 16270), 400: (84.5, 23130), 450: (98.8, 33740), 500: (116, 48200),
        550: (134, 67120), 600: (156, 92080),
    },
    "HEA": {
        100: (21.2, 349), 120: (25.3, 606), 140: (31.4, 1033), 160: (38.8, 1673),
        180: (45.3, 2510), 200: (53.8, 3692), 220: (64.3, 5410), 240: (76.8, 7763),
        260: (86.8, 10450), 280: (97.3, 13670), 300: (112.5, 18260), 320: (124.4, 22930),
        340: (133.5, 27690), 360: (142.8, 33090), 400: (159.0, 45070), 450: (178.0, 63720),
        500: (197.5, 86970),
    },
    "HEB": {
        100: (26.0, 450), 120: (34.0, 864), 140: (43.0, 1509), 160: (54.3, 2492),
        180: (65.3, 3831), 200: (78.1, 5696), 220: (91.0, 8091), 240: (106.0, 11260),
        260: (118.4, 14920), 280: (131.4, 19270), 300: (149.1, 25170), 320: (161.3, 30820),
        340: (170.9, 36660), 360: (180.6, 43190), 400: (197.8, 57680), 450: (218.0, 79890),
        500: (238.6, 107200),
    },
}  # fmt: skip
PUBLISHED_SHEAR_AREA_CM2 = {"IPE 100": 5.08, "IPE 300": 25.68, "HEA 300": 37.28, "HEB 500": 89.82}
CASES = [(f, s, a, i) for f, rows in PUBLISHED.items() for s, (a, i) in rows.items()]


@pytest.mark.parametrize(("family", "size", "area_cm2", "inertia_cm4"), CASES)
def test_properties_match_published_tables(
    family: str, size: int, area_cm2: float, inertia_cm4: float
) -> None:
    profile = get_profile(f"{family} {size}")
    assert profile.area_m2 == pytest.approx(area_cm2 * CM2_TO_M2, rel=TABLE_TOLERANCE)
    assert profile.moment_of_inertia_m4 == pytest.approx(
        inertia_cm4 * CM4_TO_M4, rel=TABLE_TOLERANCE
    )


@pytest.mark.parametrize(("name", "shear_cm2"), PUBLISHED_SHEAR_AREA_CM2.items())
def test_shear_area_matches_published_avz(name: str, shear_cm2: float) -> None:
    assert get_profile(name).shear_area_m2 == pytest.approx(shear_cm2 * CM2_TO_M2, rel=1e-3)


def test_catalogue_lists_every_profile() -> None:
    names = profile_names()
    assert len(names) == len(CASES)
    assert names[0] == "IPE 80"
    assert "HEB 500" in names


@pytest.mark.parametrize("name", ["ipe300", " IPE  300 ", "Ipe 300"])
def test_names_are_case_and_space_insensitive(name: str) -> None:
    assert get_profile(name).name == "IPE 300"
    assert get_profile(name).height_m == pytest.approx(0.3)


@pytest.mark.parametrize("name", ["IPE 310", "UPN 200", "HEM 300", "", "IPE"])
def test_unknown_profile_is_rejected(name: str) -> None:
    with pytest.raises(ValueError, match="Unknown steel profile"):
        get_profile(name)


def _request(**section: object) -> dict[str, object]:
    return {
        "length": 6.0,
        "youngs_modulus": 210e9,
        "density": 7850,
        "yield_stress": 355e6,
        "uniform_load": 10_000,
        "supports": [{"position": 0, "type": "pin"}, {"position": 6.0, "type": "roller"}],
        **section,
    }


def test_profile_gives_the_same_result_as_explicit_section() -> None:
    ipe = get_profile("IPE 300")
    section = {
        "area": ipe.area_m2,
        "moment_of_inertia": ipe.moment_of_inertia_m4,
        "height": ipe.height_m,
        "shear_area": ipe.shear_area_m2,
    }
    service = StructuralService()
    by_name = service._analyze(BeamRequest.model_validate(_request(profile="ipe 300")))
    by_props = service._analyze(BeamRequest.model_validate(_request(section=section)))
    assert by_name.max_deflection == pytest.approx(by_props.max_deflection)
    assert by_name.max_stress == pytest.approx(by_props.max_stress)
    assert by_name.details["profile"] == "IPE 300"
    assert by_props.details["profile"] is None


def test_profile_request_survives_a_round_trip() -> None:
    request = BeamRequest.model_validate(_request(profile="HEB 200"))
    again = BeamRequest.model_validate(request.model_dump())
    assert again.inertia == pytest.approx(request.inertia)


@pytest.mark.parametrize(
    "extra",
    [
        {"profile": "IPE 300", "width": 0.1, "height": 0.3},
        {"profile": "IPE 300", "section": {"area": 1e-3, "moment_of_inertia": 1e-5, "height": 0.2}},
        {},
    ],
)
def test_exactly_one_section_definition_is_required(extra: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="exactly one of"):
        BeamRequest.model_validate(_request(**extra))


def test_unknown_profile_is_a_validation_error() -> None:
    with pytest.raises(ValidationError, match="Unknown steel profile"):
        BeamRequest.model_validate(_request(profile="IPE 999"))


AuthHeaders = Callable[[str], dict[str, str]]


def test_profiles_endpoint_lists_the_catalogue(auth_headers: AuthHeaders) -> None:
    response = TestClient(app).get("/structural/profiles", headers=auth_headers("user-1"))
    assert response.status_code == 200
    body = response.json()["profiles"]
    assert len(body) == len(CASES)
    ipe300 = next(p for p in body if p["name"] == "IPE 300")
    assert ipe300["moment_of_inertia_m4"] == pytest.approx(8356 * CM4_TO_M4, rel=TABLE_TOLERANCE)


def test_beam_endpoint_accepts_a_profile(auth_headers: AuthHeaders) -> None:
    response = TestClient(app).post(
        "/structural/beam", json=_request(profile="HEA 200"), headers=auth_headers("user-1")
    )
    assert response.status_code == 200
    assert response.json()["details"]["profile"] == "HEA 200"
