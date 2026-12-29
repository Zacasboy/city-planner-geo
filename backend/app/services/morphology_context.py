"""Comparação de uma área com o seu contexto envolvente (T2.6).

Não é uma média regional oficial: o contexto é a faixa de ``buffer_m`` metros à volta da
área, analisada com os mesmos dados e métricas.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.openapi_docs import EXAMPLE_POLYGON
from backend.app.services.morphology_models import CalibratedRequest

DEFAULT_BUFFER_M = 500
MIN_BUFFER_M = 100
MAX_BUFFER_M = 1500
PERCENT = 100
ROUND_DIGITS = 2

NOTES = [
    "The surroundings are a ring around the area, measured with the same data and metrics; "
    "they are not an official regional average.",
    "Differences are relative to the surroundings; areas with few buildings give unstable ratios.",
]

# (grupo da resposta, chave da métrica, rótulo, unidade)
METRIC_SPECS = (
    ("density_metrics", "building_density_per_km2", "Building density", "buildings/km²"),
    ("density_metrics", "floor_area_ratio", "Floor area ratio", ""),
    ("occupation_metrics", "built_up_percentage", "Built-up area", "%"),
    ("height_metrics", "average_height_m", "Average height", "m"),
    ("height_metrics", "average_floors", "Average floors", ""),
    ("building_type_metrics", "residential_percentage", "Residential buildings", "%"),
    ("building_type_metrics", "commercial_percentage", "Commercial buildings", "%"),
    ("building_type_metrics", "industrial_percentage", "Industrial buildings", "%"),
)


class ContextRequest(CalibratedRequest):
    """Pedido de comparação de uma área com a sua envolvente."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"geojson": EXAMPLE_POLYGON, "buffer_m": 500}]}
    )

    geojson: dict[str, Any] = Field(..., description="GeoJSON polygon defining the analysis area")
    buffer_m: int = Field(
        default=DEFAULT_BUFFER_M,
        ge=MIN_BUFFER_M,
        le=MAX_BUFFER_M,
        description="Width in metres of the surrounding ring",
    )
    data_source: Literal["auto", "dbsm", "mock"] = Field(default="auto")


class ComparisonRow(BaseModel):
    """Uma métrica na área e na envolvente."""

    metric: str
    label: str
    unit: str
    area_value: float
    context_value: float
    difference_percent: float | None


class ContextComparison(BaseModel):
    """Resultado da comparação."""

    buffer_m: int
    area_building_count: int
    context_building_count: int
    context_area_m2: float
    rows: list[ComparisonRow]
    area_typology: str | None
    context_typology: str | None
    notes: list[str]


def _difference_percent(area_value: float, context_value: float) -> float | None:
    if context_value == 0:
        return None
    return round((area_value - context_value) / context_value * PERCENT, ROUND_DIGITS)


def build_comparison(area: Any, context: Any, buffer_m: int) -> ContextComparison:
    """Compara duas respostas de morfologia (área e envolvente).

    Args:
        area: Resposta de morfologia da área.
        context: Resposta de morfologia da faixa envolvente.
        buffer_m: Largura da faixa, em metros.

    Returns:
        As métricas lado a lado com a diferença relativa à envolvente.
    """
    rows = []
    for group, key, label, unit in METRIC_SPECS:
        area_value = float(getattr(area, group)[key])
        context_value = float(getattr(context, group)[key])
        rows.append(
            ComparisonRow(
                metric=key,
                label=label,
                unit=unit,
                area_value=area_value,
                context_value=context_value,
                difference_percent=_difference_percent(area_value, context_value),
            )
        )
    return ContextComparison(
        buffer_m=buffer_m,
        area_building_count=area.building_count,
        context_building_count=context.building_count,
        context_area_m2=context.analysis_area_m2,
        rows=rows,
        area_typology=(area.typology or {}).get("label"),
        context_typology=(context.typology or {}).get("label"),
        notes=NOTES,
    )
