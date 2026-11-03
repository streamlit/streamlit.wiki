"""Charts with a "Show data" view, for checking the lazy-loaded grid."""

import altair as alt
import numpy as np
import pandas as pd

import streamlit as st

rng = np.random.default_rng(0)
df = pd.DataFrame({"x": np.arange(50), "y": rng.random(50), "z": rng.random(50)})

st.write("LAZY_GRID_MARKER")

with st.container(key="c_altair"):
    st.altair_chart(
        alt.Chart(df).mark_line().encode(x="x", y="y"), use_container_width=True
    )

with st.container(key="c_line"):
    st.line_chart(df, x="x", y=["y", "z"])

with st.container(key="c_echarts"):
    st.echarts_chart(
        {
            "dataset": {"source": df},
            "xAxis": {"type": "category"},
            "yAxis": {},
            "series": [{"type": "line"}, {"type": "line"}],
            "animation": False,
        },
        key="echarts_dataset",
    )

with st.container(key="c_echarts_stretch", height=420):
    st.echarts_chart(
        {
            "dataset": {"source": df},
            "xAxis": {"type": "category"},
            "yAxis": {},
            "series": [{"type": "bar"}],
            "animation": False,
        },
        key="echarts_stretch",
        height="stretch",
    )

st.write("END_MARKER")
