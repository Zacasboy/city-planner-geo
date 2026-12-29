"""Rotas da API de relatórios.

T1.12: relatório PDF (Jinja2 + WeasyPrint, upload para Storage, `GET /reports/{id}`).
Todas as rotas exigem autenticação e só dão acesso aos relatórios do próprio utilizador.
"""

import io
import logging
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.app.auth import CurrentUserId
from backend.app.rate_limit import rate_limit
from backend.app.services.report_context import (
    LandCoverContext,
    MaterialsContext,
    MorphologyContext,
)
from backend.app.services.report_text import DEFAULT_LANGUAGE, ReportLanguage
from backend.app.services.reports_service import ReportNotFoundError, ReportsService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])

reports_service = ReportsService()


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")


IDEMPOTENCY_KEY_PATTERN = r"^[A-Za-z0-9_-]{8,128}$"
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_ECOLOGY_SPECIES = 100
MAX_ECOLOGY_NOTES = 10
MAX_TEXT_LENGTH = 500


class EcologySpecies(BaseModel):
    """Uma espécie do contexto ecológico."""

    scientific_name: str | None = Field(default=None, max_length=MAX_TEXT_LENGTH)
    records: int = Field(ge=0)


class EcologyContext(BaseModel):
    """Resultado de `/ecology/area-species` que acompanha o relatório."""

    total_records: int = Field(ge=0)
    records_excluded_by_license: int = Field(ge=0)
    allowed_licenses: list[str] = Field(max_length=MAX_ECOLOGY_NOTES)
    species: list[EcologySpecies] = Field(max_length=MAX_ECOLOGY_SPECIES)
    species_limit_reached: bool = False
    notes: list[str] = Field(default_factory=list, max_length=MAX_ECOLOGY_NOTES)


class StructuralReportRequest(BaseModel):
    """Request model for generating a structural analysis report."""

    beam_data: dict[str, Any]
    analysis_results: dict[str, Any]
    ecology: EcologyContext | None = None
    land_cover: LandCoverContext | None = None
    morphology: MorphologyContext | None = None
    materials: MaterialsContext | None = None
    language: ReportLanguage = Field(
        default=DEFAULT_LANGUAGE, description="Language of the report text: en or pt"
    )


class ReportSummary(BaseModel):
    """Um relatório guardado do utilizador."""

    report_id: UUID
    created_at: str | None = None
    size_bytes: int | None = None


class ReportList(BaseModel):
    """Página de relatórios do utilizador, do mais recente para o mais antigo."""

    items: list[ReportSummary]
    limit: int
    offset: int


def _internal_error(action: str, error: Exception) -> HTTPException:
    logger.error("Failed to %s: %s", action, error, exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to {action}"
    )


@router.post(
    "/structural",
    status_code=status.HTTP_201_CREATED,
    summary="Create a structural PDF report",
    dependencies=[rate_limit("heavy")],
)
async def generate_structural_report(
    request: StructuralReportRequest,
    user_id: CurrentUserId,
    idempotency_key: Annotated[
        str | None,
        Header(
            pattern=IDEMPOTENCY_KEY_PATTERN,
            description="Repeat the same key on a retry to get the same report, not a copy",
        ),
    ] = None,
) -> dict[str, str]:
    """Gera o relatório PDF de uma análise de viga e guarda-o para o utilizador.

    Args:
        request: Dados da viga e resultados da análise.
        user_id: Utilizador autenticado, dono do relatório.
        idempotency_key: Cabeçalho `Idempotency-Key`; repetido, devolve o mesmo relatório.

    Returns:
        O identificador do relatório e o URL de descarga.
    """
    try:
        report_id = await reports_service.generate_structural_report(
            beam_data=request.beam_data,
            analysis_results=request.analysis_results,
            user_id=user_id,
            ecology=request.ecology.model_dump() if request.ecology else None,
            idempotency_key=idempotency_key,
            morphology=request.morphology.model_dump() if request.morphology else None,
            materials=request.materials.model_dump() if request.materials else None,
            language=request.language,
            land_cover=request.land_cover.model_dump() if request.land_cover else None,
        )
    except Exception as e:
        raise _internal_error("generate report", e) from e
    return {
        "report_id": report_id,
        "message": "Report generated successfully",
        "download_url": f"/reports/{report_id}",
    }


@router.get("", response_model=ReportList, summary="List my reports")
async def list_reports(
    user_id: CurrentUserId,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReportList:
    """Lista os relatórios guardados do utilizador, com paginação.

    Args:
        user_id: Utilizador autenticado; só vê os seus relatórios.
        limit: Relatórios por página (1 a 100).
        offset: Quantos relatórios saltar.

    Returns:
        A página pedida, do mais recente para o mais antigo.
    """
    try:
        items = await reports_service.list_reports(user_id, limit, offset)
    except Exception as e:
        raise _internal_error("list reports", e) from e
    return ReportList(
        items=[ReportSummary.model_validate(item) for item in items], limit=limit, offset=offset
    )


@router.get(
    "/{report_id}",
    summary="Download a report as PDF",
    response_class=StreamingResponse,
    responses={200: {"description": "The PDF file", "content": {"application/pdf": {}}}},
)
async def get_report(report_id: UUID, user_id: CurrentUserId) -> StreamingResponse:
    """Devolve o PDF de um relatório do utilizador.

    Args:
        report_id: Identificador do relatório.
        user_id: Utilizador autenticado.

    Returns:
        O ficheiro PDF.
    """
    try:
        pdf_bytes = await reports_service.get_report(str(report_id), user_id)
    except ReportNotFoundError as e:
        raise _not_found() from e
    except Exception as e:
        raise _internal_error("retrieve report", e) from e
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=report_{report_id}.pdf"},
    )


@router.delete("/{report_id}", status_code=status.HTTP_200_OK, summary="Delete a report")
async def delete_report(report_id: UUID, user_id: CurrentUserId) -> dict[str, str]:
    """Apaga um relatório do utilizador.

    Args:
        report_id: Identificador do relatório.
        user_id: Utilizador autenticado.

    Returns:
        Mensagem de confirmação.
    """
    try:
        await reports_service.delete_report(str(report_id), user_id)
    except ReportNotFoundError as e:
        raise _not_found() from e
    except Exception as e:
        raise _internal_error("delete report", e) from e
    return {"message": f"Report {report_id} deleted successfully"}
