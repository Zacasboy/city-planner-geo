"""Materiais.

T2.7: catálogo de materiais (ÖKOBAUDAT) ordenado por pegada de carbono A1-A3, com os custos
que o utilizador indicar (o sistema não inventa preços).
"""

import math
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from frontend.components.csv_export import to_safe_csv
from frontend.components.disclaimer_banner import render_disclaimer_banner
from frontend.components.i18n import t
from frontend.components.materials_client import CATEGORIES, fetch_materials
from frontend.components.report_context import MATERIALS_RESULT_KEY
from frontend.components.sidebar import render_sidebar

BASES = ("per_m3", "per_kg", "per_m2")
METRICS = ("fossil", "total")
EXPOSURES = ("general", "humid", "coastal")

st.title(t("materials.title"))
st.write(t("materials.intro"))


def _table(data: dict[str, Any], costs: dict[str, float]) -> pd.DataFrame:
    rows = [
        {
            "id": item["id"],
            t("materials.col_material"): item["name"],
            t("materials.col_unit"): item["unit"],
            "GWP": item["gwp"],
            t("materials.col_density"): item["density_kg_m3"],
            t("materials.col_cost"): costs.get(item["id"], item.get("user_cost")),
        }
        for item in data["results"]
    ]
    return pd.DataFrame(rows)


def _carbon_chart(table: pd.DataFrame, unit: str) -> None:
    material, unit_column = t("materials.col_material"), t("materials.col_unit")
    chart = (
        alt.Chart(table)
        .mark_bar()
        .encode(
            y=alt.Y(f"{material}:N", sort="-x", title=None),
            x=alt.X("GWP:Q", title=unit),
            tooltip=[material, "GWP", unit_column],
        )
    )
    st.altair_chart(chart, width="stretch")


def _render_result(data: dict[str, Any], costs: dict[str, float]) -> None:
    if not data["results"]:
        st.info(t("materials.none"))
    else:
        table = _table(data, costs)
        _carbon_chart(table, data["results"][0]["unit"])
        st.dataframe(table.drop(columns="id"), hide_index=True, width="stretch")
        st.download_button(
            t("materials.download"),
            to_safe_csv(table),
            file_name="materials.csv",
            mime="text/csv",
        )
    if data["unavailable_on_basis"]:
        missing = ", ".join(data["unavailable_on_basis"])
        st.caption(t("materials.unavailable", materials=missing))
    for note in data["notes"]:
        st.caption(note)
    st.caption(t("materials.data", source=data["source"].get("name", "ÖKOBAUDAT")))


col1, col2, col3, col4 = st.columns(4)
category = col1.selectbox(
    t("materials.category"), CATEGORIES, format_func=lambda name: t(f"materials.cat_{name}")
)
basis = col2.selectbox(
    t("materials.basis"), BASES, format_func=lambda name: t(f"materials.basis_{name}")
)
metric = col3.selectbox(
    t("materials.carbon"), METRICS, format_func=lambda name: t(f"materials.metric_{name}")
)
exposure = col4.selectbox(
    t("materials.exposure"), EXPOSURES, format_func=lambda name: t(f"materials.exposure_{name}")
)
cost_text = st.text_area(
    t("materials.costs"),
    placeholder="concrete-c30-37: 120",
)


def _parse_costs(text: str) -> tuple[dict[str, float], str]:
    costs: dict[str, float] = {}
    for line in filter(None, (raw.strip() for raw in text.splitlines())):
        material_id, separator, value = line.partition(":")
        try:
            number = float(value)
        except ValueError:
            number = -1.0
        if not separator or not material_id.strip() or not math.isfinite(number) or number < 0:
            return {}, t("materials.invalid_cost", line=line)
        costs[material_id.strip()] = number
    return costs, ""


costs, cost_error = _parse_costs(cost_text)
if cost_error:
    st.error(cost_error)
else:
    sort = "cost" if costs and st.checkbox(t("materials.sort_cost")) else "carbon"
    data, error = fetch_materials(
        category or CATEGORIES[0],
        basis or BASES[0],
        metric or METRICS[0],
        sort,
        exposure or "general",
        costs,
    )
    if error or data is None:
        st.error(error)
    else:
        st.session_state[MATERIALS_RESULT_KEY] = data
        _render_result(data, costs)

render_sidebar()
render_disclaimer_banner()
