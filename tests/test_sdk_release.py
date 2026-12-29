"""Testes da preparação da publicação do SDK no PyPI."""

import importlib.util
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_sdk_version.py"


def _module() -> Any:
    spec = importlib.util.spec_from_file_location("check_sdk_version", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_sdk_declares_one_version() -> None:
    declared, module_version = _module().sdk_versions()
    assert declared == module_version


def test_only_the_matching_tag_is_accepted(capsys: pytest.CaptureFixture[str]) -> None:
    module = _module()
    declared, _ = module.sdk_versions()
    assert module.main(["check", f"sdk-v{declared}"]) == 0
    assert module.main(["check", "sdk-v99.0.0"]) == 1
    assert module.main(["check", declared]) == 1
    assert declared in capsys.readouterr().err
    assert module.main(["check"]) == 2


def test_the_package_ships_the_repository_licence() -> None:
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert (ROOT / "sdk" / "LICENSE").read_text(encoding="utf-8") == licence
