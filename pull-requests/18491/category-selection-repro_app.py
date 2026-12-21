"""Repro: selectable heatmaps highlight a whole column.

Each chart reports its selection below it. Charts after the first two preview
candidate fixes by changing only the spec/DataFrame, without code changes.
The order of charts matters to drive_repro.py.
"""

from __future__ import annotations

import json

import pandas as pd

import streamlit as st

DAYS = ["Mon", "Tue", "Wed", "Thu"]
SLOTS = ["Morning", "Noon", "Evening"]

rows = []
i = 0
for day in DAYS:
    for slot in SLOTS:
        rows.append({"day": day, "slot": slot, "visits": (i * 7) % 11 + 1})
        i += 1
df = pd.DataFrame(rows)
df_row = df.assign(row_id=[str(i) for i in range(len(df))])
df_cell = df.assign(cell=df["day"] + ", " + df["slot"])
df_cell_first = df_cell[["day", "slot", "cell", "visits"]]


def heatmap_spec(
    data: pd.DataFrame,
    mode: str,
    *,
    title: str,
    item_name: str | None = None,
    pin_visual_map: bool = False,
    label: str | None = None,
    tooltip_formatter: str | None = None,
) -> dict:
    encode: dict = {"x": "day", "y": "slot", "value": "visits"}
    if item_name:
        encode["itemName"] = item_name
    series: dict = {"type": "heatmap", "selectedMode": mode, "encode": encode}
    if label:
        series["label"] = {"show": True, "formatter": label}
    visual_map: dict = {"min": 0, "max": 12, "show": False}
    if pin_visual_map:
        visual_map["dimension"] = "visits"
    tooltip: dict = {"trigger": "item"}
    if tooltip_formatter:
        tooltip["formatter"] = tooltip_formatter
    return {
        "title": {"text": title},
        "aria": {"enabled": True},
        "tooltip": tooltip,
        "dataset": {"source": data},
        "xAxis": {"type": "category", "data": DAYS},
        "yAxis": {"type": "category", "data": SLOTS},
        "visualMap": visual_map,
        "series": [series],
    }


def show(spec: dict, key: str) -> None:
    event = st.echarts_chart(
        spec, key=key, on_select="rerun", renderer="svg", height=300
    )
    st.code(json.dumps(event["selection"]["selected"]), language="json")


# 0
show(heatmap_spec(df, "single", title="0 today single"), "today_single")
# 1
show(heatmap_spec(df, "multiple", title="1 today multiple"), "today_multiple")
# 2
show(
    heatmap_spec(df_row, "single", item_name="row_id", title="2 unique row"),
    "unique_row",
)
# 3
show(
    heatmap_spec(
        df_row,
        "single",
        item_name="row_id",
        pin_visual_map=True,
        title="3 unique row, visualMap.dimension",
    ),
    "unique_row_pinned",
)
# 4
show(
    heatmap_spec(df_cell, "multiple", item_name="cell", title="4 composite last"),
    "composite_last",
)
# 5
show(
    heatmap_spec(
        df_cell,
        "multiple",
        item_name="cell",
        pin_visual_map=True,
        title="5 composite last, visualMap.dimension",
    ),
    "composite_pinned",
)
# 6
show(
    heatmap_spec(
        df_cell_first,
        "multiple",
        item_name="cell",
        title="6 composite before value column",
    ),
    "composite_before_value",
)
# 7
show(
    heatmap_spec(
        df,
        "single",
        title="7 today {b} label",
        label="{b}",
        tooltip_formatter="{b}: {c}",
    ),
    "today_label_b",
)
# 8
show(
    heatmap_spec(
        df_cell,
        "single",
        item_name="cell",
        pin_visual_map=True,
        title="8 composite {b} label",
        label="{b}",
        tooltip_formatter="{b}: {c}",
    ),
    "composite_label_b",
)
# 9
show(
    heatmap_spec(
        df_row,
        "single",
        item_name="row_id",
        pin_visual_map=True,
        title="9 unique row {b} label",
        label="{b}",
        tooltip_formatter="{b}: {c}",
    ),
    "unique_row_label_b",
)

inline_values = [
    [DAYS.index(r["day"]), SLOTS.index(r["slot"]), r["visits"]] for r in rows
]


def inline_spec(title: str, data: list) -> dict:
    return {
        "title": {"text": title},
        "aria": {"enabled": True},
        "tooltip": {"trigger": "item"},
        "xAxis": {"type": "category", "data": DAYS},
        "yAxis": {"type": "category", "data": SLOTS},
        "visualMap": {"min": 0, "max": 12, "show": False},
        "series": [{"type": "heatmap", "selectedMode": "single", "data": data}],
    }


# 10
show(inline_spec("10 inline data", inline_values), "inline")
# 11
show(
    inline_spec(
        "11 inline data with names",
        [
            {"name": f"{DAYS[x]}, {SLOTS[y]}", "value": [x, y, v]}
            for x, y, v in inline_values
        ],
    ),
    "inline_named",
)

# 12
strip = pd.DataFrame(
    {"team": ["A", "A", "A", "B", "B", "C"], "score": [3, 5, 8, 2, 6, 4]}
)
show(
    {
        "title": {"text": "12 strip"},
        "tooltip": {"trigger": "item"},
        "dataset": {"source": strip},
        "xAxis": {"type": "category"},
        "yAxis": {"min": 0, "max": 10},
        "series": [
            {
                "type": "scatter",
                "symbolSize": 18,
                "selectedMode": "multiple",
                "encode": {"x": "team", "y": "score"},
            }
        ],
    },
    "strip",
)
