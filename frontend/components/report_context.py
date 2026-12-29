"""Resultados guardados na sessão que podem acompanhar o relatório PDF (PRD F7)."""

from typing import Any

import streamlit as st

ECOLOGY_RESULT_KEY = "ecology_result"
LAND_COVER_RESULT_KEY = "land_cover_result"
MORPHOLOGY_RESULT_KEY = "morphology_result"
MATERIALS_RESULT_KEY = "materials_result"
REPORT_MATERIALS = 15
MORPHOLOGY_FIELDS = (
    "analysis_area_m2",
    "building_count",
    "density_metrics",
    "height_metrics",
    "occupation_metrics",
    "typology",
    "data_source_used",
)


def _stored_data(key: str) -> dict[str, Any] | None:
    stored = st.session_state.get(key)
    if isinstance(stored, dict) and isinstance(stored.get("data"), dict):
        data: dict[str, Any] = stored["data"]
        return data
    return None


def ecology_for_report() -> dict[str, Any] | None:
    """Último resultado da página Ecology, ou None."""
    return _stored_data(ECOLOGY_RESULT_KEY)


def land_cover_for_report() -> dict[str, Any] | None:
    """Última cobertura do solo medida na página Ecology, ou None."""
    return _stored_data(LAND_COVER_RESULT_KEY)


def morphology_for_report() -> dict[str, Any] | None:
    """Métricas do último resultado da página Urban Morphology, sem as pegadas, ou None."""
    data = _stored_data(MORPHOLOGY_RESULT_KEY)
    if data is None:
        return None
    context = {field: data.get(field) for field in MORPHOLOGY_FIELDS}
    context["attribution"] = (data.get("details") or {}).get("attribution")
    return context


def materials_for_report() -> dict[str, Any] | None:
    """Última sugestão da página Materials (até 15 materiais), ou None."""
    data = st.session_state.get(MATERIALS_RESULT_KEY)
    if not isinstance(data, dict):
        return None
    return data | {"results": list(data.get("results", []))[:REPORT_MATERIALS]}
