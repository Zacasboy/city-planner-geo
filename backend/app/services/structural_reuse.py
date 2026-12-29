"""Triagem de perfis de aço usados: tolerâncias geométricas e condições que excluem a reutilização.

Não estima a capacidade resistente. Os limites e as fontes estão em docs/data_sources.md, secção 5j.
"""

from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.services.steel_profiles import get_profile_dimensions, normalize_profile_name

router = APIRouter()

ReuseStatus = Literal["within_tolerances", "outside_tolerances", "excluded", "incomplete"]

MM_PER_M = 1000.0
# Entre as fontes consultadas há L/750 e L/1000; usa-se o limite mais exigente.
BOW_LENGTH_RATIO = 1000.0
NARROW_FLANGE_MM = 110.0
NARROW_FLANGE_LIMIT_MM = 1.5
WIDE_FLANGE_RATIO = 0.02
WIDE_FLANGE_MAX_MM = 6.5
ROUNDING_TOLERANCE_MM = 1e-9

BOW_REFERENCE = "EN 1090-2 (L/1000, strictest published value)"
FLANGE_REFERENCE = "EN 10034 (out-of-squareness k + k')"
REUSE_NOTE = (
    "Geometric screening only: it does not estimate the remaining capacity. Reuse also requires "
    "material testing and approval by a structural engineer."
)
REUSE_EXAMPLE: dict[str, Any] = {
    "profile": "HEB 200",
    "length_m": 6.0,
    "bow_strong_axis_mm": 4.0,
    "bow_weak_axis_mm": 3.0,
    "flange_out_of_square_mm": 2.0,
    "local_buckling_or_yielding": False,
    "fire_or_impact": False,
    "fatigue_loading": False,
    "corrosion_loss_over_5_percent": False,
}


class ReuseRequest(BaseModel):
    """Medições e historial de um perfil usado; o que faltar fica assinalado na resposta."""

    model_config = ConfigDict(json_schema_extra={"examples": [REUSE_EXAMPLE]})

    profile: str = Field(..., description="Catalogue profile, see GET /structural/profiles")
    length_m: float = Field(..., gt=0, description="Member length in meters")
    bow_strong_axis_mm: float | None = Field(
        default=None, ge=0, description="Maximum bow in the plane of the web, in mm"
    )
    bow_weak_axis_mm: float | None = Field(
        default=None, ge=0, description="Maximum bow in the plane of the flanges, in mm"
    )
    flange_out_of_square_mm: float | None = Field(
        default=None, ge=0, description="Flange out-of-squareness k + k' (EN 10034), in mm"
    )
    local_buckling_or_yielding: bool | None = Field(
        default=None, description="Visible local buckling, dents or signs of plastic deformation"
    )
    fire_or_impact: bool | None = Field(default=None, description="Exposed to fire or impact")
    fatigue_loading: bool | None = Field(
        default=None, description="Used under fatigue loading, for example in a bridge"
    )
    corrosion_loss_over_5_percent: bool | None = Field(
        default=None, description="Localised corrosion with more than 5% of the thickness lost"
    )

    @field_validator("profile")
    @classmethod
    def _known_profile(cls, value: str) -> str:
        return normalize_profile_name(value)


class ToleranceCheck(BaseModel):
    """Comparação de uma medição com o limite."""

    name: str
    measured_mm: float | None = Field(..., description="Measured value; null if not provided")
    limit_mm: float
    utilization_ratio: float | None = Field(..., description="Measured value / limit")
    passed: bool | None = Field(..., description="Null if there is no measurement")
    reference: str


class ReuseResponse(BaseModel):
    """Resultado da triagem."""

    status: ReuseStatus
    profile: str
    checks: list[ToleranceCheck]
    exclusions: list[str] = Field(..., description="Reported conditions that rule out reuse")
    missing: list[str] = Field(..., description="Request fields still to be provided")
    note: str


EXCLUSION_FIELDS = (
    "local_buckling_or_yielding",
    "fire_or_impact",
    "fatigue_loading",
    "corrosion_loss_over_5_percent",
)


def flange_limit_mm(width_mm: float) -> float:
    """Limite de falta de esquadria dos banzos (k + k') da EN 10034, em mm."""
    if width_mm <= NARROW_FLANGE_MM:
        return NARROW_FLANGE_LIMIT_MM
    return min(WIDE_FLANGE_RATIO * width_mm, WIDE_FLANGE_MAX_MM)


def _check(name: str, measured_mm: float | None, limit_mm: float, reference: str) -> ToleranceCheck:
    measured = measured_mm is not None
    return ToleranceCheck(
        name=name,
        measured_mm=measured_mm,
        limit_mm=limit_mm,
        utilization_ratio=measured_mm / limit_mm if measured_mm is not None else None,
        passed=(measured_mm or 0.0) <= limit_mm + ROUNDING_TOLERANCE_MM if measured else None,
        reference=reference,
    )


def _status(checks: list[ToleranceCheck], exclusions: list[str], missing: list[str]) -> ReuseStatus:
    if exclusions:
        return "excluded"
    if any(check.passed is False for check in checks):
        return "outside_tolerances"
    return "incomplete" if missing else "within_tolerances"


def assess_reuse(request: ReuseRequest) -> ReuseResponse:
    """Compara as medições com os limites e junta as condições que excluem a reutilização.

    Args:
        request: Perfil, comprimento, medições e historial.

    Returns:
        Estado global, verificação de cada medição, exclusões e dados em falta.
    """
    bow_limit_mm = request.length_m * MM_PER_M / BOW_LENGTH_RATIO
    flange_limit = flange_limit_mm(get_profile_dimensions(request.profile).width)
    limits = {
        "bow_strong_axis_mm": (bow_limit_mm, BOW_REFERENCE),
        "bow_weak_axis_mm": (bow_limit_mm, BOW_REFERENCE),
        "flange_out_of_square_mm": (flange_limit, FLANGE_REFERENCE),
    }
    checks = [
        _check(field.removesuffix("_mm"), getattr(request, field), limit, reference)
        for field, (limit, reference) in limits.items()
    ]
    exclusions = [field for field in EXCLUSION_FIELDS if getattr(request, field)]
    missing = [f for f in (*limits, *EXCLUSION_FIELDS) if getattr(request, f) is None]
    return ReuseResponse(
        status=_status(checks, exclusions, missing),
        profile=request.profile,
        checks=checks,
        exclusions=exclusions,
        missing=missing,
        note=REUSE_NOTE,
    )


@router.post("/reuse", summary="Screen a used steel profile for reuse")
async def structural_reuse_endpoint(request: ReuseRequest) -> ReuseResponse:
    """Faz a triagem de um perfil usado; não estima a capacidade resistente.

    Args:
        request: Perfil, comprimento, medições e historial.

    Returns:
        Resultado da triagem.
    """
    return assess_reuse(request)
