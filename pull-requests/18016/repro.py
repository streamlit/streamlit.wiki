"""Repro for https://github.com/streamlit/streamlit/issues/17888.

Number formats work in ``tooltip.valueFormatter`` but not in
``axisLabel.formatter`` or series ``label.formatter``. On develop, every tick
and bar label below prints the literal format string ("percent", "dollar",
"compact", "%,.0f") instead of a formatted number.
"""

import pandas as pd

import streamlit as st

st.header("Axis and series label number formats")

# 1. Percent axis on 0-1 shares.
share = pd.DataFrame(
    {"week": ["W1", "W2", "W3", "W4"], "share": [0.05, 0.12, 0.31, 0.42]}
)
st.subheader("1. yAxis.axisLabel.formatter = 'percent' (0-1 data)")
st.echarts_chart(
    {
        "dataset": {"source": share},
        "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "percent"}},
        "series": [{"type": "line", "encode": {"x": "week", "y": "share"}}],
        "animation": False,
    },
    renderer="svg",
    height=260,
    key="percent_axis",
)

# 2. Dollar and compact axes: the y axis uses "dollar", a horizontal bar's
# value (x) axis uses "compact".
revenue = pd.DataFrame(
    {
        "region": ["North", "South", "East", "West"],
        "revenue": [1_234_567, 845_000, 2_310_400, 512_250],
    }
)
st.subheader("2. 'dollar' value axis and 'compact' horizontal value axis")
left, right = st.columns(2)
with left:
    st.echarts_chart(
        {
            "dataset": {"source": revenue},
            "xAxis": {"type": "category"},
            "yAxis": {"type": "value", "axisLabel": {"formatter": "dollar"}},
            "series": [{"type": "bar", "encode": {"x": "region", "y": "revenue"}}],
            "animation": False,
        },
        renderer="svg",
        height=260,
        key="dollar_axis",
    )
with right:
    st.echarts_chart(
        {
            "dataset": {"source": revenue},
            "xAxis": {"type": "value", "axisLabel": {"formatter": "compact"}},
            "yAxis": {"type": "category"},
            "series": [{"type": "bar", "encode": {"x": "revenue", "y": "region"}}],
            "animation": False,
        },
        renderer="svg",
        height=260,
        key="compact_axis",
    )

# 3. Series labels with a printf format, plus an ECharts template control that
# must keep working ("{value} units").
st.subheader("3. series label.formatter = '%,.0f' and a '{value} u' template axis")
st.echarts_chart(
    {
        "xAxis": {"type": "category", "data": ["A", "B", "C"]},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "{value} u"}},
        "series": [
            {
                "type": "bar",
                "data": [1234.5, 98765.4, 4321.0],
                "label": {"show": True, "position": "top", "formatter": "%,.0f"},
            }
        ],
        "animation": False,
    },
    renderer="svg",
    height=260,
    key="series_label",
)
