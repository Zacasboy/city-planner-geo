"""Rotas dos dados regionais do utilizador (`/regional-data`, T3.2)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from backend.app.api.uploads import read_limited_body
from backend.app.auth import CurrentUserId
from backend.app.rate_limit import rate_limit
from backend.app.services.regional_data import (
    MAX_CSV_BYTES,
    REGION_MAX_LENGTH,
    REGION_PATTERN,
    InvalidRegionalDataError,
    RegionalDataRepository,
    RegionalDataset,
    RegionalDatasetInfo,
)
from backend.app.services.user_storage import StoredFileNotFoundError

router = APIRouter(prefix="/regional-data", tags=["regional-data"])

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
Region = Annotated[
    str,
    Path(
        pattern=REGION_PATTERN,
        max_length=REGION_MAX_LENGTH,
        description="Region name chosen by you: lowercase letters, digits and hyphens",
        examples=["lisboa"],
    ),
]
CSV_REQUEST_BODY = {
    "requestBody": {
        "required": True,
        "description": "UTF-8 CSV with longitude, latitude (WGS84) and height_m, up to 2 MB",
        "content": {
            "text/csv": {
                "schema": {"type": "string"},
                "example": "longitude,latitude,height_m\n-9.1393,38.7110,18.5\n",
            }
        },
    }
}


class RegionalDataList(BaseModel):
    """Página de conjuntos de medições, do mais recente para o mais antigo."""

    items: list[RegionalDatasetInfo]
    limit: int
    offset: int


@router.post(
    "/{region}",
    status_code=status.HTTP_201_CREATED,
    summary="Upload measured building heights",
    openapi_extra=CSV_REQUEST_BODY,
    dependencies=[rate_limit("heavy")],
)
async def upload(region: Region, request: Request, user_id: CurrentUserId) -> RegionalDataset:
    """Guarda medições de altura de edifícios de uma região, enviadas em CSV no corpo do pedido.

    Só as colunas ``longitude``, ``latitude`` e ``height_m`` são guardadas.

    Raises:
        HTTPException: 413 acima de 2 MB; 422 se o CSV tiver colunas em falta ou linhas inválidas.
    """
    body = await read_limited_body(request, MAX_CSV_BYTES, "CSV file too large")
    try:
        return await run_in_threadpool(RegionalDataRepository(user_id).add, region, body)
    except InvalidRegionalDataError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error


@router.get("", summary="List my regional data")
async def list_datasets(
    user_id: CurrentUserId,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RegionalDataList:
    """Lista os conjuntos de medições do utilizador."""
    items = await run_in_threadpool(RegionalDataRepository(user_id).list_datasets, limit, offset)
    return RegionalDataList(items=items, limit=limit, offset=offset)


@router.delete(
    "/{region}/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete regional data"
)
async def delete_dataset(region: Region, dataset_id: UUID, user_id: CurrentUserId) -> None:
    """Apaga definitivamente um conjunto de medições do utilizador."""
    try:
        await run_in_threadpool(RegionalDataRepository(user_id).delete, region, dataset_id)
    except StoredFileNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Dataset not found") from error
