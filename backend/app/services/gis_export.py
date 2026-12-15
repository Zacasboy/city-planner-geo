"""Exportação de camadas GeoJSON para SIG: GeoJSON, GeoPackage e Shapefile (T3.4).

As camadas chegam em GeoJSON WGS84 (EPSG:4326), como a API as devolve, e saem no mesmo CRS.
A escrita usa GeoPandas com o pyogrio (GDAL incluído na wheel).
"""

import io
import json
import re
import tempfile
import warnings
import zipfile
from pathlib import Path
from typing import Any, Literal, NamedTuple

import geopandas as gpd
from pydantic import BaseModel, Field
from shapely.geometry import shape
from shapely.validation import make_valid

ExportFormat = Literal["geojson", "gpkg", "shp"]
WGS84 = "EPSG:4326"
MAX_LAYERS = 5
MAX_FEATURES = 20_000
LAYER_NAME_PATTERN = r"^[a-z][a-z0-9_]{0,30}$"
DRIVERS = {"geojson": "GeoJSON", "gpkg": "GPKG", "shp": "ESRI Shapefile"}
SHAPEFILE_PARTS = (".shp", ".shx", ".dbf", ".prj", ".cpg")


class ExportRequest(BaseModel):
    """Camadas a exportar: nome da camada → FeatureCollection GeoJSON (EPSG:4326)."""

    layers: dict[str, dict[str, Any]] = Field(
        ...,
        min_length=1,
        max_length=MAX_LAYERS,
        description="Layer name (lowercase, digits, _) to GeoJSON FeatureCollection in EPSG:4326",
    )


class ExportFile(NamedTuple):
    """Ficheiro pronto a descarregar."""

    content: bytes
    media_type: str
    filename: str


def _check_name(name: str) -> None:
    if not re.fullmatch(LAYER_NAME_PATTERN, name):
        raise ValueError(f"Invalid layer name {name!r}: use lowercase letters, digits and _")


def _plain(value: Any) -> Any:
    """Valores simples ficam; listas e objetos passam a texto JSON (os SIG não os aceitam)."""
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return json.dumps(value, ensure_ascii=False)


def _frame(name: str, collection: dict[str, Any]) -> gpd.GeoDataFrame:
    _check_name(name)
    features = collection.get("features") if collection.get("type") == "FeatureCollection" else None
    if not isinstance(features, list) or not features:
        raise ValueError(f"Layer {name!r} must be a non-empty GeoJSON FeatureCollection")
    if len(features) > MAX_FEATURES:
        raise ValueError(f"Layer {name!r} has more than {MAX_FEATURES} features")
    try:
        geometries = [make_valid(shape(f["geometry"])) for f in features]
        rows = [
            {str(k): _plain(v) for k, v in (f.get("properties") or {}).items()} for f in features
        ]
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"Layer {name!r} has an invalid feature: {exc}") from exc
    return gpd.GeoDataFrame(rows, geometry=geometries, crs=WGS84)


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _write_layers(frames: dict[str, gpd.GeoDataFrame], fmt: ExportFormat, folder: Path) -> None:
    # O corte dos nomes de campos a 10 caracteres no Shapefile é esperado e está documentado.
    warnings.filterwarnings("ignore", message=".*(truncated|laundered).*")
    for name, frame in frames.items():
        if fmt == "gpkg":
            frame.to_file(folder / "export.gpkg", layer=name, driver="GPKG", engine="pyogrio")
        else:
            suffix = ".geojson" if fmt == "geojson" else ".shp"
            frame.to_file(
                folder / f"{name}{suffix}", driver=DRIVERS[fmt], engine="pyogrio", encoding="UTF-8"
            )


def export_layers(
    layers: dict[str, dict[str, Any]], fmt: ExportFormat, basename: str
) -> ExportFile:
    """Converte camadas GeoJSON num ficheiro para SIG.

    Args:
        layers: Nome da camada → FeatureCollection em EPSG:4326.
        fmt: ``geojson`` (um ficheiro por camada), ``gpkg`` (todas as camadas num ficheiro) ou
            ``shp`` (um Shapefile por camada; nomes de campos cortados a 10 caracteres).
        basename: Nome base do ficheiro descarregado.

    Returns:
        O conteúdo, o tipo MIME e o nome do ficheiro. GeoJSON com uma só camada sai sem ZIP;
        o resto sai num ZIP, exceto o GeoPackage.

    Raises:
        ValueError: Se uma camada não for uma FeatureCollection válida, ou se um Shapefile
            misturar pontos, linhas e polígonos.
    """
    frames = {name: _frame(name, collection) for name, collection in layers.items()}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        try:
            with warnings.catch_warnings():
                _write_layers(frames, fmt, folder)
        except (ValueError, RuntimeError) as exc:
            raise ValueError(f"Could not write the {fmt} file: {exc}") from exc
        files = {path.name: path.read_bytes() for path in sorted(folder.iterdir())}
    if fmt == "gpkg":
        return ExportFile(
            files["export.gpkg"], "application/geopackage+sqlite3", f"{basename}.gpkg"
        )
    if fmt == "geojson" and len(files) == 1:
        (content,) = files.values()
        return ExportFile(content, "application/geo+json", f"{basename}.geojson")
    return ExportFile(_zip(files), "application/zip", f"{basename}_{fmt}.zip")
