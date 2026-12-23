"""Repro for #18513: tree-structured ECharts series report shifted data_indices."""

import streamlit as st

FLAT = [
    {"name": "Alpha", "value": 40},
    {"name": "Beta", "value": 30},
    {"name": "Gamma", "value": 20},
]
NESTED = [
    {
        "name": "A",
        "value": 60,
        "children": [{"name": "A1", "value": 35}, {"name": "A2", "value": 25}],
    },
    {
        "name": "B",
        "value": 40,
        "children": [{"name": "B1", "value": 25}, {"name": "B2", "value": 15}],
    },
]


def flatten(items):
    """List items depth-first, each parent before its children."""
    for item in items:
        yield item
        yield from flatten(item.get("children", []))


def show(key, series, data):
    series = {"selectedMode": "single", "data": data, "animation": False, **series}
    event = st.echarts_chart(
        {"series": [series], "tooltip": {"formatter": "tip:{b}"}}, key=key, on_select="rerun", height=260
    )
    nodes = [n["name"] for n in flatten(data)]
    for group in event.selection.selected:
        idx = group["data_indices"]
        names = [nodes[i] if i < len(nodes) else "IndexError" for i in idx]
        st.text(f"{key}: indices={idx} items={names}")
    if not event.selection.selected:
        st.text(f"{key}: none")


CLICK = {"nodeClick": False}
TREE = {"type": "tree", "expandAndCollapse": False, "symbolSize": 24,
        "label": {"show": True}}
show("treemap", {"type": "treemap", **CLICK}, FLAT)
show("sunburst", {"type": "sunburst", **CLICK}, FLAT)
show("pie", {"type": "pie"}, FLAT)
show("tree", TREE, [{"name": "Only"}])
show("nested_treemap", {"type": "treemap", **CLICK}, NESTED)
show("nested_sunburst", {"type": "sunburst", **CLICK}, NESTED)
show("nested_tree", TREE, [{"name": "Root", "children": NESTED}])
show("series_treemap", {"type": "treemap", "selectedMode": "series", **CLICK}, FLAT)
