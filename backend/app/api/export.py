"""Rota de exportação para SIG (T3.4): ``POST /export/{fmt}``."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import Response

from backend.app.services.gis_export import ExportFormat, ExportRequest, export_layers

router = APIRouter(prefix="/export", tags=["export"])

BASENAME_PATTERN = r"^[A-Za-z0-9_-]{1,60}$"


@router.post(
    "/{fmt}",
    summary="Export GeoJSON layers for GIS",
    response_class=Response,
    responses={
        status.HTTP_200_OK: {
            "content": {
                "application/geo+json": {},
                "application/geopackage+sqlite3": {},
                "application/zip": {},
            },
            "description": "The file, as an attachment",
        }
    },
)
async def export_gis(
    fmt: ExportFormat,
    request: ExportRequest,
    basename: Annotated[
        str, Query(pattern=BASENAME_PATTERN, description="File name without extension")
    ] = "city_planner_export",
) -> Response:
    """Converte camadas GeoJSON (EPSG:4326) num ficheiro para QGIS ou ArcGIS.

    ``geojson``: uma camada sai em ``.geojson``, várias num ZIP. ``gpkg``: todas as camadas num
    GeoPackage. ``shp``: um Shapefile por camada num ZIP (nomes de campos com 10 caracteres no
    máximo; uma só família de geometria por camada). Até 5 camadas e 20 000 elementos cada.

    Raises:
        HTTPException: 400 se uma camada for inválida ou não couber no formato pedido.
    """
    try:
        result = await asyncio.to_thread(export_layers, request.layers, fmt, basename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={"Content-Disposition": f'attachment; filename="{result.filename}"'},
    )
