"""Rotas da calibração regional de alturas (`/calibrations`, T3.1)."""

import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from backend.app.auth import CurrentUserId
from backend.app.rate_limit import rate_limit
from backend.app.services.calibration_service import (
    Calibration,
    CalibrationRequest,
    CalibrationService,
)
from backend.app.services.obm_source import BuildingSourceError
from backend.app.services.user_storage import StoredFileNotFoundError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/calibrations", tags=["calibrations"])

FIT_TIMEOUT_S = 60
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50


class CalibrationList(BaseModel):
    """Calibração em vigor de cada região do utilizador."""

    items: list[Calibration]
    limit: int
    offset: int


async def load_calibration(user_id: str, region: str | None) -> Calibration | None:
    """Calibração em vigor de uma região, ou None se não foi pedida nenhuma.

    Raises:
        HTTPException: 404 se o utilizador não tiver uma calibração nessa região.
    """
    if region is None:
        return None
    try:
        return await run_in_threadpool(CalibrationService(user_id).latest, region)
    except StoredFileNotFoundError as error:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"No calibration for region '{region}'"
        ) from error


@router.post(
    "", summary="Calibrate estimated heights for a region", dependencies=[rate_limit("heavy")]
)
async def create_calibration(request: CalibrationRequest, user_id: CurrentUserId) -> Calibration:
    """Adapta as alturas estimadas (GlobalBuildingAtlas) a uma região com as tuas medições.

    A correção só é guardada (`accepted`, com `version`) se reduzir o erro em medições que não
    entraram no ajuste. Usa-a em `/morphology/analyze` com `calibration_region`.
    """
    work = asyncio.to_thread(CalibrationService(user_id).create, request)
    try:
        return await asyncio.wait_for(work, FIT_TIMEOUT_S)
    except StoredFileNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Dataset not found") from error
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error
    except TimeoutError as error:
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT, detail="Building data source timed out"
        ) from error
    except BuildingSourceError as error:
        logger.error("Calibration source failed: %s", error)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, detail="Building data source unavailable"
        ) from error


@router.get("", summary="List my regional calibrations")
async def list_calibrations(
    user_id: CurrentUserId,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CalibrationList:
    """Lista a calibração em vigor (a versão mais recente) de cada região."""
    items = await run_in_threadpool(CalibrationService(user_id).list_latest, limit, offset)
    return CalibrationList(items=items, limit=limit, offset=offset)
