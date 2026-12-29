"""Calibração regional das alturas estimadas (T3.1, PRD F6 e O5).

O modelo base é o GlobalBuildingAtlas, um modelo de deep learning global. A adaptação à região
corrige a sua saída (``altura = declive × estimativa + ordenada``) com alturas medidas pelo
utilizador: com algumas dezenas de medições não se treina uma rede, e a correção linear é
explicável e verificável. O erro indicado vem de validação cruzada por blocos de terreno, para
que edifícios vizinhos não estejam ao mesmo tempo no treino e na validação. Uma calibração que
não reduza esse erro não é aceite.
"""

from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import pyarrow as pa
import shapely
from pydantic import BaseModel, Field

from backend.app.services.gba_source import valid_heights
from backend.app.services.regional_data import Measurement

SEED = 42
FOLDS = 5
MIN_PAIRS = 30
BLOCK_DEGREES = 0.0025  # ~250 m
MIN_CALIBRATED_HEIGHT_M = 2.0
METRIC_DECIMALS = 3
COEFFICIENT_DECIMALS = 5
Array = npt.NDArray[np.float64]
Method = Literal["offset", "linear"]


class NotEnoughPairsError(ValueError):
    """Poucas medições coincidem com edifícios que têm uma altura estimada."""


class CalibrationFit(BaseModel):
    """Correção ajustada e o seu erro em medições que não entraram no ajuste."""

    method: Method
    slope: float
    intercept_m: float
    pairs: int = Field(description="Measurements matched to an estimated building height")
    rmse_before_m: float = Field(description="Error of the original estimates")
    rmse_after_m: float = Field(description="Cross-validated error after the correction")
    bias_before_m: float = Field(description="Mean of estimate minus measurement")
    validation: str
    accepted: bool = Field(description="True only if the correction reduces the error")
    estimate_range_m: tuple[float, float] = Field(description="Estimates seen in the fit")


def match_estimates(
    measurements: list[Measurement], tables: list[pa.Table]
) -> tuple[Array, Array, Array]:
    """Junta cada medição à estimativa do polígono do GBA que contém o ponto.

    Vários pontos no mesmo polígono contam como uma só medição (a mediana).

    Returns:
        ``(estimativas, medições, pontos [lon, lat])``.
    """
    coordinates = np.array([(m.longitude, m.latitude) for m in measurements])
    points = shapely.points(coordinates)
    estimates, measured, places = [], [], []
    for table in tables:
        geometries, heights = valid_heights(table)
        if not geometries:
            continue
        by_polygon: dict[int, list[int]] = {}
        tree = shapely.STRtree(geometries)
        for point, polygon in zip(*tree.query(points, predicate="within"), strict=True):
            by_polygon.setdefault(int(polygon), []).append(int(point))
        for polygon, indexes in by_polygon.items():
            estimates.append(float(heights[polygon]))
            measured.append(float(np.median([measurements[i].height_m for i in indexes])))
            places.append(coordinates[indexes[0]])
    return np.array(estimates), np.array(measured), np.array(places)


def _coefficients(method: Method, estimates: Array, measured: Array) -> tuple[float, float]:
    if method == "offset" or np.ptp(estimates) == 0:
        return 1.0, float(np.mean(measured - estimates))
    slope, intercept = np.polyfit(estimates, measured, 1)
    return float(slope), float(intercept)


def _folds(places: Array) -> tuple[npt.NDArray[np.int64], str]:
    """Distribui as medições por grupos de validação, por blocos de terreno se houver bastantes."""
    rng = np.random.default_rng(SEED)
    blocks = np.floor(places / BLOCK_DEGREES).astype(np.int64)
    _, block_of = np.unique(blocks, axis=0, return_inverse=True)
    block_of = block_of.reshape(-1)
    count = int(block_of.max()) + 1
    if count >= FOLDS:
        fold_of_block = rng.permutation(count) % FOLDS
        return fold_of_block[block_of], f"{FOLDS}-fold by ~250 m blocks"
    return rng.permutation(len(places)) % FOLDS, f"{FOLDS}-fold random (area too small for blocks)"


def rmse(errors: Array) -> float:
    """Raiz do erro quadrático médio."""
    return float(np.sqrt(np.mean(errors**2)))


def _validated_rmse(
    method: Method, estimates: Array, measured: Array, folds: npt.NDArray[np.int64]
) -> float:
    errors = np.empty_like(measured)
    for fold in range(FOLDS):
        held_out = folds == fold
        slope, intercept = _coefficients(method, estimates[~held_out], measured[~held_out])
        predicted = apply_correction(estimates[held_out], slope, intercept)
        errors[held_out] = predicted - measured[held_out]
    return rmse(errors)


def apply_correction(estimates: Any, slope: float, intercept_m: float) -> Any:
    """Altura corrigida, nunca abaixo de ``MIN_CALIBRATED_HEIGHT_M``."""
    return np.maximum(slope * estimates + intercept_m, MIN_CALIBRATED_HEIGHT_M)


def fit_calibration(estimates: Array, measured: Array, places: Array) -> CalibrationFit:
    """Escolhe, por validação cruzada, entre corrigir só o desvio ou também a escala.

    Raises:
        NotEnoughPairsError: Com menos de ``MIN_PAIRS`` pares.
    """
    if len(estimates) < MIN_PAIRS:
        raise NotEnoughPairsError(
            f"Only {len(estimates)} measurements fall inside a building with an estimated "
            f"height; at least {MIN_PAIRS} are needed."
        )
    folds, validation = _folds(places)
    methods: tuple[Method, ...] = ("offset", "linear")
    scores = {name: _validated_rmse(name, estimates, measured, folds) for name in methods}
    best = min(methods, key=lambda name: scores[name])
    slope, intercept = _coefficients(best, estimates, measured)
    before = rmse(estimates - measured)
    return CalibrationFit(
        method=best,
        slope=round(slope, COEFFICIENT_DECIMALS),
        intercept_m=round(intercept, COEFFICIENT_DECIMALS),
        pairs=len(estimates),
        rmse_before_m=round(before, METRIC_DECIMALS),
        rmse_after_m=round(scores[best], METRIC_DECIMALS),
        bias_before_m=round(float(np.mean(estimates - measured)), METRIC_DECIMALS),
        validation=validation,
        accepted=scores[best] < before and slope > 0,
        estimate_range_m=(float(estimates.min()), float(estimates.max())),
    )
