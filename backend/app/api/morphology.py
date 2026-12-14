"""Rotas da API de morfologia urbana.

T2.1: OpenBuildingMap/DBSM e métricas (densidade, altura, ocupação).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from backend.app.auth import get_current_user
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
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> MorphologyResponse:
    """Analisa a morfologia dos edifícios de uma área.

    Args:
        request: GeoJSON da área e parâmetros da análise.
        current_user: Utilizador autenticado.

    Returns:
        Métricas de morfologia da área.
    """
    return await morphology_service.analyze_morphology(request)


@router.post(
    "/context", response_model=ContextComparison, summary="Compare an area with its surroundings"
)
async def compare_with_surroundings(
    request: ContextRequest,
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> ContextComparison:
    """Compara a morfologia de uma área com a faixa que a rodeia.

    Args:
        request: GeoJSON da área e largura da faixa envolvente (100 a 1500 m).
        current_user: Utilizador autenticado.

    Returns:
        As métricas da área e da envolvente lado a lado, com a diferença relativa.
    """
    return await morphology_service.compare_with_surroundings(request)
