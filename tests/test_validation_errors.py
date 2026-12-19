"""Erros levantados nos validadores dos modelos dão 422, não 500."""

import logging
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

BEAM = {
    "length": 6.0,
    "youngs_modulus": 210e9,
    "density": 7850,
    "yield_stress": 355e6,
    "supports": [{"position": 0, "type": "pin"}, {"position": 6.0, "type": "roller"}],
}


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({"profile": "IPE 999"}, "Unknown steel profile"),
        ({}, "exactly one of"),
    ],
)
def test_model_validator_errors_are_422(
    auth_headers: Callable[[str], dict[str, str]],
    caplog: pytest.LogCaptureFixture,
    extra: dict[str, str],
    message: str,
) -> None:
    response = TestClient(app).post(
        "/structural/beam", json=BEAM | extra, headers=auth_headers("user-1")
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert message in error["details"][0]["msg"]
    assert message in error["details"][0]["ctx"]["error"]
    assert "210000000000" not in caplog.text


def test_client_errors_are_warnings_not_errors(caplog: pytest.LogCaptureFixture) -> None:
    client = TestClient(app)
    with caplog.at_level(logging.WARNING, logger="backend.app.main"):
        assert client.post("/").status_code == 405
    records = [r for r in caplog.records if "HTTP 405" in r.getMessage()]
    assert records and all(r.levelno == logging.WARNING for r in records)


def test_root_and_health_answer_head() -> None:
    client = TestClient(app)
    assert client.head("/").status_code == 200
    assert client.head("/health").status_code == 200
