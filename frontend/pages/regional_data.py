"""Dados regionais do utilizador: alturas de edifícios medidas, em CSV (T3.2)."""

import re
from typing import Any

import streamlit as st

from frontend.components.backend_client import delete_request, get_json, post_bytes
from frontend.components.calibration import calibrate, render_calibrations
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.sidebar import render_sidebar

LIST_KEY = "regional_data_list"
SAVED_KEY = "regional_data_saved"
PATH = "/regional-data"
LIST_PAGE_SIZE = 50
BYTES_PER_KB = 1024
REGION_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
REGION_MAX_LENGTH = 40
TEMPLATE = "longitude,latitude,height_m\n-9.1393,38.7110,18.5\n"


def _datasets() -> list[dict[str, Any]]:
    if LIST_KEY not in st.session_state:
        data, error = get_json(PATH, {"limit": LIST_PAGE_SIZE})
        if error:
            st.error(error)
            return []
        st.session_state[LIST_KEY] = (data or {}).get("items", [])
    items: list[dict[str, Any]] = st.session_state[LIST_KEY]
    return items


def _upload(region: str, content: bytes) -> None:
    if not REGION_PATTERN.fullmatch(region):
        st.error(t("regional.bad_region"))
        return
    with st.spinner(t("regional.uploading")):
        data, error = post_bytes(f"{PATH}/{region}", content)
    if error:
        st.error(error)
        return
    st.session_state[SAVED_KEY] = data
    st.session_state.pop(LIST_KEY, None)
    st.rerun()


def _render_row(item: dict[str, Any]) -> None:
    text_col, calibrate_col, action_col = st.columns([3, 1, 1])
    size_kb = (item.get("size_bytes") or 0) / BYTES_PER_KB
    created = (item.get("created_at") or "")[:10]
    text_col.write(t("regional.row", region=item["region"], date=created, size=f"{size_kb:.1f}"))
    if calibrate_col.button(t("calibration.run"), key=f"calibrate_{item['dataset_id']}"):
        calibrate(item["region"], item["dataset_id"])
    if action_col.button(t("regional.delete"), key=f"delete_{item['dataset_id']}"):
        _, error = delete_request(f"{PATH}/{item['region']}/{item['dataset_id']}")
        if error:
            st.error(error)
            return
        st.session_state.pop(LIST_KEY, None)
        st.rerun()


st.title(t("regional.title"))
st.write(t("regional.intro"))
st.caption(t("regional.format"))
st.download_button(
    t("regional.template"), TEMPLATE, file_name="heights_template.csv", mime="text/csv"
)

saved = st.session_state.pop(SAVED_KEY, None)
if saved:
    st.success(
        t(
            "regional.saved",
            count=saved["measurements"],
            region=saved["region"],
            low=f"{saved['min_height_m']:g}",
            high=f"{saved['max_height_m']:g}",
            mean=f"{saved['mean_height_m']:g}",
        )
    )

with st.form("regional_upload"):
    region_name = st.text_input(t("regional.region"), max_chars=REGION_MAX_LENGTH)
    csv_file = st.file_uploader(t("regional.file"), type=["csv"])
    submitted = st.form_submit_button(t("regional.upload"), type="primary")
if submitted and csv_file is not None:
    _upload(region_name.strip().lower(), csv_file.getvalue())

st.subheader(t("regional.existing"))
datasets = _datasets()
if not datasets:
    st.info(t("regional.none"))
for dataset in datasets:
    _render_row(dataset)

render_calibrations()

render_sidebar()
render_disclaimer_banner()
