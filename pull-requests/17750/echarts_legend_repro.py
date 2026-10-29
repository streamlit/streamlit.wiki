import streamlit as st

names = [f"Series {i}" for i in range(12)]
left, right = st.columns(2)
with left:
    st.echarts_chart(
        {
            "legend": {"top": 0, "selected": {"B": False}},
            "xAxis": {"type": "category", "data": ["Mon", "Tue", "Wed"]},
            "yAxis": {"type": "value"},
            "series": [
                {"name": "A", "type": "line", "data": [1, 3, 2]},
                {"name": "B", "type": "line", "data": [2, 1, 3]},
                {"name": "C", "type": "bar", "data": [3, 2, 1]},
            ],
            "animation": False,
        },
        key="legend_toggle",
        height=260,
    )
with right:
    st.echarts_chart(
        {
            "legend": {"type": "scroll", "top": 0},
            "xAxis": {"type": "category", "data": ["Mon", "Tue"]},
            "yAxis": {"type": "value"},
            "series": [{"name": n, "type": "bar", "data": [1, 2]} for n in names],
            "animation": False,
        },
        key="legend_scroll",
        height=260,
    )
