"""Leitura da cobertura do solo ESA WorldCover 2021 (v200) em qualquer país.

Dados: 10 m, 11 classes, CC BY 4.0, Cloud Optimized GeoTIFF em EPSG:4326 com tiles de 3°×3°
num bucket S3 público. Só são lidos por HTTP (``Range``) os blocos que a área toca. Os tiles sem
terra não existem no bucket (HTTP 404): os seus píxeis contam como sem dados.
"""

import math
import os
from collections.abc import Iterator

import numpy as np
import rasterio
from affine import Affine
from numpy.typing import NDArray
from rasterio.errors import RasterioIOError
from rasterio.features import geometry_mask
from rasterio.windows import Window
from shapely.geometry.base import BaseGeometry

BASE_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"
FILE_TEMPLATE = "ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
TILE_SIZE_DEG = 3
PIXELS_PER_DEG = 12_000
TILE_PIXELS = TILE_SIZE_DEG * PIXELS_PER_DEG
MAX_WINDOW_PIXELS = 10_000_000
NO_DATA = 0
CODE_COUNT = 256  # valores possíveis de um raster uint8
NOT_FOUND_MARKER = "404"
CLASS_NAMES = {
    10: "tree_cover",
    20: "shrubland",
    30: "grassland",
    40: "cropland",
    50: "built_up",
    60: "bare_sparse_vegetation",
    70: "snow_ice",
    80: "permanent_water",
    90: "herbaceous_wetland",
    95: "mangroves",
    100: "moss_lichen",
}
GDAL_OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_TIMEOUT": "30",
    "GDAL_HTTP_MAX_RETRY": "3",
    "GDAL_HTTP_RETRY_DELAY": "1",
}


class LandCoverSourceError(RuntimeError):
    """A fonte de cobertura do solo não pôde ser lida."""


def tile_name(west: int, south: int) -> str:
    """Nome de um tile a partir do seu canto sudoeste (ex.: ``S09E012``)."""
    latitude = f"{'N' if south >= 0 else 'S'}{abs(south):02d}"
    longitude = f"{'E' if west >= 0 else 'W'}{abs(west):03d}"
    return latitude + longitude


def tile_url(tile: str) -> str:
    """Caminho GDAL (``/vsicurl/``) de um tile; a base pode vir do ambiente."""
    base = os.getenv("WORLDCOVER_BASE_URL", BASE_URL).rstrip("/")
    return f"/vsicurl/{base}/{FILE_TEMPLATE.format(tile=tile)}"


def window_pixels(area: BaseGeometry) -> int:
    """Número aproximado de píxeis de 10 m na caixa envolvente de uma área em WGS84."""
    west, south, east, north = area.bounds
    return math.ceil((east - west) * PIXELS_PER_DEG) * math.ceil((north - south) * PIXELS_PER_DEG)


def _tiles(area: BaseGeometry) -> Iterator[tuple[int, int]]:
    west, south, east, north = (math.floor(v / TILE_SIZE_DEG) for v in area.bounds)
    for column in range(west, east + 1):
        for row in range(south, north + 1):
            yield column * TILE_SIZE_DEG, row * TILE_SIZE_DEG


def _tile_window(area: BaseGeometry, west: int, south: int) -> Window:
    min_x, min_y, max_x, max_y = area.bounds
    north = south + TILE_SIZE_DEG
    left = max(0, math.floor((min_x - west) * PIXELS_PER_DEG))
    top = max(0, math.floor((north - max_y) * PIXELS_PER_DEG))
    top = min(top, TILE_PIXELS - 1)
    right = min(TILE_PIXELS, math.floor((max_x - west) * PIXELS_PER_DEG) + 1)
    bottom = min(TILE_PIXELS, math.floor((north - min_y) * PIXELS_PER_DEG) + 1)
    return Window(left, top, right - left, bottom - top)


def _read_window(url: str, window: Window) -> NDArray[np.uint8]:
    try:
        with rasterio.Env(**GDAL_OPTIONS), rasterio.open(url) as dataset:
            values: NDArray[np.uint8] = dataset.read(1, window=window)
            return values
    except RasterioIOError as exc:
        if NOT_FOUND_MARKER in str(exc):
            return np.full((window.height, window.width), NO_DATA, dtype=np.uint8)
        raise LandCoverSourceError("Could not read ESA WorldCover") from exc


def _tile_counts(area: BaseGeometry, west: int, south: int, all_touched: bool) -> NDArray[np.int64]:
    window = _tile_window(area, west, south)
    step = 1 / PIXELS_PER_DEG
    origin = Affine(step, 0, west, 0, -step, south + TILE_SIZE_DEG)
    transform = origin @ Affine.translation(window.col_off, window.row_off)
    shape = (window.height, window.width)
    inside = geometry_mask([area], shape, transform, all_touched=all_touched, invert=True)
    if not inside.any():
        return np.zeros(CODE_COUNT, dtype=np.int64)
    values = _read_window(tile_url(tile_name(west, south)), window)
    return np.bincount(values[inside], minlength=CODE_COUNT)


def count_classes(area: BaseGeometry) -> dict[int, int]:
    """Conta os píxeis de cada classe WorldCover dentro de uma área.

    Args:
        area: Polygon ou MultiPolygon em EPSG:4326 (lon, lat).

    Returns:
        Píxeis por código de classe; ``NO_DATA`` (0) junta o mar e o que não tem cobertura.

    Raises:
        ValueError: Se a caixa envolvente tiver mais de ``MAX_WINDOW_PIXELS`` píxeis.
        LandCoverSourceError: Se um tile existente não puder ser lido.
    """
    if window_pixels(area) > MAX_WINDOW_PIXELS:
        raise ValueError("A área é demasiado extensa para a análise de cobertura do solo.")
    counts = np.zeros(CODE_COUNT, dtype=np.int64)
    for all_touched in (False, True):  # um lote menor do que um píxel conta os que toca
        for west, south in _tiles(area):
            counts += _tile_counts(area, west, south, all_touched)
        if counts.any():
            break
    return {int(code): int(counts[code]) for code in np.flatnonzero(counts)}
