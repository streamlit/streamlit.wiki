"""Repro: AppTest has no typed node or accessor for st.echarts_chart."""

from __future__ import annotations

import json

from streamlit.testing.v1 import AppTest
from streamlit.testing.v1.element_tree import UnknownElement


def script() -> None:
    import pandas as pd

    import streamlit as st

    option = {
        "xAxis": {"type": "category", "data": ["Mon", "Tue"]},
        "yAxis": {"type": "value"},
        "series": [{"type": "bar", "data": [120, 200]}],
    }
    st.echarts_chart(option, theme=None, renderer="svg", alt="Weekly sales")
    st.echarts_chart(
        {
            "series": [{"type": "bar", "selectedMode": "single", "data": [1, 2]}],
        },
        key="pick",
        on_select="rerun",
    )
    st.echarts_chart(
        {
            "dataset": {"source": pd.DataFrame({"x": ["a", "b"], "y": [1, 2]})},
            "xAxis": {"type": "category"},
            "yAxis": {},
            "series": [{"type": "bar"}],
        }
    )


at = AppTest.from_function(script, default_timeout=60).run()
print("exceptions:", list(at.exception))

nodes = at.get("echarts_chart")
print("count:", len(nodes))
for i, node in enumerate(nodes):
    print(f"--- node {i}")
    print(
        "  class:",
        type(node).__name__,
        "| UnknownElement:",
        isinstance(node, UnknownElement),
    )
    print("  key:", node.key)
    print("  .value:", repr(node.value)[:120])
    print("  type(.spec):", type(node.spec).__name__)
    print("  json.loads(node.proto.spec):", json.loads(node.proto.spec))
    print(
        "  theme:",
        repr(node.proto.theme),
        "renderer:",
        node.proto.renderer,
        "alt set:",
        node.proto.HasField("alt"),
        "selection_activated:",
        node.proto.selection_activated,
        "datasets:",
        [d.name[:8] for d in node.proto.datasets],
    )

print("--- typed accessor")
try:
    print(at.echarts_chart)
except AttributeError as ex:
    print("at.echarts_chart -> AttributeError:", ex)
try:
    print(at.main.echarts_chart)
except AttributeError as ex:
    print("at.main.echarts_chart -> AttributeError:", ex)

print("--- set_value on the keyed selection chart")
try:
    nodes[1].set_value({"selection": {"selected": [], "areas": []}})
except Exception as ex:
    print(type(ex).__name__, ":", ex)

print("--- seeding a keyed selection chart through session_state")
at2 = AppTest.from_function(script, default_timeout=60)
at2.session_state["pick"] = {"selection": {"selected": [], "areas": []}}
at2.run()
print("exceptions:", [e.value[:200] for e in at2.exception])
