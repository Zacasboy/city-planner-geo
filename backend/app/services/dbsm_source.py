"""Leitura de edifícios do EU Digital Building Stock Model (DBSM R2025, JRC).

Dados: DBSM R2025 (Martínez et al., JRC, 2025), (c) União Europeia, CC BY 4.0; inclui dados do
OpenStreetMap e do EUBUCCO sob ODbL v1.0 — citar sempre as duas licenças. Um GeoPackage por
país (EPSG:3035), servido por HTTP com pedidos de intervalo (``Range``).

O ficheiro tem um índice R-tree, mas com o nome antigo da camada
(``rtree_dbsm-<país>-pvpotential-R2025_geom``), por isso o GDAL não o usa num filtro ``bbox``
normal e lê o ficheiro inteiro (~3 GB). Consultamos a R-tree diretamente em SQL: só são lidas
as páginas do índice e dos edifícios da área.

Atributos usados (nomes lidos do próprio ficheiro, versão de 2025-11-24): ``height`` em metros,
``use`` (1 = residencial, 2 = não residencial) e ``source`` (osm, eub, msb).
"""

import logging
import os
from functools import lru_cache
from typing import Any

import numpy as np
import pyogrio
import shapely
from pyogrio.errors import DataLayerError, DataSourceError
from pyproj import Transformer
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from backend.app.services.geo_utils import TM06_EPSG, WGS84_EPSG
from backend.app.services.obm_source import Building, BuildingSourceError, _footprint_ring

logger = logging.getLogger(__name__)

BASE_URL = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/public/JRC-OpenData/DBSM/DBSM_Europe_R2025/per-country"
)
COUNTRY_FILES = {"PT": "dbsm-portugal-R2025.gpkg"}
DEFAULT_COUNTRY = "PT"
DBSM_EPSG = 3035
METERS_PER_FLOOR = 3.0
RESIDENTIAL_USE = 1
RESIDENTIAL_TYPE = "residential"
NON_RESIDENTIAL_TYPE = "other_or_unknown"
SUPPORTED_GEOMETRIES = ("Polygon", "MultiPolygon")
COLUMNS = ("height", "use", "source")
FID_ALIAS = "dbsm_fid"
ATTRIBUTION = (
    "DBSM R2025: EU Digital Building Stock Model (Martínez et al., JRC, 2025), "
    "© European Union, CC BY 4.0; contains OpenStreetMap and EUBUCCO data, ODbL v1.0"
)
GDAL_HTTP_OPTIONS = {
    "GDAL_HTTP_TIMEOUT": "30",
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "1",
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".gpkg",
}


def dataset_url(country: str = DEFAULT_COUNTRY) -> str:
    """Caminho GDAL (``/vsicurl/``) do GeoPackage de um país; a base pode vir do ambiente."""
    base = os.getenv("DBSM_BASE_URL", BASE_URL).rstrip("/")
    return f"/vsicurl/{base}/{COUNTRY_FILES[country]}"


def _read_sql(url: str, sql: str, with_geometry: bool) -> Any:
    try:
        return pyogrio.read_dataframe(
            url, sql=sql, sql_dialect="SQLITE", read_geometry=with_geometry
        )
    except (DataSourceError, DataLayerError, OSError) as exc:
        raise BuildingSourceError("Could not read the DBSM GeoPackage") from exc


@lru_cache(maxsize=len(COUNTRY_FILES) * 2)
def _layout(url: str) -> tuple[str, str]:
    """Nome da camada de edifícios e da sua R-tree (o nome da R-tree não segue o da camada)."""
    pyogrio.set_gdal_config_options(GDAL_HTTP_OPTIONS)
    sql = (
        "SELECT g.table_name AS layer, "
        "(SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name LIKE 'rtree\\_%\\_geom' ESCAPE '\\' LIMIT 1) AS rtree "
        "FROM gpkg_geometry_columns g LIMIT 1"
    )
    frame = _read_sql(url, sql, with_geometry=False)
    if frame.empty or not frame.loc[0, "rtree"]:
        raise BuildingSourceError("DBSM GeoPackage has no spatial index")
    return str(frame.loc[0, "layer"]), str(frame.loc[0, "rtree"])


def _bbox_3035(polygon_wgs84: Polygon) -> tuple[float, float, float, float]:
    to_3035 = Transformer.from_crs(WGS84_EPSG, DBSM_EPSG, always_xy=True)
    return to_3035.transform_bounds(*polygon_wgs84.bounds)


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _read_bbox(url: str, bbox: tuple[float, float, float, float]) -> Any:
    layer, rtree = _layout(url)
    west, south, east, north = (float(v) for v in bbox)
    columns = ", ".join(f"f.{_quote(name)}" for name in COLUMNS)
    # O GDAL não aceita parâmetros em SQL; os nomes vêm do ficheiro (citados) e os limites
    # são floats calculados aqui, nunca texto do pedido.
    sql = (
        f"SELECT f.fid AS {FID_ALIAS}, {columns}, f.geom FROM {_quote(layer)} f "  # noqa: S608
        f"WHERE f.fid IN (SELECT id FROM {_quote(rtree)} WHERE maxx >= {west} "
        f"AND minx <= {east} AND maxy >= {south} AND miny <= {north})"
    )
    return _read_sql(url, sql, with_geometry=True)


def read_area(url: str, polygon_wgs84: Polygon) -> Any:
    """Lê (via R-tree) os edifícios cuja caixa interseta a da área; devolve um GeoDataFrame."""
    return _read_bbox(url, _bbox_3035(polygon_wgs84))


def _floors(height_m: float | None) -> int | None:
    if height_m is None or not height_m > 0:
        return None
    return max(1, round(height_m / METERS_PER_FLOOR))


def _row_to_building(
    row: dict[str, Any], geometry_m: BaseGeometry, polygon_m: Polygon
) -> Building | None:
    centroid = geometry_m.centroid
    if not polygon_m.contains(centroid):
        return None
    height = row.get("height")
    height_m = float(height) if height is not None and height > 0 else None
    floors = _floors(height_m)
    footprint_m2 = geometry_m.area
    return {
        "id": f"dbsm:{row[FID_ALIAS]}",
        "centroid": [centroid.x, centroid.y],
        "footprint_m2": footprint_m2,
        "area_m2": footprint_m2 * (floors or 1),
        "height_m": height_m,
        "floors": floors,
        "building_type": (
            RESIDENTIAL_TYPE if row.get("use") == RESIDENTIAL_USE else NON_RESIDENTIAL_TYPE
        ),
        "dbsm_use": row.get("use"),
        "source": f"dbsm/{row.get('source')}",
        "footprint_m": _footprint_ring(geometry_m),
    }


def frame_to_buildings(frame: Any, polygon_m: Polygon) -> list[Building]:
    """Converte as linhas do DBSM em edifícios cujo centroide está dentro de ``polygon_m``."""
    to_m = Transformer.from_crs(DBSM_EPSG, TM06_EPSG, always_xy=True)
    names = [FID_ALIAS, *COLUMNS]
    rows = frame[names].astype(object).where(frame[names].notna(), None)
    buildings: list[Building] = []
    for row, geometry in zip(rows.to_dict("records"), frame.geometry, strict=True):
        if geometry is None or geometry.is_empty or geometry.geom_type not in SUPPORTED_GEOMETRIES:
            continue
        geometry_m = shapely.transform(
            geometry, lambda xy: np.column_stack(to_m.transform(xy[:, 0], xy[:, 1]))
        )
        building = _row_to_building(row, geometry_m, polygon_m)
        if building is not None:
            buildings.append(building)
    return buildings


def fetch_buildings(
    polygon_wgs84: Polygon, polygon_m: Polygon, url: str | None = None
) -> tuple[list[Building], list[str]]:
    """Lê os edifícios do DBSM dentro de uma área.

    Args:
        polygon_wgs84: Área em EPSG:4326 (lon, lat), usada para a consulta à R-tree.
        polygon_m: A mesma área em EPSG:3763 (metros), usada para áreas e contenção.
        url: Caminho GDAL do GeoPackage (por omissão, o de Portugal no servidor da JRC).

    Returns:
        ``(edifícios, [])`` — o DBSM é um ficheiro por país, sem tiles em falta.

    Raises:
        BuildingSourceError: Se o ficheiro não puder ser lido.
    """
    frame = read_area(url or dataset_url(), polygon_wgs84)
    return frame_to_buildings(frame, polygon_m), []
