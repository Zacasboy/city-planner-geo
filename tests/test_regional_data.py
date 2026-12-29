"""Testes do upload de dados regionais (T3.2)."""

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from cityplanner_sdk import CityPlannerClient
from fastapi.testclient import TestClient

from backend.app.api import regional_data as api
from backend.app.main import app
from backend.app.services import user_storage
from backend.app.services.regional_data import (
    InvalidRegionalDataError,
    Measurement,
    parse_measurements,
    to_csv,
)
from tests.fixtures.fake_storage import FakeStorage
from tests.test_frontend_pages import LOGGED_IN, _page

AuthHeaders = Callable[[str], dict[str, str]]
HEIGHTS = (6.0, 9.5, 12.0, 18.5, 21.0)
CSV = "longitude,latitude,height_m\n" + "".join(
    f"{-9.14 + i / 1000:.3f},38.711,{height}\n" for i, height in enumerate(HEIGHTS)
)


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(user_storage, "storage_client", lambda: fake)
    return fake


def _rows(*rows: str, header: str = "longitude,latitude,height_m") -> bytes:
    return "\n".join([header, *rows]).encode()


def test_parses_a_comma_csv() -> None:
    measurements = parse_measurements(CSV.encode())
    assert measurements[0] == Measurement(-9.14, 38.711, 6.0)
    assert [m.height_m for m in measurements] == list(HEIGHTS)


def test_parses_a_semicolon_csv_with_decimal_comma_bom_and_other_columns() -> None:
    header = "\ufeffOwner; Longitude;LATITUDE;height_m"
    content = _rows(*["Ana;-9,14;38,711;12,5"] * 5, header=header)
    assert parse_measurements(content)[0] == Measurement(-9.14, 38.711, 12.5)


def test_normalised_csv_round_trips() -> None:
    measurements = parse_measurements(CSV.encode())
    assert parse_measurements(to_csv(measurements)) == measurements


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "Missing columns: longitude, latitude, height_m"),
        (_rows(*["-9.1,5"] * 5, header="longitude,height_m"), "Missing columns: latitude"),
        (_rows(*["-9.1,38.7,10"] * 4), "between 5 and 20000"),
        (_rows("-9.1,38.7,abc"), "line 2: could not convert"),
        (_rows("-9.1,38.7,nan"), "line 2: not a finite number"),
        (_rows("-9.1,38.7"), "line 2"),
        (_rows("-87000,-103000,10"), "line 2: coordinates are not WGS84"),
        (_rows("-9.1,38.7,0"), "line 2: height_m must be between 1 and 500"),
        (b"\xff\xfe\x00", "not UTF-8"),
        (_rows("-9.1,38.7," + "1" * 200_000), "cannot be read"),
    ],
)
def test_rejects_unusable_files(content: bytes, message: str) -> None:
    with pytest.raises(InvalidRegionalDataError, match=message):
        parse_measurements(content)


def test_reports_only_the_first_errors() -> None:
    with pytest.raises(InvalidRegionalDataError) as raised:
        parse_measurements(_rows(*["x,y,z"] * 50))
    assert str(raised.value).count("line ") == 5


def test_upload_list_and_delete(storage: FakeStorage, auth_headers: AuthHeaders) -> None:
    client, ana, rui = TestClient(app), auth_headers("ana"), auth_headers("rui")
    created = client.post("/regional-data/lisboa", content=CSV, headers=ana)
    assert created.status_code == 201
    body = created.json()
    assert (body["measurements"], body["min_height_m"], body["max_height_m"]) == (5, 6.0, 21.0)
    assert body["mean_height_m"] == 13.4
    assert body["bounds"] == [-9.14, 38.711, -9.136, 38.711]
    ((bucket, path),) = storage.files
    assert bucket == "datasets"
    assert path == f"ana/regional-heights/lisboa__{body['dataset_id']}.csv"

    client.post("/regional-data/porto-centro", content=CSV, headers=ana)
    items = client.get("/regional-data", headers=ana).json()["items"]
    assert [item["region"] for item in items] == ["porto-centro", "lisboa"]
    assert items[1]["dataset_id"] == body["dataset_id"]
    assert client.get("/regional-data", headers=rui).json()["items"] == []

    target = f"/regional-data/lisboa/{body['dataset_id']}"
    assert client.delete(target, headers=rui).status_code == 404
    assert client.delete(target, headers=ana).status_code == 204
    assert client.delete(target, headers=ana).status_code == 404


def test_other_columns_are_never_stored(storage: FakeStorage, auth_headers: AuthHeaders) -> None:
    content = _rows(*["Ana Silva,-9.1,38.7,10"] * 5, header="owner,longitude,latitude,height_m")
    TestClient(app).post("/regional-data/lisboa", content=content, headers=auth_headers("ana"))
    ((stored, _),) = storage.files.values()
    assert b"Ana" not in stored


@pytest.mark.parametrize("region", ["Lisboa", "a b", "..", "a_b", "x" * 41])
def test_rejects_bad_region_names(
    storage: FakeStorage, auth_headers: AuthHeaders, region: str
) -> None:
    response = TestClient(app).post(
        f"/regional-data/{region}", content=CSV, headers=auth_headers("ana")
    )
    assert response.status_code in (404, 405, 422)
    assert not storage.files


def test_upload_errors(
    storage: FakeStorage, auth_headers: AuthHeaders, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, headers = TestClient(app), auth_headers("ana")
    invalid = client.post("/regional-data/lisboa", content=b"a,b\n1,2\n", headers=headers)
    assert invalid.status_code == 422
    assert "Missing columns" in invalid.json()["error"]["message"]
    monkeypatch.setattr(api, "MAX_CSV_BYTES", 10)
    assert client.post("/regional-data/lisboa", content=CSV, headers=headers).status_code == 413
    assert client.post("/regional-data/lisboa", content=CSV).status_code == 401
    assert not storage.files


def test_unrelated_files_are_ignored_in_the_list(
    storage: FakeStorage, auth_headers: AuthHeaders
) -> None:
    folder = storage.from_("datasets")
    for name in (".emptyFolderPlaceholder", "lisboa__not-a-uuid.csv"):
        folder.upload(f"ana/regional-heights/{name}", b"", {})
    response = TestClient(app).get("/regional-data", headers=auth_headers("ana"))
    assert response.json()["items"] == []


def test_sdk_uploads_and_lists(storage: FakeStorage, make_token: Callable[..., str]) -> None:
    with CityPlannerClient(
        "http://testserver", token=make_token("ana"), http_client=TestClient(app)
    ) as client:
        assert client.upload_heights("lisboa", CSV)["measurements"] == 5
        assert client.list_regional_data()[0]["region"] == "lisboa"


# Página -----------------------------------------------------------------------------


ITEM = {
    "dataset_id": "11111111-2222-3333-4444-555555555555",
    "region": "lisboa",
    "created_at": "2026-12-29T10:00:00Z",
    "size_bytes": 2048,
}


def _response(payload: dict[str, Any] | None, code: int = 200) -> MagicMock:
    response = MagicMock(status_code=code, spec=httpx.Response)
    response.json.return_value = payload
    return response


def test_page_lists_and_deletes() -> None:
    def get(url: str, **_kwargs: Any) -> MagicMock:
        return _response({"items": [ITEM] if url.endswith("/regional-data") else []})

    with (
        patch("requests.get", side_effect=get),
        patch("requests.delete", return_value=_response(None, 204)) as delete,
    ):
        page = _page("regional_data.py", LOGGED_IN).run()
        assert not page.exception
        assert any("**lisboa** · 2026-12-29 · 2.0 KB" in m.value for m in page.markdown)
        next(b for b in page.button if b.label == "Delete").click().run()
    assert delete.call_args.args[0].endswith(f"/regional-data/lisboa/{ITEM['dataset_id']}")


@pytest.mark.parametrize(("region", "calls"), [("Lisboa", 1), ("lisboa centro", 0)])
def test_page_uploads_only_with_a_valid_region(region: str, calls: int) -> None:
    summary = ITEM | {
        "measurements": 5,
        "min_height_m": 6.0,
        "mean_height_m": 13.4,
        "max_height_m": 21.0,
    }
    with (
        patch("requests.get", return_value=_response({"items": []})),
        patch("requests.post", return_value=_response(summary, 201)) as post,
    ):
        page = _page("regional_data.py", LOGGED_IN).run()
        page.text_input[0].set_value(region)
        page.file_uploader[0].upload("heights.csv", CSV.encode(), "text/csv")
        next(b for b in page.button if b.label == "Upload measurements").click().run()
    assert not page.exception
    assert post.call_count == calls
    if calls:
        assert post.call_args.args[0].endswith("/regional-data/lisboa")
        assert "5 measurements for lisboa: 6 to 21 m, mean 13.4 m" in page.success[0].value
    else:
        assert "porto-centro" in page.error[0].value
