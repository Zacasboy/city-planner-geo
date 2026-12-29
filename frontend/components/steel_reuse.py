"""Formulário e resultado da triagem de perfis de aço usados (`POST /structural/reuse`)."""

from typing import Any

import streamlit as st

from frontend.components.backend_client import post_json
from frontend.components.i18n import t

REUSE_PATH = "/structural/reuse"
NOT_MEASURED = "—"
MEASUREMENTS = ("bow_strong_axis_mm", "bow_weak_axis_mm", "flange_out_of_square_mm")
CONDITIONS = (
    "local_buckling_or_yielding",
    "fire_or_impact",
    "fatigue_loading",
    "corrosion_loss_over_5_percent",
)
STATUS_BOXES = {
    "within_tolerances": st.success,
    "outside_tolerances": st.warning,
    "excluded": st.error,
    "incomplete": st.info,
}


def _number(value: float | None) -> str:
    return NOT_MEASURED if value is None else f"{value:.3g}"


def _yes_no(answer: bool) -> str:
    return t("reuse.yes") if answer else t("reuse.no")


def _measurement_inputs() -> dict[str, float | None]:
    columns = st.columns(len(MEASUREMENTS))
    values: dict[str, float | None] = {}
    for column, field in zip(columns, MEASUREMENTS, strict=True):
        with column:
            values[field] = st.number_input(
                t(f"reuse.{field}"),
                min_value=0.0,
                value=None,
                step=0.5,
                help=t(f"reuse.{field}_help"),
            )
    return values


def _condition_inputs() -> dict[str, bool | None]:
    answers: dict[str, bool | None] = {}
    for field in CONDITIONS:
        answers[field] = st.radio(
            t(f"reuse.{field}"),
            [False, True],
            index=None,
            horizontal=True,
            format_func=_yes_no,
        )
    return answers


def _show_result(result: dict[str, Any]) -> None:
    status = result["status"]
    STATUS_BOXES.get(status, st.info)(t(f"reuse.status_{status}"))
    rows = [
        {
            t("reuse.col_check"): t(f"reuse.{check['name']}_mm"),
            t("reuse.col_measured"): _number(check["measured_mm"]),
            t("reuse.col_limit"): _number(check["limit_mm"]),
            t("reuse.col_ratio"): _number(check["utilization_ratio"]),
            t("reuse.col_reference"): check["reference"],
        }
        for check in result["checks"]
    ]
    st.dataframe(rows, hide_index=True)
    for field in result["exclusions"]:
        st.error(t("reuse.exclusion", condition=t(f"reuse.{field}")))
    if result["missing"]:
        names = ", ".join(t(f"reuse.{field}") for field in result["missing"])
        st.info(t("reuse.missing", fields=names))
    st.caption(t("reuse.note"))


def render_steel_reuse(profile_names: list[str]) -> None:
    """Mostra a triagem de um perfil usado; sem catálogo, explica que não está disponível.

    Args:
        profile_names: Perfis do catálogo, por exemplo ``["IPE 300", "HEB 200"]``.
    """
    st.header(t("reuse.title"))
    st.write(t("reuse.intro"))
    if not profile_names:
        st.warning(t("reuse.no_catalogue"))
        return
    with st.form("steel_reuse_form"):
        profile_col, length_col = st.columns(2)
        with profile_col:
            profile = st.selectbox(t("structural.profile"), profile_names)
        with length_col:
            length_m = st.number_input(t("structural.length"), min_value=0.1, value=6.0, step=0.1)
        st.subheader(t("reuse.measurements"))
        measurements = _measurement_inputs()
        st.subheader(t("reuse.history"))
        conditions = _condition_inputs()
        submitted = st.form_submit_button(t("reuse.check"))
    if not submitted:
        return
    payload = {"profile": profile, "length_m": length_m, **measurements, **conditions}
    result, error = post_json(REUSE_PATH, payload)
    if error:
        st.error(error)
    elif result is not None:
        _show_result(result)
