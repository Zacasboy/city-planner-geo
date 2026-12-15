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
from frontend.components.materials_client import CATEGORIES, fetch_materials
from frontend.components.report_context import MATERIALS_RESULT_KEY
from frontend.components.sidebar import render_sidebar

BASES = {"per m³": "per_m3", "per kg": "per_kg", "per m²": "per_m2"}
METRICS = {"Fossil carbon": "fossil", "Total (with biogenic)": "total"}
EXPOSURES = ("general", "humid", "coastal")

st.title("🧱 Materials")
st.write(
    "Compare materials by embodied carbon, stages A1-A3 (production only, source: ÖKOBAUDAT). "
    "Prices are not included: type your own costs to rank by cost."
)


def _table(data: dict[str, Any], costs: dict[str, float]) -> pd.DataFrame:
    rows = [
        {
            "id": item["id"],
            "Material": item["name"],
            "Unit": item["unit"],
            "GWP": item["gwp"],
            "Density (kg/m³)": item["density_kg_m3"],
            "Your cost": costs.get(item["id"], item.get("user_cost")),
        }
        for item in data["results"]
    ]
    return pd.DataFrame(rows)


def _carbon_chart(table: pd.DataFrame, unit: str) -> None:
    chart = (
        alt.Chart(table)
        .mark_bar()
        .encode(
            y=alt.Y("Material:N", sort="-x", title=None),
            x=alt.X("GWP:Q", title=unit),
            tooltip=["Material", "GWP", "Unit"],
        )
    )
    st.altair_chart(chart, width="stretch")


def _render_result(data: dict[str, Any], costs: dict[str, float]) -> None:
    if not data["results"]:
        st.info("No material in this category has a value on the chosen basis.")
    else:
        table = _table(data, costs)
        _carbon_chart(table, data["results"][0]["unit"])
        st.dataframe(table.drop(columns="id"), hide_index=True, width="stretch")
        st.download_button(
            "Download table (CSV)",
            to_safe_csv(table),
            file_name="materials.csv",
            mime="text/csv",
        )
    if data["unavailable_on_basis"]:
        st.caption("No value on this basis: " + ", ".join(data["unavailable_on_basis"]))
    for note in data["notes"]:
        st.caption(note)
    st.caption(f"Data: {data['source'].get('name', 'ÖKOBAUDAT')}")


col1, col2, col3, col4 = st.columns(4)
category = col1.selectbox("Category", CATEGORIES)
basis_label = col2.selectbox("Basis", list(BASES))
metric_label = col3.selectbox("Carbon", list(METRICS))
exposure = col4.selectbox("Exposure", EXPOSURES)
cost_text = st.text_area(
    "Your costs (optional): one per line as `material-id: value`, in the same unit as the basis",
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
            return {}, f"Invalid cost line '{line}': use material-id: value (value >= 0)."
        costs[material_id.strip()] = number
    return costs, ""


costs, cost_error = _parse_costs(cost_text)
if cost_error:
    st.error(cost_error)
else:
    sort = "cost" if costs and st.checkbox("Sort by my costs") else "carbon"
    data, error = fetch_materials(
        category or CATEGORIES[0],
        BASES[basis_label or "per m³"],
        METRICS[metric_label or "Fossil carbon"],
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
