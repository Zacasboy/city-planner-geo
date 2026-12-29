"""Calibrações regionais guardadas e a sua aplicação aos edifícios (T3.1).

Cada calibração aceite é um JSON versionado em ``models/<user_id>/gba-heights/<região>/<versão>/``
(Rules, ML: ``{dataset}/{region}/{version}``). Uma versão nunca é alterada; vale a mais recente.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field
from shapely.geometry import Polygon, box

from backend.app.services import gba_source, regional_data
from backend.app.services.geo_area import WGS84_GEOD
from backend.app.services.height_calibration import (
    CalibrationFit,
    apply_correction,
    fit_calibration,
    match_estimates,
)
from backend.app.services.regional_data import RegionalDataRepository
from backend.app.services.user_storage import StoredFileNotFoundError, UserStorage

BUCKET = "models"
FOLDER = "gba-heights"
FILE_NAME = "calibration.json"
VERSION_FORMAT = "%Y%m%dT%H%M%S%fZ"
MAX_REGION_KM2 = 400
M2_PER_KM2 = 1_000_000

Building = dict[str, Any]


class CalibrationRequest(BaseModel):
    """Conjunto de medições a usar."""

    region: str = Field(
        pattern=regional_data.REGION_PATTERN, max_length=regional_data.REGION_MAX_LENGTH
    )
    dataset_id: UUID


class Calibration(CalibrationFit):
    """Uma calibração de uma região."""

    region: str
    version: str | None = Field(description="Null if the calibration was not accepted or saved")
    dataset_id: UUID
    base_model: str = gba_source.ATTRIBUTION
    bounds: tuple[float, float, float, float] = Field(description="West, south, east, north")
    created_at: datetime


def _read_estimates(bounds: tuple[float, float, float, float]) -> list[Any]:
    area_km2 = abs(WGS84_GEOD.geometry_area_perimeter(box(*bounds))[0]) / M2_PER_KM2
    if area_km2 > MAX_REGION_KM2:
        raise ValueError(
            f"The measurements spread over {area_km2:.0f} km²; the limit is {MAX_REGION_KM2} km². "
            "Split them into smaller regions."
        )
    tables = (gba_source.read_tile(tile, bounds) for tile in gba_source.tiles_for_bbox(*bounds))
    return [table for table in tables if table is not None]


class CalibrationService:
    """Cria, lista e lê as calibrações de um utilizador."""

    def __init__(self, user_id: str) -> None:
        """Limita o acesso às pastas do utilizador."""
        self._datasets = RegionalDataRepository(user_id)
        self._storage = UserStorage(BUCKET, user_id, FOLDER)

    def create(self, request: CalibrationRequest) -> Calibration:
        """Ajusta uma calibração e guarda-a se reduzir o erro.

        Raises:
            StoredFileNotFoundError: Se o conjunto de medições não existir.
            ValueError: Se as medições forem poucas ou estiverem demasiado espalhadas.
            BuildingSourceError: Se o GlobalBuildingAtlas não puder ser lido.
        """
        measurements = self._datasets.load(request.region, request.dataset_id)
        bounds = regional_data.bounds_of(measurements)
        fit = fit_calibration(*match_estimates(measurements, _read_estimates(bounds)))
        now = datetime.now(UTC)
        calibration = Calibration(
            **fit.model_dump(),
            region=request.region,
            version=now.strftime(VERSION_FORMAT) if fit.accepted else None,
            dataset_id=request.dataset_id,
            bounds=bounds,
            created_at=now,
        )
        if calibration.version:
            path = f"{request.region}/{calibration.version}/{FILE_NAME}"
            content = calibration.model_dump_json(indent=2).encode()
            self._storage.save(path, content, "application/json")
        return calibration

    def latest(self, region: str) -> Calibration:
        """Versão mais recente de uma região (``StoredFileNotFoundError`` se não houver)."""
        versions = self._storage.entries(1, subfolder=region, sort_by="name")
        if not versions:
            raise StoredFileNotFoundError(region)
        content = self._storage.read(f"{region}/{versions[0]['name']}/{FILE_NAME}")
        return Calibration.model_validate_json(content)

    def list_latest(self, limit: int, offset: int) -> list[Calibration]:
        """Calibração em vigor de cada região."""
        regions = self._storage.entries(limit, offset, sort_by="name")
        return [self.latest(entry["name"]) for entry in regions if entry.get("id") is None]


def calibrate_buildings(buildings: list[Building], calibration: Calibration) -> int:
    """Corrige as alturas estimadas dos edifícios, no local; as conhecidas não mudam.

    Returns:
        O número de edifícios corrigidos.
    """
    estimated = [b for b in buildings if b.get("height_source") == gba_source.HEIGHT_SOURCE_GBA]
    for building in estimated:
        height = apply_correction(building["height_m"], calibration.slope, calibration.intercept_m)
        gba_source.set_height(building, float(height))
    return len(estimated)


def calibration_details(
    calibration: Calibration, area: Polygon, corrected: int
) -> tuple[dict[str, Any], list[str]]:
    """Resumo da calibração usada e notas para a resposta da morfologia.

    Args:
        calibration: Calibração aplicada.
        area: Área analisada, em WGS84.
        corrected: Edifícios com a altura corrigida.
    """
    summary = {
        "region": calibration.region,
        "version": calibration.version,
        "buildings_corrected": corrected,
        "rmse_before_m": calibration.rmse_before_m,
        "rmse_after_m": calibration.rmse_after_m,
    }
    notes = [
        f"Estimated heights were adjusted with your '{calibration.region}' calibration "
        f"({calibration.pairs} measurements; cross-validated error {calibration.rmse_after_m:.1f} "
        f"m instead of {calibration.rmse_before_m:.1f} m). They remain estimates."
    ]
    if not box(*calibration.bounds).covers(area):
        notes.append("Part of the area is outside the region where the heights were measured.")
    return summary, notes
