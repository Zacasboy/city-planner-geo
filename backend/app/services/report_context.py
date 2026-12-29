"""Contextos opcionais do relatório PDF: cobertura do solo, morfologia e materiais (PRD F7).

Os modelos aceitam o resultado das rotas `/ecology/land-cover`, `/morphology/analyze` e
`/materials/suggest` tal como a API o devolve, mas guardam só o que o relatório
mostra, com limites de tamanho.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

MAX_TEXT = 500
MAX_METRICS = 20
MAX_NOTES = 10
MAX_MATERIALS = 15
MAX_LAND_COVER_CLASSES = 20
PERCENT = 100
SIGNIFICANT_DIGITS = 4


class LandCoverClassContext(BaseModel):
    """Uma classe de cobertura do solo da área."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(max_length=MAX_TEXT)
    area_m2: float = Field(ge=0)
    percentage: float = Field(ge=0, le=PERCENT)


class LandCoverContext(BaseModel):
    """Cobertura do solo da área (resultado de `/ecology/land-cover`)."""

    model_config = ConfigDict(extra="ignore")

    area_m2: float = Field(ge=0)
    classes: list[LandCoverClassContext] = Field(max_length=MAX_LAND_COVER_CLASSES)
    vegetation_percentage: float = Field(ge=0, le=PERCENT)
    no_data_percentage: float = Field(default=0, ge=0, le=PERCENT)
    source: str = Field(max_length=MAX_TEXT)
    attribution: str = Field(max_length=MAX_TEXT)


class TypologyContext(BaseModel):
    """Tipo morfológico atribuído à área."""

    model_config = ConfigDict(extra="ignore")

    label: str = Field(max_length=MAX_TEXT)
    reasons: list[str] = Field(default_factory=list, max_length=MAX_NOTES)
    disclaimer: str = Field(default="", max_length=MAX_TEXT * 2)


class MorphologyContext(BaseModel):
    """Métricas de morfologia urbana da área (resultado de `/morphology/analyze`)."""

    model_config = ConfigDict(extra="ignore")

    analysis_area_m2: float = Field(ge=0)
    building_count: int = Field(ge=0)
    density_metrics: dict[str, float] = Field(default_factory=dict, max_length=MAX_METRICS)
    height_metrics: dict[str, float] = Field(default_factory=dict, max_length=MAX_METRICS)
    occupation_metrics: dict[str, float] = Field(default_factory=dict, max_length=MAX_METRICS)
    typology: TypologyContext | None = None
    data_source_used: str = Field(max_length=MAX_TEXT)
    attribution: str | None = Field(default=None, max_length=MAX_TEXT)


class MaterialContext(BaseModel):
    """Um material sugerido."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(max_length=MAX_TEXT)
    unit: str = Field(max_length=MAX_TEXT)
    gwp: float
    user_cost: float | None = None


class MaterialsContext(BaseModel):
    """Sugestão de materiais por carbono (resultado de `/materials/suggest`)."""

    model_config = ConfigDict(extra="ignore")

    category: str = Field(max_length=MAX_TEXT)
    basis: str = Field(max_length=MAX_TEXT)
    carbon_metric: str = Field(max_length=MAX_TEXT)
    results: list[MaterialContext] = Field(max_length=100)
    notes: list[str] = Field(default_factory=list, max_length=MAX_NOTES)
    source: dict[str, Any] = Field(default_factory=dict, max_length=MAX_METRICS)


def metric_rows(
    metrics: dict[str, float], labels: dict[str, str] | None = None
) -> list[tuple[str, str]]:
    """Linhas legíveis de métricas (``floor_area_ratio`` → ``Floor area ratio``).

    Args:
        metrics: Métricas por nome.
        labels: Textos do relatório; usa ``metric.<nome>`` quando existir.
    """
    labels = labels or {}
    return [
        (
            labels.get(f"metric.{key}") or key.replace("_", " ").capitalize(),
            f"{value:.{SIGNIFICANT_DIGITS}g}",
        )
        for key, value in metrics.items()
    ]


def source_line(source: dict[str, Any]) -> str:
    """Resumo de uma linha da fonte de dados dos materiais (nome, versão, módulo, licença)."""
    keys = ("name", "release", "module", "license_statement")
    parts = [str(source[key]) for key in keys if source.get(key)]
    return " · ".join(parts)[:MAX_TEXT]
