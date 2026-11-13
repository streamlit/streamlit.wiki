"""After the fix: inspect the repro charts through the typed AppTest node."""

from __future__ import annotations

from streamlit.testing.v1 import AppTest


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
print("=== typed node API")
print("at.echarts_chart:", at.echarts_chart)
print("at.main.echarts_chart count:", len(at.main.echarts_chart))
plain, pick, frame = at.echarts_chart
print("plain.spec:", plain.spec)
print("plain.value == plain.spec:", plain.value == plain.spec)
print("plain theme/renderer/alt:", plain.theme, plain.renderer, repr(plain.alt))
print("plain.key:", plain.key)
print("at.echarts_chart(key='pick').key:", at.echarts_chart(key="pick").key)
print("pick theme/renderer/alt:", pick.theme, pick.renderer, pick.alt)
print("pick.value:", pick.value)
name = frame.spec["dataset"]["source"]["name"]
print("frame dataset.source placeholder:", frame.spec["dataset"]["source"])
print("frame.datasets[name]:")
print(frame.datasets[name])
