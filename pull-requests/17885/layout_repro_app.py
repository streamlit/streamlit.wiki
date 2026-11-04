import pandas as pd

import streamlit as st

df = pd.DataFrame(
    {
        "date": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
        "pct": [0.031, 0.045, 0.038],
    }
)
two_lines = [
    {"type": "line", "name": "pct", "encode": {"x": "date", "y": "pct"}},
    {"type": "line", "name": "pct2", "encode": {"x": "date", "y": "pct"}},
]
base = {
    "animation": False,
    "dataset": {"source": df},
    "xAxis": {"type": "time"},
    "yAxis": {"type": "value"},
}


def chart(key: str, option: dict) -> None:
    with st.container(key=f"c_{key}"):
        st.echarts_chart(option, key=key, height=250, renderer="svg")


chart(
    "l1",
    {
        **base,
        "title": {"text": "Bundle size", "subtext": "per commit"},
        "legend": {"top": "top"},
        "series": two_lines,
    },
)
chart(
    "l1b",
    {
        **base,
        "title": {"text": "Bundle size"},
        "legend": {"top": 0},
        "series": two_lines,
    },
)
chart(
    "l2",
    {
        **base,
        "title": {"text": "Bundle size"},
        "legend": {},
        "dataZoom": [{"type": "slider"}],
        "series": two_lines,
    },
)
chart(
    "l3",
    {
        **base,
        "title": {"text": "Bundle size"},
        "legend": {"top": 0, "right": 0},
        "series": two_lines[:1],
    },
)
chart(
    "m1",
    {
        "animation": False,
        "series": [
            {
                "type": "treemap",
                "data": [
                    {"name": "vendor", "value": 60},
                    {"name": "app", "value": 25},
                    {"name": "lib", "value": 15},
                ],
            }
        ],
    },
)
chart(
    "m2",
    {
        "animation": False,
        "series": [
            {
                "type": "treemap",
                "breadcrumb": {"show": False},
                "data": [
                    {"name": "vendor", "value": 60},
                    {"name": "app", "value": 25},
                    {"name": "lib", "value": 15},
                ],
            }
        ],
    },
)
chart(
    "r1",
    {
        **base,
        "series": [
            {
                "type": "line",
                "encode": {"x": "date", "y": "pct"},
                "markLine": {
                    "symbol": "none",
                    "data": [
                        {"xAxis": "2026-01-02", "name": "deploy v1.2"},
                        {"yAxis": 0.04, "name": "target"},
                    ],
                    "label": {"formatter": "{b}"},
                },
            }
        ],
    },
)
chart(
    "r2",
    {
        "animation": False,
        "xAxis": {"type": "category", "data": ["Mon", "Tue", "Wed", "Thu"]},
        "yAxis": {"type": "value"},
        "series": [
            {
                "type": "bar",
                "data": [5, 20, 36, 10],
                "markLine": {"data": [{"type": "average", "name": "Avg"}]},
            }
        ],
    },
)
chart(
    "r3",
    {
        "animation": False,
        "xAxis": {"type": "value"},
        "yAxis": {"type": "category", "data": ["Mon", "Tue", "Wed", "Thu"]},
        "series": [
            {
                "type": "bar",
                "data": [5, 20, 36, 10],
                "markLine": {
                    "data": [
                        {"type": "average", "name": "Avg"},
                        {"xAxis": 30, "name": "goal"},
                    ]
                },
            }
        ],
    },
)
