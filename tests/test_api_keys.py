"""Testes das chaves de API para clientes (T3.3)."""

from collections.abc import Callable, Iterator
from typing import Annotated, Any
from unittest.mock import MagicMock, patch

import jwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from backend.app.api import api_keys as api_keys_routes
from backend.app.auth import require_session_token
from backend.app.main import app
from backend.app.services import api_keys
from backend.app.services.api_keys import (
    MAX_ACTIVE_KEYS,
    ApiKeysRepository,
    hash_key,
    new_key,
    owner_of,
)
from tests.fixtures.fake_postgrest import TABLES, FakeClient
from tests.test_frontend_pages import LOGGED_IN, _page

AuthHeaders = Callable[[str], dict[str, str]]
ME = "11111111-1111-1111-1111-111111111111"


@pytest.fixture(autouse=True)
def fake_supabase(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    TABLES.clear()
    TABLES.update({"api_keys": [], "projects": [], "analysis_areas": []})
    api_keys.clear_lookup_cache()
    monkeypatch.setattr(api_keys, "service_client", lambda: FakeClient(None))

    def repository(
        token: Annotated[str, Depends(require_session_token)],
    ) -> ApiKeysRepository:
        user = jwt.decode(token, options={"verify_signature": False})["sub"]
        return ApiKeysRepository(token, client=FakeClient(user))  # type: ignore[arg-type]

    monkeypatch.setitem(app.dependency_overrides, api_keys_routes.get_repository, repository)
    yield
    api_keys.clear_lookup_cache()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _create(client: TestClient, headers: dict[str, str], name: str = "CI") -> dict[str, Any]:
    response = client.post("/api-keys", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_key_format_and_hash() -> None:
    key = new_key()
    assert api_keys.KEY_PATTERN.fullmatch(key)
    assert len(hash_key(key)) == 64
    assert new_key() != key


def test_create_shows_the_key_once_and_stores_only_the_hash(
    client: TestClient, auth_headers: AuthHeaders
) -> None:
    created = _create(client, auth_headers(ME))
    key = created["key"]
    assert created["prefix"] == key[:12]
    stored = TABLES["api_keys"][0]
    assert stored["key_hash"] == hash_key(key)
    assert key not in str(stored)
    listed = client.get("/api-keys", headers=auth_headers(ME)).json()["items"]
    assert [k["name"] for k in listed] == ["CI"]
    assert "key" not in listed[0]


def test_api_key_authenticates_requests(client: TestClient, auth_headers: AuthHeaders) -> None:
    key = _create(client, auth_headers(ME))["key"]
    response = client.get("/protected", headers={"X-API-Key": key})
    assert response.status_code == 200
    assert response.json()["user_id"] == ME
    assert client.get("/structural/profiles", headers={"X-API-Key": key}).status_code == 200


@pytest.mark.parametrize("key", ["cpg_wrong", "cpg_" + "a" * 43, ""])
def test_unknown_keys_are_rejected(client: TestClient, key: str) -> None:
    response = client.get("/structural/profiles", headers={"X-API-Key": key})
    assert response.status_code == 401


def test_revoked_key_stops_working(client: TestClient, auth_headers: AuthHeaders) -> None:
    created = _create(client, auth_headers(ME))
    headers = {"X-API-Key": created["key"]}
    assert client.get("/protected", headers=headers).status_code == 200
    revoked = client.delete(f"/api-keys/{created['id']}", headers=auth_headers(ME))
    assert revoked.status_code == 204
    assert client.get("/protected", headers=headers).status_code == 401
    again = client.delete(f"/api-keys/{created['id']}", headers=auth_headers(ME))
    assert again.status_code == 404


def test_keys_are_private(client: TestClient, auth_headers: AuthHeaders) -> None:
    created = _create(client, auth_headers(ME))
    other = auth_headers("22222222-2222-2222-2222-222222222222")
    assert client.get("/api-keys", headers=other).json()["items"] == []
    assert client.delete(f"/api-keys/{created['id']}", headers=other).status_code == 404


def test_active_keys_are_limited(client: TestClient, auth_headers: AuthHeaders) -> None:
    for number in range(MAX_ACTIVE_KEYS):
        _create(client, auth_headers(ME), f"key {number}")
    response = client.post("/api-keys", json={"name": "one more"}, headers=auth_headers(ME))
    assert response.status_code == 409


def test_session_only_routes_refuse_api_keys(
    client: TestClient, auth_headers: AuthHeaders, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = _create(client, auth_headers(ME))["key"]
    monkeypatch.delitem(app.dependency_overrides, api_keys_routes.get_repository)
    for path in ("/api-keys", "/projects"):
        response = client.get(path, headers={"X-API-Key": key})
        assert response.status_code == 401, path
        assert "login session" in response.json()["error"]["message"]


def test_lookup_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    key = new_key()
    TABLES["api_keys"].append(
        {"id": "k1", "user_id": ME, "key_hash": hash_key(key), "revoked_at": None}
    )
    calls = []
    real = FakeClient(None)

    class Counting(FakeClient):
        def from_(self, table: str) -> Any:
            calls.append(table)
            return real.from_(table)

    assert owner_of(key, client=Counting(None)) == {"user_id": ME, "key_id": "k1"}  # type: ignore[arg-type]
    assert owner_of(key, client=Counting(None)) == {"user_id": ME, "key_id": "k1"}  # type: ignore[arg-type]
    assert calls == ["api_keys"]


def test_jwt_wins_when_both_are_sent(client: TestClient, auth_headers: AuthHeaders) -> None:
    key = _create(client, auth_headers(ME))["key"]
    other = "33333333-3333-3333-3333-333333333333"
    response = client.get("/protected", headers=auth_headers(other) | {"X-API-Key": key})
    assert response.json()["user_id"] == other


def _page_response(payload: dict[str, Any] | None, code: int = 200) -> Any:
    response = MagicMock(status_code=code)
    response.json.return_value = payload
    return response


KEY_ROW = {
    "id": "k1",
    "name": "QGIS",
    "prefix": "cpg_abcdefgh",
    "created_at": "2026-12-15T10:00:00Z",
    "revoked_at": None,
}


def test_page_creates_a_key_and_shows_it_once() -> None:
    created = KEY_ROW | {"key": "cpg_" + "x" * 43}
    with (
        patch("requests.get", return_value=_page_response({"items": [KEY_ROW]})),
        patch("requests.post", return_value=_page_response(created, 201)) as post,
    ):
        page = _page("api_keys.py", LOGGED_IN).run()
        assert any("QGIS" in m.value for m in page.markdown)
        page.text_input[0].set_value("Script")
        next(b for b in page.button if b.label == "Create key").click().run()
        assert post.call_args.kwargs["json"] == {"name": "Script"}
        assert any(created["key"] in c.value for c in page.code)
        page.run()
    assert not any(created["key"] in c.value for c in page.code)


def test_page_revokes_a_key() -> None:
    with (
        patch("requests.get", return_value=_page_response({"items": [KEY_ROW]})),
        patch("requests.delete", return_value=_page_response(None, 204)) as delete,
    ):
        page = _page("api_keys.py", LOGGED_IN).run()
        next(b for b in page.button if b.label == "Revoke").click().run()
    assert delete.call_args.args[0].endswith("/api-keys/k1")
