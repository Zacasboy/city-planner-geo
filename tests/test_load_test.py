"""Testes do script de carga (T2.8) contra a aplicação em memória."""

import importlib.util
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.app.config import settings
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
    assert load.percentile([3.0, 1.0, 2.0, 4.0], 0.5) == 2.0
    assert load.percentile([float(n) for n in range(1, 101)], 0.95) == 95.0
    assert load.percentile([3.0, 1.0, 2.0, 4.0], 1.0) == 4.0
    assert load.percentile([1.0], 0.95) == 1.0


@pytest.mark.asyncio
async def test_short_run_against_the_app_passes(
    load: Any, make_token: Callable[..., str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Como num teste de carga real (CHANGELOG 1.1.0): sem o limite de pedidos, que com um só
    # token corta as análises pesadas a partir da 21.ª por minuto e torna o teste dependente
    # da velocidade da máquina.
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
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
    idle = {"a": load.Stats(times=[0.1] * 10), "b": load.Stats()}
    assert load.report(idle, 1.0)[1] is False
    assert load.report({"a": load.Stats(times=[0.1] * 10)}, 1.0)[1] is True


def test_main_requires_a_token(load: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOAD_TOKEN", raising=False)
    monkeypatch.setattr("sys.argv", ["load_test.py", "http://x"])
    with pytest.raises(SystemExit) as stop:
        load.main()
    assert stop.value.code == 2


@pytest.mark.parametrize(
    ("url", "refused"),
    [
        ("https://api.example.com", False),
        ("http://localhost:8000", False),
        ("http://127.0.0.1:8000", False),
        ("http://api.example.com", True),
        ("ftp://x", True),
        ("api.example.com", True),
    ],
)
def test_token_is_only_sent_to_https_or_localhost(load: Any, url: str, refused: bool) -> None:
    assert (load.unsafe_url_reason(url) is not None) is refused


def test_main_rejects_a_zero_duration_and_an_insecure_url(
    load: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOAD_TOKEN", "t")
    for argv in (["http://x.example.com"], ["https://x.example.com", "--duration", "0"]):
        monkeypatch.setattr("sys.argv", ["load_test.py", *argv])
        with pytest.raises(SystemExit) as stop:
            load.main()
        assert stop.value.code == 2


def test_throughput_uses_the_elapsed_time(load: Any) -> None:
    text, _ = load.report({"a": load.Stats(times=[0.1] * 10)}, 5.0)
    assert "2.0 req/s" in text


def test_report_lists_error_codes(load: Any) -> None:
    stats = load.Stats(times=[0.1] * 3, errors=3)
    stats.error_codes.update({"401": 2, "ConnectError": 1})
    text, passed = load.report({"beam": stats}, 1.0)
    assert "beam errors: 401 x2, ConnectError x1" in text
    assert passed is False


@pytest.mark.asyncio
async def test_check_token_explains_a_rejected_token(
    load: Any, make_token: Callable[..., str]
) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Authorization": "Bearer bad"}
    ) as client:
        problem = await load.check_token(client)
    assert problem is not None and "401" in problem
    good = {"Authorization": f"Bearer {make_token()}"}
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=good) as ok:
        assert await load.check_token(ok) is None
