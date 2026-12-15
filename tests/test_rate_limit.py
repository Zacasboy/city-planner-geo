"""Testes do limite de pedidos por utilizador (passo 6)."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.config import Settings, settings
from backend.app.main import app

AuthHeaders = Callable[[str], dict[str, str]]
CHEAP = "/structural/profiles"
HEAVY = "/ecology/cache/stats"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def small_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT", "3/minute")
    monkeypatch.setattr(settings, "RATE_LIMIT_HEAVY", "2/minute")


@pytest.mark.usefixtures("small_limits")
def test_default_limit_returns_429_with_retry_after(
    client: TestClient, auth_headers: AuthHeaders
) -> None:
    codes = [client.get(CHEAP, headers=auth_headers("user-1")).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    blocked = client.get(CHEAP, headers=auth_headers("user-1"))
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60
    assert blocked.headers["X-Request-ID"]
    error = blocked.json()["error"]
    assert error["code"] == 429
    assert "3 per 1 minute" in error["message"]


@pytest.mark.usefixtures("small_limits")
def test_limits_are_per_user(client: TestClient, auth_headers: AuthHeaders) -> None:
    for _ in range(3):
        client.get(CHEAP, headers=auth_headers("user-1"))
    assert client.get(CHEAP, headers=auth_headers("user-1")).status_code == 429
    assert client.get(CHEAP, headers=auth_headers("user-2")).status_code == 200


def test_heavy_routes_have_a_lower_limit(
    client: TestClient, auth_headers: AuthHeaders, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_HEAVY", "2/minute")
    codes = [client.get(HEAVY, headers=auth_headers("user-1")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert "2 per 1 minute" in client.get(HEAVY, headers=auth_headers("user-1")).text


@pytest.mark.usefixtures("small_limits")
def test_unauthenticated_requests_get_401_not_429(client: TestClient) -> None:
    codes = {client.get(CHEAP).status_code for _ in range(5)}
    assert codes == {401}


@pytest.mark.usefixtures("small_limits")
def test_limit_can_be_turned_off(
    client: TestClient, auth_headers: AuthHeaders, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    codes = {client.get(CHEAP, headers=auth_headers("user-1")).status_code for _ in range(6)}
    assert codes == {200}


@pytest.mark.parametrize("spec", ["many", "10 per fortnight"])
def test_invalid_limit_fails_at_startup(spec: str) -> None:
    with pytest.raises(ValidationError):
        Settings(RATE_LIMIT_DEFAULT=spec)  # type: ignore[call-arg]


def test_openapi_documents_429() -> None:
    responses = app.openapi()["paths"][CHEAP]["get"]["responses"]
    assert "429" in responses
