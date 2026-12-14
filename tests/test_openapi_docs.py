"""Testes da documentação OpenAPI (T2.8)."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from backend.app.main import app

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "export_openapi.py"
PUBLIC_PATHS = {"/health", "/"}
REQUESTS_WITH_EXAMPLES = (
    "MorphologyRequest",
    "ContextRequest",
    "AreaSpeciesRequest",
    "SpeciesRequest",
    "OverlapRequest",
    "BeamRequest",
)


def _operations() -> list[tuple[str, str, dict[str, Any]]]:
    schema = app.openapi()
    return [
        (path, method, operation)
        for path, item in schema["paths"].items()
        for method, operation in item.items()
    ]


def _export_module() -> Any:
    spec = importlib.util.spec_from_file_location("export_openapi", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_operation_has_a_summary_and_one_described_tag() -> None:
    described = {tag["name"] for tag in app.openapi()["tags"]}
    for path, method, operation in _operations():
        assert operation.get("summary"), f"{method} {path} has no summary"
        assert len(operation["tags"]) == 1, f"{method} {path} tags: {operation['tags']}"
        assert operation["tags"][0] in described


def test_protected_operations_document_401_and_the_error_format() -> None:
    for path, method, operation in _operations():
        responses = operation["responses"]
        assert "500" in responses
        if path in PUBLIC_PATHS:
            continue
        assert "401" in responses, f"{method} {path} does not document 401"
        assert responses["401"]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorResponse"
        }


def test_request_models_carry_examples() -> None:
    schemas = app.openapi()["components"]["schemas"]
    for name in REQUESTS_WITH_EXAMPLES:
        assert schemas[name].get("examples"), f"{name} has no example"


def test_beam_example_is_a_valid_request() -> None:
    from backend.app.services.structural_models import BEAM_EXAMPLE, BeamRequest

    assert BeamRequest.model_validate(BEAM_EXAMPLE).length == BEAM_EXAMPLE["length"]


def test_bim_upload_is_documented_as_binary() -> None:
    operation = app.openapi()["paths"]["/bim/quantities"]["post"]
    content = operation["requestBody"]["content"]
    assert content["application/octet-stream"]["schema"]["format"] == "binary"


def test_exported_schema_is_up_to_date() -> None:
    module = _export_module()
    committed = (ROOT / "docs" / "openapi.json").read_text(encoding="utf-8")
    assert committed == module.render_schema(), "run scripts/export_openapi.py"
    assert json.loads(committed)["info"]["title"] == app.title


def test_export_check_flags_a_stale_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    module = _export_module()
    stale = tmp_path / "openapi.json"
    stale.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(module, "OUTPUT", stale)
    monkeypatch.setattr("sys.argv", ["export_openapi.py", "--check"])
    assert module.main() == 1
    monkeypatch.setattr("sys.argv", ["export_openapi.py"])
    assert module.main() == 0
    monkeypatch.setattr("sys.argv", ["export_openapi.py", "--check"])
    assert module.main() == 0
