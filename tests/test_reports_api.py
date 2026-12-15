"""Testes HTTP dos relatórios: autenticação e acesso só ao dono."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import reports_service

REPORT_BODY = {
    "beam_data": {
        "length": 5,
        "width": 0.3,
        "height": 0.5,
        "youngs_modulus": 200e9,
        "density": 7850,
        "yield_stress": 250e6,
        "point_loads": [{"position": 2.5, "magnitude": 10000}],
        "supports": [{"type": "pin", "position": 0}],
    },
    "analysis_results": {
        "max_deflection": 0.04,
        "max_stress": 1e6,
        "utilization_ratio": 0.004,
        "details": {},
    },
}
MISSING_ID = "99999999-9999-9999-9999-999999999999"


class FakeStorage:
    """Storage em memória com a API mínima usada pelo serviço."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def from_(self, _bucket: str) -> FakeStorage:
        return self

    def upload(self, path: str, content: bytes, options: dict[str, str]) -> None:
        if options.get("upsert") == "false" and path in self.files:
            raise RuntimeError("The resource already exists (Duplicate, 409)")
        self.files[path] = content

    def download(self, path: str) -> bytes:
        if path not in self.files:
            raise RuntimeError("Object not found")
        return self.files[path]

    def list(self, folder: str, options: dict[str, Any]) -> list[dict[str, Any]]:
        self.list_options = options
        names = sorted(p.split("/", 1)[1] for p in self.files if p.startswith(f"{folder}/"))
        start = options["offset"]
        return [
            {"name": n, "created_at": f"2026-12-15T00:00:0{i}Z", "metadata": {"size": 9}}
            for i, n in enumerate(names[start : start + options["limit"]])
        ]

    def remove(self, paths: list[str]) -> list[dict[str, str]]:
        return [{"name": p} for p in paths if self.files.pop(p, None) is not None]


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeStorage]:
    fake = FakeStorage()
    monkeypatch.setattr(reports_service, "supabase", MagicMock(storage=fake))
    monkeypatch.setattr(
        reports_service.ReportsService, "_render_pdf", staticmethod(lambda _html: b"%PDF-fake")
    )
    yield fake


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _create(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post("/reports/structural", json=REPORT_BODY, headers=headers)
    assert response.status_code == 201
    report_id: str = response.json()["report_id"]
    return report_id


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/reports/structural"),
        ("get", f"/reports/{MISSING_ID}"),
        ("delete", f"/reports/{MISSING_ID}"),
        ("get", "/reports"),
    ],
)
def test_every_report_route_requires_authentication(
    client: TestClient, storage: FakeStorage, method: str, path: str
) -> None:
    kwargs: dict[str, Any] = {"json": REPORT_BODY} if method == "post" else {}
    assert getattr(client, method)(path, **kwargs).status_code in (401, 403)


def test_owner_can_create_download_and_delete(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    headers = auth_headers("ana")
    report_id = _create(client, headers)
    assert list(storage.files) == [f"ana/{report_id}.pdf"]

    downloaded = client.get(f"/reports/{report_id}", headers=headers)
    assert downloaded.status_code == 200
    assert downloaded.content == b"%PDF-fake"

    assert client.delete(f"/reports/{report_id}", headers=headers).status_code == 200
    assert storage.files == {}


def test_other_user_cannot_read_or_delete(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    report_id = _create(client, auth_headers("ana"))
    rui = auth_headers("rui")

    assert client.get(f"/reports/{report_id}", headers=rui).status_code == 404
    assert client.delete(f"/reports/{report_id}", headers=rui).status_code == 404
    assert f"ana/{report_id}.pdf" in storage.files


def test_body_cannot_choose_the_owner(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    body = REPORT_BODY | {"user_id": "rui"}
    response = client.post("/reports/structural", json=body, headers=auth_headers("ana"))
    assert response.status_code == 201
    assert all(path.startswith("ana/") for path in storage.files)


def test_report_id_must_be_a_uuid(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    response = client.get("/reports/..%2F..%2Fana%2Fsegredo", headers=auth_headers("rui"))
    assert response.status_code in (404, 422)
    assert client.get("/reports/not-a-uuid", headers=auth_headers("rui")).status_code == 422


def test_token_subject_with_path_characters_is_rejected(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    response = client.get(f"/reports/{MISSING_ID}", headers=auth_headers("../ana"))
    assert response.status_code == 401


def test_storage_errors_do_not_leak_details(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    storage.download = MagicMock(side_effect=RuntimeError("https://x.supabase.co?key=segredo"))  # type: ignore[method-assign]
    response = client.get(f"/reports/{MISSING_ID}", headers=auth_headers("ana"))
    assert response.status_code == 500
    assert "segredo" not in response.text


def test_report_accepts_ecology_context(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    body = REPORT_BODY | {
        "ecology": {
            "total_records": 3,
            "records_excluded_by_license": 0,
            "allowed_licenses": ["CC0_1_0"],
            "species": [{"scientific_name": "Quercus suber", "records": 3}],
            "notes": [],
        }
    }
    response = client.post("/reports/structural", json=body, headers=auth_headers("ana"))
    assert response.status_code == 201


def test_report_rejects_oversized_ecology_context(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    species = [{"scientific_name": "x", "records": 1}] * 101
    body = REPORT_BODY | {
        "ecology": {
            "total_records": 1,
            "records_excluded_by_license": 0,
            "allowed_licenses": [],
            "species": species,
        }
    }
    response = client.post("/reports/structural", json=body, headers=auth_headers("ana"))
    assert response.status_code == 422


def test_owner_lists_only_their_reports_with_pagination(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    ana = auth_headers("ana")
    mine = {_create(client, ana), _create(client, ana)}
    _create(client, auth_headers("rui"))
    storage.files["ana/notes.txt"] = b"x"

    listed = client.get("/reports", headers=ana).json()
    assert {item["report_id"] for item in listed["items"]} == mine
    assert listed["items"][0]["size_bytes"] == 9
    assert storage.list_options["sortBy"] == {"column": "created_at", "order": "desc"}

    page = client.get("/reports?limit=1&offset=1", headers=ana).json()
    assert len(page["items"]) == 1 and page["offset"] == 1
    assert client.get("/reports?limit=0", headers=ana).status_code == 422
    assert client.get("/reports?limit=101", headers=ana).status_code == 422


def test_repeating_the_idempotency_key_returns_the_same_report(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    ana = auth_headers("ana") | {"Idempotency-Key": "retry-key-123"}
    first = client.post("/reports/structural", json=REPORT_BODY, headers=ana)
    again = client.post("/reports/structural", json=REPORT_BODY, headers=ana)
    assert first.status_code == again.status_code == 201
    assert first.json()["report_id"] == again.json()["report_id"]
    assert len(storage.files) == 1

    rui = auth_headers("rui") | {"Idempotency-Key": "retry-key-123"}
    other = client.post("/reports/structural", json=REPORT_BODY, headers=rui).json()
    assert other["report_id"] != first.json()["report_id"]
    assert len(storage.files) == 2

    without_key = {_create(client, auth_headers("ana")) for _ in range(2)}
    assert len(without_key) == 2


def test_idempotency_key_format_is_checked(
    client: TestClient, storage: FakeStorage, auth_headers: Callable[[str], dict[str, str]]
) -> None:
    bad = auth_headers("ana") | {"Idempotency-Key": "a/b"}
    assert client.post("/reports/structural", json=REPORT_BODY, headers=bad).status_code == 422
