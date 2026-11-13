import pandas as pd

import streamlit as st

df = pd.DataFrame({"sales": [1500.0, 2500.0, 3500.0], "year": [2024, 2025, 2026]})

st.echarts_chart(
    {
        "dataset": {"source": df},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value"},
        "series": [
            {
                "type": "bar",
                "encode": {"x": "year", "y": "sales"},
                "label": {"show": True, "formatter": "dollar"},
            }
        ],
    },
    renderer="svg",
    key="vertical",
)

st.echarts_chart(
    {
        "xAxis": {"type": "value"},
        "yAxis": {"type": "category"},
        "series": [
            {
                "type": "bar",
                "data": [[1500, 2024], [2500, 2025], [3500, 2026]],
                "label": {"show": True, "formatter": "dollar"},
            }
        ],
    },
    renderer="svg",
    key="horizontal",
)

st.echarts_chart(
    {"yAxis": [{}, {"axisLabel": {"formatter": "%q"}}], "xAxis": {}},
    renderer="svg",
    key="warning",
)
