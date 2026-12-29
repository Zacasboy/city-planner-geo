"""Alturas estimadas do GlobalBuildingAtlas (GBA) para completar o OpenBuildingMap.

Dados: GlobalBuildingAtlas LoD1 (Zhu et al., TUM, 2025), licença CC BY-NC 4.0 — **uso não
comercial**. Distribuído em Parquet por tiles de 5°x5° (conversão do Source Cooperative), com
geometria, ``height`` em metros (-999 = sem dados) e ``bbox``. As alturas são estimativas de um
modelo de deep learning, não medições: ficam sempre identificadas como tal.

Cada edifício do OpenBuildingMap sem altura recebe a altura do polígono do GBA que contém o
seu centroide; se nenhum o contiver (os dois conjuntos nunca coincidem ao metro), recebe a do
polígono que mais se sobrepõe à sua pegada, desde que a sobreposição seja relevante.
"""

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.fs as pafs
import shapely
from pyproj import Transformer
from shapely.geometry import Polygon

from backend.app.services.geo_utils import TM06_EPSG, WGS84_EPSG
from backend.app.services.obm_source import (
    MAX_LONGITUDE_DEGREES,
    S3_REGION,
    Building,
    BuildingSourceError,
    _bbox_filter,
    fetch_buildings,
)

logger = logging.getLogger(__name__)

DATASET_PATH = "us-west-2.opendata.source.coop/tge-labs/globalbuildingatlas-lod1"
TILE_DEGREES = 5
COLUMNS = ["geometry", "height", "bbox"]
NO_DATA_HEIGHT = -999.0
METERS_PER_FLOOR = 3.0
MIN_OVERLAP_FRACTION = 0.3
BOUNDARY_MARGIN_DEGREES = 0.0005  # ~50 m: pegadas na fronteira tocam polígonos fora da área
HEIGHT_SOURCE_OBM = "obm"
HEIGHT_SOURCE_GBA = "gba_estimate"
MISSING_PREFIX = "gba:"
ATTRIBUTION = "GlobalBuildingAtlas LoD1 (Zhu et al., 2025), CC BY-NC 4.0, non-commercial use only"
UNAVAILABLE = f"{MISSING_PREFIX}unavailable"


def _tile_label(west: int, north: int) -> str:
    east, south = west + TILE_DEGREES, north - TILE_DEGREES

    def lon(value: int) -> str:
        return f"{'e' if value >= 0 else 'w'}{abs(value):03d}"

    def lat(value: int) -> str:
        return f"{'n' if value >= 0 else 's'}{abs(value):02d}"

    return f"{lon(west)}_{lat(north)}_{lon(east)}_{lat(south)}"


def tiles_for_bbox(west: float, south: float, east: float, north: float) -> list[str]:
    """Nomes (sem extensão) dos tiles de 5°x5° que cobrem uma caixa em WGS84 (lon/lat)."""
    first_west = math.floor(west / TILE_DEGREES) * TILE_DEGREES
    last_west = math.floor(east / TILE_DEGREES) * TILE_DEGREES
    first_north = math.ceil(north / TILE_DEGREES) * TILE_DEGREES
    last_north = math.ceil(south / TILE_DEGREES) * TILE_DEGREES
    return [
        _tile_label(tile_west, tile_north)
        for tile_west in range(first_west, last_west + 1, TILE_DEGREES)
        for tile_north in range(first_north, last_north - 1, -TILE_DEGREES)
    ]


def read_tile(
    tile: str,
    bounds: tuple[float, float, float, float],
    filesystem: Any = None,
    dataset_path: str = DATASET_PATH,
) -> pa.Table | None:
    """Lê as linhas de um tile cuja caixa interseta ``bounds`` (lon/lat).

    Returns:
        A tabela com ``geometry``, ``height`` e ``bbox``, ou None se o tile não existir.

    Raises:
        BuildingSourceError: Se o ficheiro existir mas não puder ser lido ou tiver outra projeção.
    """
    filesystem = filesystem or pafs.S3FileSystem(anonymous=True, region=S3_REGION)
    path = f"{dataset_path}/{tile}.parquet"
    try:
        dataset = ds.dataset(path, filesystem=filesystem, format="parquet")
        table = dataset.to_table(columns=COLUMNS, filter=_bbox_filter(*bounds))
    except FileNotFoundError:
        return None
    except (OSError, pa.ArrowException, KeyError, ValueError) as exc:
        raise BuildingSourceError(f"Could not read GlobalBuildingAtlas tile {tile}") from exc
    if table.num_rows:
        longitudes = table["bbox"].combine_chunks().field("xmin").to_pylist()
        if max(abs(value) for value in longitudes) > MAX_LONGITUDE_DEGREES:
            raise BuildingSourceError(f"GlobalBuildingAtlas tile {tile} is not in WGS84 degrees")
    return table


def valid_heights(table: pa.Table) -> tuple[list[Any], np.ndarray]:
    """Geometrias (WGS84) e alturas dos polígonos com altura válida."""
    geometries = shapely.from_wkb(table["geometry"].to_pylist())
    heights = np.array(table["height"].to_numpy(zero_copy_only=False), dtype=float)
    keep = (
        ~np.isnan(heights)
        & (heights > 0)
        & (heights != NO_DATA_HEIGHT)
        & ~shapely.is_empty(geometries)
        & ~shapely.is_missing(geometries)
    )
    return list(geometries[keep]), heights[keep]


def set_height(building: Building, height_m: float) -> None:
    """Muda a altura de um edifício e o que depende dela (pisos e área bruta), no local."""
    floors = max(1, round(height_m / METERS_PER_FLOOR))
    building["height_m"] = height_m
    building["floors"] = floors
    building["area_m2"] = building["footprint_m2"] * floors


def _match_heights(
    points: np.ndarray, footprints: np.ndarray, areas_m2: list[float], projected: np.ndarray
) -> tuple[dict[int, int], dict[int, int]]:
    """Posição do edifício → polígono GBA, pelo centroide e (separado) pela maior sobreposição."""
    tree = shapely.STRtree(projected)
    by_centroid: dict[int, int] = {}
    for position, polygon in zip(*tree.query(points, predicate="within"), strict=True):
        by_centroid.setdefault(int(position), int(polygon))
    rest = [i for i in range(len(points)) if i not in by_centroid]
    best: dict[int, tuple[float, int]] = {}
    if rest:
        boxes_index, polygon_index = tree.query(footprints[rest], predicate="intersects")
        for box_position, polygon in zip(boxes_index, polygon_index, strict=True):
            position = rest[int(box_position)]
            overlap = footprints[position].intersection(projected[polygon]).area
            if (
                overlap >= MIN_OVERLAP_FRACTION * areas_m2[position]
                and overlap > best.get(position, (0.0, 0))[0]
            ):
                best[position] = (overlap, int(polygon))
    return by_centroid, {position: polygon for position, (_, polygon) in best.items()}


def apply_gba_heights(
    buildings: list[Building], tables: list[pa.Table], metric_epsg: int = TM06_EPSG
) -> int:
    """Preenche a altura dos edifícios sem ela com a do polígono GBA que os cobre.

    Primeiro tenta o polígono que contém o centroide; sem ele, o de maior sobreposição com uma
    pegada aproximada (quadrado com a mesma área, centrado no centroide). As alturas do
    OpenBuildingMap nunca são substituídas. Altera ``buildings`` no local. Os centroides e as
    áreas dos edifícios estão em ``metric_epsg``.

    Returns:
        O número de edifícios que ganharam uma altura estimada.
    """
    for building in buildings:
        building["height_source"] = HEIGHT_SOURCE_OBM if building["height_m"] is not None else None
    pending = [i for i, b in enumerate(buildings) if b["height_m"] is None]
    if not pending:
        return 0
    to_m = Transformer.from_crs(WGS84_EPSG, metric_epsg, always_xy=True)
    centroids = [buildings[i]["centroid"] for i in pending]
    areas = [float(buildings[i]["footprint_m2"]) for i in pending]
    points = shapely.points(centroids)
    footprints = np.array(
        [
            shapely.box(x - side / 2, y - side / 2, x + side / 2, y + side / 2)
            for (x, y), side in zip(centroids, (math.sqrt(a) for a in areas), strict=True)
        ],
        dtype=object,
    )
    by_centroid: dict[int, float] = {}
    by_overlap: dict[int, float] = {}
    for table in tables:
        geometries, heights = valid_heights(table)
        if not geometries:
            continue
        projected = shapely.transform(
            np.array(geometries, dtype=object),
            lambda coords: np.column_stack(to_m.transform(coords[:, 0], coords[:, 1])),
        )
        projected = shapely.make_valid(projected)
        centroid_hits, overlap_hits = _match_heights(points, footprints, areas, projected)
        for position, polygon in centroid_hits.items():
            by_centroid.setdefault(pending[position], float(heights[polygon]))
        for position, polygon in overlap_hits.items():
            by_overlap.setdefault(pending[position], float(heights[polygon]))
    assigned = {**by_overlap, **by_centroid}
    for index, height in assigned.items():
        set_height(buildings[index], height)
        buildings[index]["height_source"] = HEIGHT_SOURCE_GBA
    return len(assigned)


def _read_tiles(
    polygon_wgs84: Polygon, filesystem: Any, dataset_path: str
) -> tuple[list[pa.Table], list[str]]:
    tables: list[pa.Table] = []
    missing: list[str] = []
    west, south, east, north = polygon_wgs84.bounds
    padded = (
        west - BOUNDARY_MARGIN_DEGREES,
        south - BOUNDARY_MARGIN_DEGREES,
        east + BOUNDARY_MARGIN_DEGREES,
        north + BOUNDARY_MARGIN_DEGREES,
    )
    for tile in tiles_for_bbox(*polygon_wgs84.bounds):
        table = read_tile(tile, padded, filesystem, dataset_path)
        if table is None:
            missing.append(f"{MISSING_PREFIX}{tile}")
        else:
            tables.append(table)
    return tables, missing


def fetch_buildings_with_heights(
    polygon_wgs84: Polygon,
    polygon_m: Polygon,
    metric_epsg: int = TM06_EPSG,
    filesystem: Any = None,
    dataset_path: str = DATASET_PATH,
) -> tuple[list[Building], list[str]]:
    """Edifícios do OpenBuildingMap com as alturas em falta completadas pelo GBA.

    ``polygon_m`` e os edifícios devolvidos estão em ``metric_epsg`` (EPSG:3763 em Portugal
    continental, o fuso UTM da área no resto do mundo).

    Os dois conjuntos são lidos em paralelo. Se o GBA falhar, devolve só o OpenBuildingMap e
    regista ``gba:unavailable`` na lista de tiles em falta: a análise não falha por isso.

    Returns:
        ``(edifícios, tiles em falta)``; os do GBA levam o prefixo ``gba:``.

    Raises:
        BuildingSourceError: Se o OpenBuildingMap não puder ser lido.
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        obm = pool.submit(fetch_buildings, polygon_wgs84, polygon_m, metric_epsg)
        gba = pool.submit(_read_tiles, polygon_wgs84, filesystem, dataset_path)
        buildings, missing = obm.result()
        try:
            tables, gba_missing = gba.result()
        except BuildingSourceError:
            logger.warning("GlobalBuildingAtlas unavailable; heights not completed", exc_info=True)
            tables, gba_missing = [], [UNAVAILABLE]
    apply_gba_heights(buildings, tables, metric_epsg)
    return buildings, [*missing, *gba_missing]
