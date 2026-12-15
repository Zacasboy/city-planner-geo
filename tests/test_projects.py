"""Testes dos projetos e áreas guardadas (passo 9).

O PostgREST é substituído por uma tabela em memória que imita os filtros usados e a RLS
(cada token só vê as linhas do seu utilizador).
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Annotated, Any

import jwt
import pytest
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError
from shapely import wkb
from shapely.geometry import shape

from backend.app.api import projects as projects_api
from backend.app.auth import security
from backend.app.main import app
from backend.app.services.projects_repository import (
    ProjectsRepository,
    area_to_ewkt,
    geometry_to_geojson,
)
from tests.test_geo_area import BOWTIE
from tests.test_geo_area import EXAMPLE_AREA as AREA

AuthHeaders = Callable[[str], dict[str, str]]
TABLES: dict[str, list[dict[str, Any]]] = {}


class FakeQuery:
    """Imita a cadeia `from_().select().eq().is_().order().range().execute()`."""

    def __init__(self, table: str, user: str) -> None:
        self.table, self.user = table, user
        self.filters: list[Callable[[dict[str, Any]], bool]] = []
        self.action: tuple[str, Any] = ("select", None)
        self.window: tuple[int, int] | None = None
        self.sort: tuple[str, bool] | None = None

    def select(self, _columns: str) -> "FakeQuery":
        return self

    def insert(self, row: dict[str, Any]) -> "FakeQuery":
        self.action = ("insert", row)
        return self

    def update(self, changes: dict[str, Any]) -> "FakeQuery":
        self.action = ("update", changes)
        return self

    def eq(self, column: str, value: str) -> "FakeQuery":
        self.filters.append(lambda row: str(row.get(column)) == value)
        return self

    def is_(self, column: str, _null: str) -> "FakeQuery":
        self.filters.append(lambda row: row.get(column) is None)
        return self

    def order(self, column: str, desc: bool) -> "FakeQuery":
        self.sort = (column, desc)
        return self

    def range(self, start: int, end: int) -> "FakeQuery":
        self.window = (start, end)
        return self

    def _visible(self) -> list[dict[str, Any]]:
        rows = [r for r in TABLES.setdefault(self.table, []) if self._owned(r)]
        return [r for r in rows if all(f(r) for f in self.filters)]

    def _owned(self, row: dict[str, Any]) -> bool:
        if self.table == "projects":
            return bool(row["user_id"] == self.user)
        owner = next(p for p in TABLES["projects"] if str(p["id"]) == str(row["project_id"]))
        return bool(owner["user_id"] == self.user)

    def execute(self) -> SimpleNamespace:
        kind, payload = self.action
        now = datetime.now(UTC).isoformat()
        if kind == "insert":
            row = {
                "id": str(uuid.uuid4()),
                "created_at": now,
                "updated_at": now,
                "deleted_at": None,
            }
            row |= payload | ({"user_id": self.user} if self.table == "projects" else {})
            if self.table == "analysis_areas" and not self._owned(row):
                raise APIError({"code": "42501", "message": "RLS"})
            if "geom" in row:
                row["geom"] = wkb.dumps(shape_from_ewkt(row["geom"]), hex=True, srid=4326)
            TABLES[self.table].append(row)
            return SimpleNamespace(data=[row])
        rows = self._visible()
        if kind == "update":
            for row in rows:
                row.update(payload | {"updated_at": now})
            return SimpleNamespace(data=rows)
        if self.sort:
            rows = sorted(rows, key=lambda r: r[self.sort[0]], reverse=self.sort[1])
        start, end = self.window or (0, len(rows))
        return SimpleNamespace(data=rows[start : end + 1])


def shape_from_ewkt(ewkt: str) -> Any:
    from shapely import wkt

    return wkt.loads(ewkt.split(";", 1)[1])


class FakeClient:
    def __init__(self, user: str) -> None:
        self.user = user

    def from_(self, table: str) -> FakeQuery:
        return FakeQuery(table, self.user)


@pytest.fixture(autouse=True)
def fake_supabase(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    TABLES.clear()
    TABLES.update({"projects": [], "analysis_areas": []})

    def repository(
        credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    ) -> ProjectsRepository:
        claims = jwt.decode(credentials.credentials, options={"verify_signature": False})
        user = claims["sub"]
        return ProjectsRepository("token", client=FakeClient(user))  # type: ignore[arg-type]

    monkeypatch.setitem(app.dependency_overrides, projects_api.get_repository, repository)
    yield


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _create(client: TestClient, headers: dict[str, str], name: str = "Lote A") -> dict[str, Any]:
    response = client.post("/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


def test_create_and_list_projects(client: TestClient, auth_headers: AuthHeaders) -> None:
    _create(client, auth_headers("user-1"), "Primeiro")
    _create(client, auth_headers("user-1"), "Segundo")
    listed = client.get("/projects?limit=1", headers=auth_headers("user-1")).json()
    assert [p["name"] for p in listed["items"]] == ["Segundo"]
    assert listed["limit"] == 1


def test_projects_are_private(client: TestClient, auth_headers: AuthHeaders) -> None:
    project = _create(client, auth_headers("user-1"))
    other = auth_headers("user-2")
    assert client.get("/projects", headers=other).json()["items"] == []
    assert client.get(f"/projects/{project['id']}/areas", headers=other).status_code == 404
    response = client.post(
        f"/projects/{project['id']}/areas", json={"name": "x", "geojson": AREA}, headers=other
    )
    assert response.status_code == 404


def test_rename_and_soft_delete_project(client: TestClient, auth_headers: AuthHeaders) -> None:
    headers = auth_headers("user-1")
    project = _create(client, headers)
    renamed = client.patch(f"/projects/{project['id']}", json={"name": "Novo"}, headers=headers)
    assert renamed.json()["name"] == "Novo"
    assert client.patch(f"/projects/{project['id']}", json={}, headers=headers).status_code == 400
    assert client.delete(f"/projects/{project['id']}", headers=headers).status_code == 204
    assert client.get("/projects", headers=headers).json()["items"] == []
    assert TABLES["projects"][0]["deleted_at"] is not None
    assert client.delete(f"/projects/{project['id']}", headers=headers).status_code == 404


def test_save_list_and_delete_areas(client: TestClient, auth_headers: AuthHeaders) -> None:
    headers = auth_headers("user-1")
    project = _create(client, headers)
    url = f"/projects/{project['id']}/areas"
    saved = client.post(url, json={"name": "Quarteirão", "geojson": AREA}, headers=headers)
    assert saved.status_code == 201
    area = saved.json()
    assert area["geometry"]["type"] == "Polygon"
    assert shape(area["geometry"]).equals(shape(AREA))
    assert [a["name"] for a in client.get(url, headers=headers).json()["items"]] == ["Quarteirão"]
    assert client.delete(f"{url}/{area['id']}", headers=headers).status_code == 204
    assert client.get(url, headers=headers).json()["items"] == []


@pytest.mark.parametrize(
    "geojson",
    [BOWTIE, {"type": "Point", "coordinates": [-9.1, 38.7]}],
)
def test_area_must_be_one_valid_polygon(
    client: TestClient, auth_headers: AuthHeaders, geojson: dict[str, Any]
) -> None:
    headers = auth_headers("user-1")
    project = _create(client, headers)
    response = client.post(
        f"/projects/{project['id']}/areas", json={"name": "x", "geojson": geojson}, headers=headers
    )
    assert response.status_code == 400


def test_routes_require_login(client: TestClient) -> None:
    assert client.get("/projects").status_code == 401


def test_ewkt_and_geometry_conversion() -> None:
    ewkt = area_to_ewkt(AREA)
    assert ewkt.startswith("SRID=4326;POLYGON")
    as_hex = wkb.dumps(shape_from_ewkt(ewkt), hex=True, srid=4326)
    assert shape(geometry_to_geojson(as_hex)).equals(shape(AREA))
    # PostgREST com PostGIS 3 devolve GeoJSON com o membro "crs"
    with_crs = AREA | {"crs": {"type": "name", "properties": {"name": "EPSG:4326"}}}
    assert shape(geometry_to_geojson(with_crs)).equals(shape(AREA))


def test_unexpected_database_errors_are_not_hidden() -> None:
    class Broken(FakeClient):
        def from_(self, table: str) -> FakeQuery:
            query = FakeQuery(table, self.user)

            def fail() -> None:
                raise APIError({"code": "57014", "message": "timeout"})

            query.execute = fail  # type: ignore[assignment,method-assign]
            return query

    repo = ProjectsRepository("token", client=Broken("u"))  # type: ignore[arg-type]
    with pytest.raises(APIError):
        repo.list_projects(10, 0)
