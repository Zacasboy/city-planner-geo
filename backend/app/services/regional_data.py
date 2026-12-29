"""Alturas de edifícios medidas pelo utilizador, por região (T3.2, PRD F6).

O utilizador envia um CSV com ``longitude``, ``latitude`` (WGS84) e ``height_m``. Só essas três
colunas são guardadas, no bucket privado ``datasets``; as outras são descartadas, para não
guardar dados pessoais por engano. As medições servem para a calibração regional (T3.1).
"""

import csv
import io
import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from backend.app.services.user_storage import UserStorage

BUCKET = "datasets"
FOLDER = "regional-heights"
CSV_SUFFIX = ".csv"
NAME_SEPARATOR = "__"
REGION_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
REGION_MAX_LENGTH = 40
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_ROWS = 20_000
MIN_ROWS = 5
MAX_REPORTED_ERRORS = 5
MIN_HEIGHT_M = 1.0
MAX_HEIGHT_M = 500.0
MAX_LONGITUDE = 180.0
MAX_LATITUDE = 90.0
COLUMNS = ("longitude", "latitude", "height_m")


class InvalidRegionalDataError(ValueError):
    """O CSV não pode ser usado; a mensagem diz porquê e em que linhas."""


@dataclass(frozen=True)
class Measurement:
    """Altura medida de um edifício, num ponto dentro da sua pegada (WGS84)."""

    longitude: float
    latitude: float
    height_m: float


class RegionalDatasetInfo(BaseModel):
    """Um conjunto de medições guardado."""

    dataset_id: uuid.UUID
    region: str
    created_at: datetime | None = None
    size_bytes: int | None = None


class RegionalDataset(RegionalDatasetInfo):
    """Resumo devolvido depois de guardar as medições."""

    measurements: int
    min_height_m: float
    mean_height_m: float
    max_height_m: float
    bounds: tuple[float, float, float, float] = Field(description="West, south, east, north")


def _number(text: str | None, decimal_comma: bool) -> float:
    value = float((text or "").strip().replace(",", ".") if decimal_comma else (text or ""))
    if not math.isfinite(value):
        raise ValueError("not a finite number")
    return value


def _measurement(row: dict[str, str | None], decimal_comma: bool) -> Measurement:
    longitude, latitude, height_m = (_number(row.get(name), decimal_comma) for name in COLUMNS)
    if abs(longitude) > MAX_LONGITUDE or abs(latitude) > MAX_LATITUDE:
        raise ValueError("coordinates are not WGS84 degrees")
    if not MIN_HEIGHT_M <= height_m <= MAX_HEIGHT_M:
        raise ValueError(f"height_m must be between {MIN_HEIGHT_M:g} and {MAX_HEIGHT_M:g} m")
    return Measurement(longitude, latitude, height_m)


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InvalidRegionalDataError("The file is not UTF-8 text.") from error


def parse_measurements(content: bytes) -> list[Measurement]:
    """Lê e valida o CSV de medições.

    Aceita ``,`` ou ``;`` como separador; com ``;`` os números podem ter vírgula decimal.

    Raises:
        InvalidRegionalDataError: Se faltar uma coluna, houver linhas inválidas ou o número de
            medições estiver fora dos limites.
    """
    text = _decode(content)
    header = text.split("\n", 1)[0]
    semicolon = ";" in header
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if semicolon else ",")
    reader.fieldnames = [name.strip().lower() for name in reader.fieldnames or []]
    missing = [name for name in COLUMNS if name not in reader.fieldnames]
    if missing:
        raise InvalidRegionalDataError(f"Missing columns: {', '.join(missing)}.")
    measurements: list[Measurement] = []
    errors: list[str] = []
    try:
        for row in reader:
            try:
                measurements.append(_measurement(row, semicolon))
            except ValueError as error:
                errors.append(f"line {reader.line_num}: {error}")
            if len(errors) == MAX_REPORTED_ERRORS or len(measurements) > MAX_ROWS:
                break
    except csv.Error as error:
        raise InvalidRegionalDataError(f"The CSV cannot be read: {error}.") from error
    if errors:
        raise InvalidRegionalDataError("Invalid rows: " + "; ".join(errors) + ".")
    if not MIN_ROWS <= len(measurements) <= MAX_ROWS:
        raise InvalidRegionalDataError(f"Send between {MIN_ROWS} and {MAX_ROWS} measurements.")
    return measurements


def to_csv(measurements: list[Measurement]) -> bytes:
    """CSV normalizado (vírgula, ponto decimal), só com as três colunas usadas."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows((m.longitude, m.latitude, m.height_m) for m in measurements)
    return output.getvalue().encode()


def bounds_of(measurements: list[Measurement]) -> tuple[float, float, float, float]:
    """Caixa (oeste, sul, este, norte) que contém as medições."""
    longitudes = [m.longitude for m in measurements]
    latitudes = [m.latitude for m in measurements]
    return min(longitudes), min(latitudes), max(longitudes), max(latitudes)


def _file_name(region: str, dataset_id: uuid.UUID) -> str:
    return f"{region}{NAME_SEPARATOR}{dataset_id}{CSV_SUFFIX}"


def _parse_entry(entry: dict[str, Any]) -> RegionalDatasetInfo | None:
    region, separator, rest = str(entry.get("name", "")).partition(NAME_SEPARATOR)
    if not separator or not rest.endswith(CSV_SUFFIX):
        return None
    try:
        dataset_id = uuid.UUID(rest.removesuffix(CSV_SUFFIX))
    except ValueError:
        return None
    size = (entry.get("metadata") or {}).get("size")
    return RegionalDatasetInfo(
        dataset_id=dataset_id, region=region, created_at=entry.get("created_at"), size_bytes=size
    )


class RegionalDataRepository:
    """Conjuntos de medições de um utilizador."""

    def __init__(self, user_id: str) -> None:
        """Limita o acesso à pasta do utilizador."""
        self._storage = UserStorage(BUCKET, user_id, FOLDER)

    def add(self, region: str, content: bytes) -> RegionalDataset:
        """Valida e guarda um CSV de medições de uma região.

        Raises:
            InvalidRegionalDataError: Se o CSV não for utilizável.
        """
        measurements = parse_measurements(content)
        dataset_id = uuid.uuid4()
        stored = to_csv(measurements)
        self._storage.save(_file_name(region, dataset_id), stored, "text/csv")
        heights = [m.height_m for m in measurements]
        return RegionalDataset(
            dataset_id=dataset_id,
            region=region,
            created_at=datetime.now(UTC),
            size_bytes=len(stored),
            measurements=len(measurements),
            min_height_m=min(heights),
            mean_height_m=round(sum(heights) / len(heights), 2),
            max_height_m=max(heights),
            bounds=bounds_of(measurements),
        )

    def list_datasets(self, limit: int, offset: int) -> list[RegionalDatasetInfo]:
        """Conjuntos guardados, do mais recente para o mais antigo."""
        parsed = (_parse_entry(entry) for entry in self._storage.entries(limit, offset))
        return [item for item in parsed if item is not None]

    def load(self, region: str, dataset_id: uuid.UUID) -> list[Measurement]:
        """Lê as medições de um conjunto (``StoredFileNotFoundError`` se não existir)."""
        return parse_measurements(self._storage.read(_file_name(region, dataset_id)))

    def delete(self, region: str, dataset_id: uuid.UUID) -> None:
        """Apaga um conjunto (``StoredFileNotFoundError`` se não existir)."""
        self._storage.delete(_file_name(region, dataset_id))
