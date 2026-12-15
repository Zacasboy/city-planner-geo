"""Teste de carga do backend (T2.8): N utilizadores simultâneos a usar a API durante X segundos.

Uso (o token entra sem ficar no histórico do terminal):
    read -s LOAD_TOKEN && export LOAD_TOKEN
    poetry run python scripts/load_test.py https://<serviço> --users 50 --duration 60
O token só é enviado a URLs HTTPS (ou a localhost em HTTP). Cada utilizador escolhe, em
ciclo, um cenário (saúde, catálogo de materiais, viga, morfologia com dados simulados) e espera
um tempo de reflexão. Termina com código 1 se a taxa de erros ou o p95 passarem os limites.
Não usa dados reais (morfologia em modo `mock`), por isso não carrega serviços externos.
Num serviço no plano gratuito, o primeiro pedido pode demorar (arranque a frio).
Todos os pedidos usam o mesmo token, por isso o limite por utilizador (RATE_LIMIT_*) devolve 429
quase logo: no serviço testado, define ``RATE_LIMIT_ENABLED=false`` durante o teste e volta a
ligá-lo no fim.
"""

import argparse
import asyncio
import math
import os
import random
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

DEFAULT_USERS = 50
DEFAULT_DURATION_S = 60
DEFAULT_THINK_S = 1.0
REQUEST_TIMEOUT_S = 60.0
AUTH_CHECK_PATH = "/protected"
MAX_MESSAGE_CHARS = 200
MAX_ERROR_RATE = 0.01
MAX_P95_S = 3.0
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
P95 = 0.95
P50 = 0.50
BEAM = {
    "length": 5.0,
    "width": 0.3,
    "height": 0.5,
    "youngs_modulus": 200e9,
    "density": 7850,
    "yield_stress": 250e6,
    "include_self_weight": False,
    "include_shear_deformation": False,
    "point_loads": [{"position": 2.5, "magnitude": 10_000.0}],
    "supports": [{"position": 0.0, "type": "pin"}, {"position": 5.0, "type": "roller"}],
}
AREA = {
    "type": "Feature",
    "geometry": {
        "type": "Polygon",
        "coordinates": [
            [[-9.14, 38.72], [-9.14, 38.725], [-9.135, 38.725], [-9.135, 38.72], [-9.14, 38.72]]
        ],
    },
    "properties": {},
}
# (nome, método, caminho, corpo/params, peso)
SCENARIOS: tuple[tuple[str, str, str, dict[str, Any], int], ...] = (
    ("health", "GET", "/health", {}, 2),
    ("materials", "GET", "/materials/suggest", {"params": {"category": "structural"}}, 3),
    ("beam", "POST", "/structural/beam", {"json": BEAM}, 3),
    (
        "morphology_mock",
        "POST",
        "/morphology/analyze",
        {"json": {"geojson": AREA, "data_source": "mock", "include_footprints": True}},
        2,
    ),
)


@dataclass
class Stats:
    """Tempos de resposta (s) e erros de um cenário."""

    times: list[float] = field(default_factory=list)
    errors: int = 0
    error_codes: Counter[str] = field(default_factory=Counter)


def percentile(values: list[float], fraction: float) -> float:
    """Percentil pelo método do posto mais próximo (0 para uma lista vazia)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))]


async def _user(
    client: httpx.AsyncClient,
    stop_at: float,
    think_s: float,
    results: dict[str, Stats],
    rng: random.Random,
) -> None:
    names = [scenario[0] for scenario in SCENARIOS]
    weights = [scenario[4] for scenario in SCENARIOS]
    while time.monotonic() < stop_at:
        name, method, path, kwargs, _weight = SCENARIOS[names.index(rng.choices(names, weights)[0])]
        started = time.monotonic()
        code: str | None
        try:
            response = await client.request(method, path, **kwargs)
            code = None if response.status_code == httpx.codes.OK else str(response.status_code)
        except httpx.HTTPError as error:
            code = type(error).__name__
        elapsed = time.monotonic() - started
        stats = results[name]
        stats.times.append(elapsed)
        if code is not None:
            stats.errors += 1
            stats.error_codes[code] += 1
        await asyncio.sleep(rng.uniform(0.5, 1.5) * think_s)


async def run_load(
    client: httpx.AsyncClient, users: int, duration_s: float, think_s: float, seed: int = 0
) -> dict[str, Stats]:
    """Corre os utilizadores em paralelo e devolve as estatísticas por cenário."""
    results = {scenario[0]: Stats() for scenario in SCENARIOS}
    stop_at = time.monotonic() + duration_s
    await asyncio.gather(
        *(
            _user(client, stop_at, think_s, results, random.Random(seed + index))  # noqa: S311
            for index in range(users)
        )
    )
    return results


def unsafe_url_reason(url: str) -> str | None:
    """Motivo para recusar o URL (o token não deve seguir em HTTP nem para hosts em claro)."""
    parsed = urlparse(url)
    if parsed.scheme == "https" and parsed.hostname:
        return None
    if parsed.scheme == "http" and parsed.hostname in LOCAL_HOSTS:
        return None
    return "Use um URL https:// (ou http://localhost) para não enviar o token em claro."


def report(results: dict[str, Stats], elapsed_s: float) -> tuple[str, bool]:
    """Tabela de resultados e se passou os limites.

    Falha se os erros passarem 1 %, se o p95 de algum cenário passar 3 s ou se algum cenário
    não tiver sido exercitado. O débito usa o tempo real decorrido (inclui os pedidos que
    terminam depois da janela de carga).
    """
    lines = [f"{'scenario':18}{'n':>7}{'err':>6}{'p50 s':>8}{'p95 s':>8}{'max s':>8}"]
    total = errors = 0
    passed = True
    for name, stats in results.items():
        p95 = percentile(stats.times, P95)
        lines.append(
            f"{name:18}{len(stats.times):>7}{stats.errors:>6}"
            f"{percentile(stats.times, P50):>8.3f}{p95:>8.3f}{max(stats.times, default=0):>8.3f}"
        )
        if stats.error_codes:
            codes = ", ".join(f"{code} x{n}" for code, n in stats.error_codes.most_common())
            lines.append(f"  {name} errors: {codes}")
        total += len(stats.times)
        errors += stats.errors
        passed = passed and p95 <= MAX_P95_S and bool(stats.times)
    rate = errors / total if total else 1.0
    passed = passed and rate <= MAX_ERROR_RATE and total > 0
    mean = statistics.fmean(t for s in results.values() for t in s.times) if total else 0.0
    lines.append(
        f"total {total} requests, {total / max(elapsed_s, 1e-9):.1f} req/s, mean {mean:.3f} s, "
        f"errors {rate:.2%} -> {'PASS' if passed else 'FAIL'}"
    )
    return "\n".join(lines), passed


async def check_token(client: httpx.AsyncClient) -> str | None:
    """Confirma que o backend aceita o token antes da carga; devolve o motivo se não aceitar."""
    try:
        response = await client.get(AUTH_CHECK_PATH)
    except httpx.HTTPError as error:
        return f"{AUTH_CHECK_PATH} falhou: {type(error).__name__}"
    if response.status_code == httpx.codes.OK:
        return None
    try:
        message = response.json().get("error", {}).get("message", "")
    except ValueError:
        message = response.text[:MAX_MESSAGE_CHARS]
    return f"{AUTH_CHECK_PATH} devolveu {response.status_code}: {message}"


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("deve ser >= 1")
    return value


def _positive_float(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError("deve ser > 0")
    return value


def _non_negative_float(text: str) -> float:
    value = float(text)
    if not value >= 0:
        raise argparse.ArgumentTypeError("deve ser >= 0")
    return value


def main() -> None:
    """Lê os argumentos, corre o teste e termina com código 1 se falhar os limites."""
    parser = argparse.ArgumentParser(description="Teste de carga do backend")
    parser.add_argument("url")
    parser.add_argument("--users", type=_positive_int, default=DEFAULT_USERS)
    parser.add_argument("--duration", type=_positive_float, default=DEFAULT_DURATION_S)
    parser.add_argument("--think", type=_non_negative_float, default=DEFAULT_THINK_S)
    args = parser.parse_args()
    reason = unsafe_url_reason(args.url)
    if reason:
        sys.stderr.write(reason + "\n")
        sys.exit(2)
    token = os.environ.get("LOAD_TOKEN")
    if not token:
        sys.stderr.write("Defina LOAD_TOKEN com o JWT de um utilizador de teste.\n")
        sys.exit(2)

    async def go() -> dict[str, Stats] | str:
        limits = httpx.Limits(max_connections=args.users * 2)
        async with httpx.AsyncClient(
            base_url=args.url.rstrip("/"),
            headers={"Authorization": f"Bearer {token.strip()}"},
            timeout=REQUEST_TIMEOUT_S,
            limits=limits,
        ) as client:
            problem = await check_token(client)
            if problem:
                return problem
            return await run_load(client, args.users, args.duration, args.think)

    started = time.monotonic()
    results = asyncio.run(go())
    if isinstance(results, str):
        sys.stderr.write(f"O backend recusou o token, por isso a carga não correu. {results}\n")
        sys.exit(2)
    text, passed = report(results, time.monotonic() - started)
    sys.stdout.write(text + "\n")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
