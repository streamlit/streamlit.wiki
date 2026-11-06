import numpy as np
import pandas as pd

import streamlit as st

st.set_page_config(layout="wide")

versions = [
    "1.62.*",
    "1.61.*",
    "1.56.*",
    "1.57.*",
    "1.63.*",
    "1.50.*",
    "1.64.*",
    "1.65.*",
    "1.58.*",
    "1.66.*",
]
counts = [160, 170, 190, 210, 215, 250, 330, 380, 385, 1880]
cats = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

CASES = {
    "vertical": {
        "xAxis": {"type": "category", "data": cats},
        "yAxis": {"type": "value"},
        "series": [{"type": "bar", "data": [120, 200, 150, 80, 70, 110, 130]}],
    },
    "horizontal (screenshot)": {
        "title": {"text": "Developers by version"},
        "xAxis": {"type": "value"},
        "yAxis": {"type": "category", "data": versions},
        "series": [{"type": "bar", "data": counts}],
    },
    "grouped": {
        "legend": {},
        "xAxis": {"type": "category", "data": cats},
        "yAxis": {"type": "value"},
        "series": [
            {"type": "bar", "name": "A", "data": [120, 200, 150, 80, 70, 110, 130]},
            {"type": "bar", "name": "B", "data": [90, 150, 180, 60, 100, 90, 70]},
            {"type": "bar", "name": "C", "data": [60, 80, 120, 140, 50, 30, 90]},
        ],
    },
    "stacked (stays square)": {
        "legend": {},
        "xAxis": {"type": "category", "data": cats},
        "yAxis": {"type": "value"},
        "series": [
            {
                "type": "bar",
                "name": "A",
                "stack": "t",
                "data": [120, 200, 150, 80, 70, 110, 130],
            },
            {
                "type": "bar",
                "name": "B",
                "stack": "t",
                "data": [90, 150, 180, 60, 100, 90, 70],
            },
        ],
    },
    "negative (stays square)": {
        "xAxis": {"type": "category", "data": cats},
        "yAxis": {"type": "value"},
        "series": [{"type": "bar", "data": [120, -200, 150, -80, 70, 110, -130]}],
    },
    "dataset + encode": {
        "dataset": {
            "source": [
                ["product", "2015", "2016"],
                ["Matcha", 43.3, 85.8],
                ["Milk Tea", 83.1, 73.4],
                ["Cheese", 86.4, 65.2],
            ]
        },
        "legend": {},
        "xAxis": {"type": "category"},
        "yAxis": {},
        "series": [{"type": "bar"}, {"type": "bar"}],
    },
    "many thin bars (60)": {
        "xAxis": {"type": "category", "data": [str(i) for i in range(60)]},
        "yAxis": {"type": "value"},
        "series": [{"type": "bar", "data": [((i * 37) % 50) + 10 for i in range(60)]}],
    },
    "histogram (barCategoryGap 0)": {
        "xAxis": {"type": "category", "data": [str(i) for i in range(20)]},
        "yAxis": {"type": "value"},
        "series": [
            {
                "type": "bar",
                "barCategoryGap": "0%",
                "data": [
                    1,
                    3,
                    6,
                    10,
                    15,
                    22,
                    30,
                    36,
                    40,
                    41,
                    39,
                    34,
                    28,
                    21,
                    15,
                    10,
                    6,
                    3,
                    2,
                    1,
                ],
            }
        ],
    },
    "showBackground": {
        "xAxis": {"type": "value"},
        "yAxis": {"type": "category", "data": ["A", "B", "C", "D", "E"]},
        "series": [
            {"type": "bar", "showBackground": True, "data": [90, 60, 45, 30, 12]}
        ],
    },
    "time x axis": {
        "xAxis": {"type": "time"},
        "yAxis": {"type": "value"},
        "series": [
            {
                "type": "bar",
                "data": [[f"2026-10-{d:02d}", (d * 13) % 40 + 5] for d in range(1, 15)],
            }
        ],
    },
    "inverse value axis": {
        "xAxis": {"type": "category", "data": cats},
        "yAxis": {"type": "value", "inverse": True},
        "series": [{"type": "bar", "data": [120, 200, 150, 80, 70, 110, 130]}],
    },
    "author borderRadius (kept)": {
        "xAxis": {"type": "category", "data": cats},
        "yAxis": {"type": "value"},
        "series": [
            {
                "type": "bar",
                "itemStyle": {"borderRadius": 20},
                "data": [120, 200, 150, 80, 70, 110, 130],
            }
        ],
    },
    "dataframe source, inverse category y": {
        "dataset": {
            "source": pd.DataFrame(
                {
                    "version": versions[::-1],
                    "developers": np.array(counts[::-1], dtype="int64"),
                }
            )
        },
        "xAxis": {"type": "value"},
        "yAxis": {"type": "category", "inverse": True},
        "series": [{"type": "bar", "encode": {"x": "developers", "y": "version"}}],
    },
}

cols = st.columns(3)
for i, (name, spec) in enumerate(CASES.items()):
    with cols[i % 3]:
        st.markdown(f"**{name}**")
        st.echarts_chart(spec, height=260)
