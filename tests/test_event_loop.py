"""O trabalho de CPU (viga, morfologia, PDF) não bloqueia o event loop (passo 5).

Cada teste substitui o cálculo por um ``time.sleep`` e mede quantas vezes um ciclo assíncrono
consegue correr ao mesmo tempo. Se o cálculo corresse no event loop, o ciclo ficaria parado.
"""

import asyncio
import time
from collections.abc import Awaitable
from typing import Any
from unittest.mock import MagicMock

import pytest

from backend.app.services import reports_service
from backend.app.services.morphology_models import MorphologyRequest
from backend.app.services.morphology_service import MorphologyService
from backend.app.services.reports_service import ReportsService
from backend.app.services.steel_profiles import get_profile
from backend.app.services.structural_models import BEAM_EXAMPLE, BeamRequest
from backend.app.services.structural_service import StructuralService
from tests.test_reports_service import BEAM, RESULTS

BLOCKING_S = 0.3
TICK_S = 0.01
# Com o loop livre há ~30 ticks durante os 0,3 s; bloqueado haveria 1 ou 2.
MIN_TICKS = 10
AREA = {
    "type": "Polygon",
    "coordinates": [
        [[-9.142, 38.736], [-9.142, 38.739], [-9.138, 38.739], [-9.138, 38.736], [-9.142, 38.736]]
    ],
}


def _slow(result: Any = None) -> Any:
    def work(*_args: Any, **_kwargs: Any) -> Any:
        time.sleep(BLOCKING_S)
        return result

    return work


async def _ticks_during(work: Awaitable[Any]) -> int:
    ticks = 0
    task = asyncio.ensure_future(work)
    while not task.done():
        await asyncio.sleep(TICK_S)
        ticks += 1
    await task
    return ticks


@pytest.mark.asyncio
async def test_beam_analysis_runs_off_the_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(StructuralService, "_analyze", _slow("ok"))
    request = BeamRequest.model_validate(BEAM_EXAMPLE)
    assert get_profile(BEAM_EXAMPLE["profile"]).height_m == request.depth
    assert await _ticks_during(StructuralService().analyze_beam(request)) >= MIN_TICKS


@pytest.mark.asyncio
async def test_morphology_metrics_run_off_the_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(MorphologyService, "_build_response", staticmethod(_slow("ok")))
    feature = {"type": "Feature", "geometry": AREA, "properties": {}}
    request = MorphologyRequest(geojson=feature, data_source="mock")
    assert await _ticks_during(MorphologyService().analyze_morphology(request)) >= MIN_TICKS


@pytest.mark.asyncio
async def test_pdf_rendering_runs_off_the_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ReportsService, "_render_pdf", staticmethod(_slow(b"%PDF-fake")))
    monkeypatch.setattr(reports_service, "supabase", MagicMock())
    work = ReportsService().generate_structural_report(BEAM, RESULTS, user_id="user-1")
    assert await _ticks_during(work) >= MIN_TICKS
