"""Testes da triagem de perfis de aço usados (T4.2)."""

from typing import Any

import pytest
from pydantic import ValidationError

from backend.app.services.structural_reuse import (
    EXCLUSION_FIELDS,
    REUSE_EXAMPLE,
    ReuseRequest,
    ReuseResponse,
    assess_reuse,
    flange_limit_mm,
)


def _assess(**changes: Any) -> ReuseResponse:
    return assess_reuse(ReuseRequest.model_validate(REUSE_EXAMPLE | changes))


@pytest.mark.parametrize(
    ("width_mm", "limit_mm"),
    [(46, 1.5), (110, 1.5), (120, 2.4), (200, 4.0), (300, 6.0), (325, 6.5), (400, 6.5)],
)
def test_flange_limit_follows_en_10034(width_mm: float, limit_mm: float) -> None:
    assert flange_limit_mm(width_mm) == pytest.approx(limit_mm)


def test_member_within_all_limits() -> None:
    result = _assess()
    assert result.status == "within_tolerances"
    assert [check.limit_mm for check in result.checks] == pytest.approx([6.0, 6.0, 4.0])
    assert result.checks[0].utilization_ratio == pytest.approx(4 / 6)
    assert result.exclusions == result.missing == []
    assert "does not estimate" in result.note


@pytest.mark.parametrize(
    ("field", "limit_mm"),
    [("bow_strong_axis_mm", 6.0), ("bow_weak_axis_mm", 6.0), ("flange_out_of_square_mm", 4.0)],
)
def test_each_measurement_passes_at_the_limit_and_fails_above(field: str, limit_mm: float) -> None:
    assert _assess(**{field: limit_mm}).status == "within_tolerances"
    result = _assess(**{field: limit_mm + 0.1})
    assert result.status == "outside_tolerances"
    assert [f"{c.name}_mm" for c in result.checks if c.passed is False] == [field]


@pytest.mark.parametrize("field", EXCLUSION_FIELDS)
def test_each_condition_excludes_the_member(field: str) -> None:
    result = _assess(**{field: True, "bow_weak_axis_mm": 50})
    assert result.status == "excluded"
    assert result.exclusions == [field]


@pytest.mark.parametrize("field", ["bow_weak_axis_mm", "fire_or_impact"])
def test_missing_data_never_counts_as_a_pass(field: str) -> None:
    result = _assess(**{field: None})
    assert result.status == "incomplete"
    assert result.missing == [field]


def test_a_failure_is_reported_even_with_missing_data() -> None:
    result = _assess(bow_strong_axis_mm=20, bow_weak_axis_mm=None)
    assert result.status == "outside_tolerances"
    assert result.checks[1].passed is None
    assert result.missing == ["bow_weak_axis_mm"]


def test_zero_deformation_is_a_measurement() -> None:
    check = _assess(bow_strong_axis_mm=0).checks[0]
    assert check.passed is True
    assert check.utilization_ratio == 0


@pytest.mark.parametrize("changes", [{"profile": "IPE 999"}, {"length_m": 0}])
def test_invalid_requests_are_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _assess(**changes)
