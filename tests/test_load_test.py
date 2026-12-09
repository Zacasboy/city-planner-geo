"""Testes do script de carga (T2.8) contra a aplicação em memória."""

import importlib.util
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.app.main import app

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "load_test.py"


@pytest.fixture
def load() -> Any:
    spec = importlib.util.spec_from_file_location("load_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_percentile_handles_empty_and_ordering(load: Any) -> None:
    assert load.percentile([], 0.95) == 0.0
    assert load.percentile([3.0, 1.0, 2.0, 4.0], 0.5) == 3.0
    assert load.percentile([1.0], 0.95) == 1.0


@pytest.mark.asyncio
async def test_short_run_against_the_app_passes(load: Any, make_token: Callable[..., str]) -> None:
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {make_token()}"}
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers=headers
    ) as client:
        results = await load.run_load(client, users=4, duration_s=1.5, think_s=0.05)
    text, passed = load.report(results, 1.5)
    assert passed, text
    assert sum(len(stats.times) for stats in results.values()) > 4
    assert all(stats.errors == 0 for stats in results.values())


def test_report_fails_on_errors_or_slow_p95(load: Any) -> None:
    errors = {"a": load.Stats(times=[0.1] * 10, errors=5)}
    assert load.report(errors, 1.0)[1] is False
    slow = {"a": load.Stats(times=[10.0] * 10, errors=0)}
    assert load.report(slow, 1.0)[1] is False
    assert load.report({"a": load.Stats()}, 1.0)[1] is False
    assert load.report({"a": load.Stats(times=[0.1] * 10)}, 1.0)[1] is True


def test_main_requires_a_token(load: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOAD_TOKEN", raising=False)
    monkeypatch.setattr("sys.argv", ["load_test.py", "http://x"])
    with pytest.raises(SystemExit) as stop:
        load.main()
    assert stop.value.code == 2
