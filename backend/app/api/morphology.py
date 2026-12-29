"""Rotas da API de morfologia urbana.

T2.1: OpenBuildingMap/DBSM e métricas (densidade, altura, ocupação).
"""

from fastapi import APIRouter

from backend.app.api.calibrations import load_calibration
from backend.app.auth import CurrentUserId
from backend.app.services.morphology_context import ContextComparison
from backend.app.services.morphology_service import (
    ContextRequest,
    MorphologyRequest,
    MorphologyResponse,
    MorphologyService,
)

router = APIRouter(prefix="/morphology", tags=["morphology"])

morphology_service = MorphologyService()


@router.post("/analyze", response_model=MorphologyResponse, summary="Analyse urban morphology")
async def analyze_morphology(
    request: MorphologyRequest,
    user_id: CurrentUserId,
) -> MorphologyResponse:
    """Analisa a morfologia dos edifícios de uma área.

    Args:
        request: GeoJSON da área e parâmetros da análise.
        user_id: Utilizador autenticado, dono da calibração regional.

    Returns:
        Métricas de morfologia da área.
    """
    calibration = await load_calibration(user_id, request.calibration_region)
    return await morphology_service.analyze_morphology(request, calibration)


@router.post(
    "/context", response_model=ContextComparison, summary="Compare an area with its surroundings"
)
async def compare_with_surroundings(
    request: ContextRequest,
    user_id: CurrentUserId,
) -> ContextComparison:
    """Compara a morfologia de uma área com a faixa que a rodeia.

    Args:
        request: GeoJSON da área e largura da faixa envolvente (100 a 1500 m).
        user_id: Utilizador autenticado, dono da calibração regional.

    Returns:
        As métricas da área e da envolvente lado a lado, com a diferença relativa.
    """
    calibration = await load_calibration(user_id, request.calibration_region)
    return await morphology_service.compare_with_surroundings(request, calibration)
