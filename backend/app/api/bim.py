"""Rotas da API de quantidades BIM/IFC (T2.4)."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool

from backend.app.api.uploads import read_limited_body
from backend.app.services import bim_service
from backend.app.services.bim_models import BimQuantitiesResponse

router = APIRouter()

MAX_IFC_BYTES = 25 * 1024 * 1024
IFC_REQUEST_BODY = {
    "requestBody": {
        "required": True,
        "description": "Content of the .ifc file (STEP), up to 25 MB",
        "content": {
            media_type: {"schema": {"type": "string", "format": "binary"}}
            for media_type in ("application/octet-stream", "text/plain")
        },
    }
}


@router.post(
    "/quantities",
    response_model=BimQuantitiesResponse,
    summary="Quantities from an IFC model",
    openapi_extra=IFC_REQUEST_BODY,
)
async def quantities(
    request: Request,
    include_proxies: Annotated[
        bool, Query(description="Add IfcBuildingElementProxy elements to the total")
    ] = False,
) -> BimQuantitiesResponse:
    """Levanta quantidades (volume, área, comprimento) de um modelo IFC enviado no corpo.

    O corpo do pedido é o conteúdo do ficheiro ``.ifc`` (STEP), com o tipo
    ``application/octet-stream`` ou ``text/plain``. Limite: 25 MB. Os
    ``IfcBuildingElementProxy`` ficam fora do total, salvo ``include_proxies=true``.

    Raises:
        HTTPException: 413 se o ficheiro exceder o limite; 422 se não for um IFC legível.
    """
    body = await read_limited_body(request, MAX_IFC_BYTES, "IFC file too large")
    try:
        return await run_in_threadpool(bim_service.extract_quantities, body, include_proxies)
    except bim_service.InvalidIfcError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)) from error
