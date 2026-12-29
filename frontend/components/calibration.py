"""Calibração regional das alturas estimadas: criar, listar e escolher (T3.1)."""

from typing import Any

import pandas as pd
import streamlit as st

from frontend.components.backend_client import get_json, post_json
from frontend.components.i18n import t

PATH = "/calibrations"
LIST_KEY = "calibration_list"
LIST_PAGE_SIZE = 50


def _calibrations() -> list[dict[str, Any]]:
    if LIST_KEY not in st.session_state:
        data, error = get_json(PATH, {"limit": LIST_PAGE_SIZE})
        if error:
            st.error(error)
            return []
        st.session_state[LIST_KEY] = (data or {}).get("items", [])
    items: list[dict[str, Any]] = st.session_state[LIST_KEY]
    return items


def calibrate(region: str, dataset_id: str) -> None:
    """Pede a calibração de uma região e mostra o erro antes e depois.

    Args:
        region: Nome da região.
        dataset_id: Conjunto de medições a usar.
    """
    with st.spinner(t("calibration.running")):
        data, error = post_json(PATH, {"region": region, "dataset_id": dataset_id})
    if data is None:
        st.error(error)
        return
    numbers = {
        "count": data["pairs"],
        "before": f"{data['rmse_before_m']:.2f}",
        "after": f"{data['rmse_after_m']:.2f}",
    }
    if data["accepted"]:
        st.session_state.pop(LIST_KEY, None)
        st.success(t("calibration.accepted", region=region, **numbers))
    else:
        st.warning(t("calibration.rejected", **numbers))


def render_calibrations() -> None:
    """Tabela com a calibração em vigor de cada região."""
    st.subheader(t("calibration.title"))
    st.write(t("calibration.intro"))
    items = _calibrations()
    if not items:
        st.info(t("calibration.none"))
        return
    table = pd.DataFrame(
        {
            t("calibration.col_region"): [item["region"] for item in items],
            t("calibration.col_pairs"): [item["pairs"] for item in items],
            t("calibration.col_before"): [item["rmse_before_m"] for item in items],
            t("calibration.col_after"): [item["rmse_after_m"] for item in items],
            t("calibration.col_date"): [item["created_at"][:10] for item in items],
        }
    )
    st.dataframe(table, hide_index=True, width="stretch")


def calibration_selector() -> str | None:
    """Escolha da calibração a usar na morfologia; None se não for para usar nenhuma."""
    if not st.checkbox(t("calibration.use")):
        return None
    regions = [item["region"] for item in _calibrations()]
    if not regions:
        st.info(t("calibration.first"))
        return None
    region: str = st.selectbox(t("calibration.choose"), regions)
    return region
