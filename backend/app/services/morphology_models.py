"""Modelos de pedido e resposta da análise de morfologia urbana."""

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.openapi_docs import EXAMPLE_POLYGON
from backend.app.services.regional_data import REGION_MAX_LENGTH, REGION_PATTERN


class CalibratedRequest(BaseModel):
    """Campo comum aos pedidos que podem usar uma calibração regional (T3.1)."""

    calibration_region: str | None = Field(
        default=None,
        pattern=REGION_PATTERN,
        max_length=REGION_MAX_LENGTH,
        description="Adjust estimated heights with your calibration of this region ('auto' only)",
    )

    @model_validator(mode="after")
    def _only_estimated_heights(self) -> Self:
        if self.calibration_region and getattr(self, "data_source", "auto") != "auto":
            raise ValueError("calibration_region needs data_source 'auto'")
        return self


class MorphologyRequest(CalibratedRequest):
    """Pedido de análise de morfologia."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"geojson": EXAMPLE_POLYGON, "data_source": "auto", "include_footprints": False}
            ]
        }
    )

    geojson: dict[str, Any] = Field(..., description="GeoJSON polygon defining the analysis area")
    data_source: Literal["auto", "dbsm", "mock"] = Field(
        default="auto",
        description=(
            "Data source: 'auto' (OpenBuildingMap + GlobalBuildingAtlas heights, worldwide), "
            "'dbsm' (EU Digital Building Stock Model R2025, JRC; the 27 EU countries) "
            "or 'mock' (simulated, development only)"
        ),
    )
    include_detailed_metrics: bool = Field(
        default=True, description="Include detailed morphological metrics"
    )
    include_footprints: bool = Field(
        default=False, description="Include building footprints (WGS84) for 3D views"
    )


class MorphologyResponse(BaseModel):
    """Resultado da análise de morfologia."""

    analysis_area_m2: float = Field(..., description="Analysis area in square meters")
    building_count: int = Field(..., description="Number of buildings in the area")
    density_metrics: dict[str, float] = Field(..., description="Density-related metrics")
    height_metrics: dict[str, float] = Field(..., description="Height-related metrics")
    height_percentiles: dict[str, float] = Field(..., description="Height distribution percentiles")
    occupation_metrics: dict[str, float] = Field(..., description="Occupation-related metrics")
    building_type_metrics: dict[str, float] = Field(
        ..., description="Building type distribution metrics"
    )
    data_source_used: str = Field(..., description="Actual data source used for analysis")
    analysis_method: str = Field(..., description="Method used for analysis")
    details: dict[str, Any] = Field(..., description="Additional analysis details")
    typology: dict[str, Any] | None = Field(
        default=None, description="Rule-based morphological type of the area (heuristic)"
    )
    footprints: list[dict[str, Any]] | None = Field(
        default=None, description="Building footprints with height, only if requested"
    )
