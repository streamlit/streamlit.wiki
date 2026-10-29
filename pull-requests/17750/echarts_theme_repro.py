import streamlit as st

st.set_page_config(layout="wide")

FUNNEL_DATA = [
    {"name": "Leads", "value": 100},
    {"name": "Qualified", "value": 70},
    {"name": "Proposal", "value": 45},
    {"name": "Won", "value": 30},
]

row1 = st.columns(4)
with row1[0]:
    st.caption("funnel, default (outside) labels")
    st.echarts_chart(
        {"series": [{"type": "funnel", "data": FUNNEL_DATA}]}, key="funnel_out"
    )
with row1[1]:
    st.caption("funnel, inside labels")
    st.echarts_chart(
        {
            "series": [
                {"type": "funnel", "label": {"position": "inside"}, "data": FUNNEL_DATA}
            ]
        },
        key="funnel_in",
    )
with row1[2]:
    st.caption("sunburst")
    st.echarts_chart(
        {
            "series": [
                {
                    "type": "sunburst",
                    "data": [
                        {
                            "name": "A",
                            "children": [
                                {"name": "A1", "value": 4},
                                {"name": "A2", "value": 3},
                            ],
                        },
                        {
                            "name": "B",
                            "children": [
                                {"name": "B1", "value": 5},
                                {"name": "B2", "value": 2},
                            ],
                        },
                    ],
                }
            ]
        },
        key="sunburst",
    )
with row1[3]:
    st.caption("candlestick")
    st.echarts_chart(
        {
            "xAxis": {"type": "category", "data": ["Mon", "Tue", "Wed", "Thu"]},
            "yAxis": {"type": "value", "scale": True},
            "series": [
                {
                    "type": "candlestick",
                    "data": [
                        [20, 34, 10, 38],
                        [40, 35, 30, 50],
                        [31, 38, 33, 44],
                        [38, 15, 5, 42],
                    ],
                }
            ],
        },
        key="candle",
    )

row2 = st.columns(4)
with row2[0]:
    st.caption("bar, selected (click a bar)")
    st.echarts_chart(
        {
            "xAxis": {"type": "category", "data": ["Mon", "Tue", "Wed", "Thu"]},
            "yAxis": {"type": "value"},
            "series": [
                {"type": "bar", "selectedMode": "multiple", "data": [120, 200, 150, 80]}
            ],
        },
        on_select="rerun",
        key="bar_sel",
    )
with row2[1]:
    st.caption("scatter, selected")
    st.echarts_chart(
        {
            "xAxis": {"type": "value"},
            "yAxis": {"type": "value"},
            "series": [
                {
                    "type": "scatter",
                    "selectedMode": "multiple",
                    "symbolSize": 14,
                    "data": [[1, 2], [2, 4], [3, 3], [4, 5], [5, 1]],
                }
            ],
        },
        on_select="rerun",
        key="scatter_sel",
    )
with row2[2]:
    st.caption("heatmap, selected")
    st.echarts_chart(
        {
            "xAxis": {"type": "category", "data": ["a", "b", "c"]},
            "yAxis": {"type": "category", "data": ["x", "y", "z"]},
            "visualMap": {"min": 0, "max": 10, "show": False},
            "series": [
                {
                    "type": "heatmap",
                    "selectedMode": "multiple",
                    "data": [
                        [i, j, (i * 3 + j) % 10] for i in range(3) for j in range(3)
                    ],
                }
            ],
        },
        on_select="rerun",
        key="heat_sel",
    )
with row2[3]:
    st.caption("funnel, selected")
    st.echarts_chart(
        {
            "series": [
                {"type": "funnel", "selectedMode": "multiple", "data": FUNNEL_DATA}
            ]
        },
        on_select="rerun",
        key="funnel_sel",
    )

row3 = st.columns(4)
with row3[0]:
    st.caption("line, default symbols + cross axisPointer (hover)")
    st.echarts_chart(
        {
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "cross"}},
            "xAxis": {"type": "category", "data": ["Mon", "Tue", "Wed", "Thu", "Fri"]},
            "yAxis": {"type": "value"},
            "series": [
                {"type": "line", "data": [120, 200, 150, 80, 170]},
                {"type": "line", "data": [60, 90, 110, 140, 100]},
            ],
        },
        key="line_cross",
    )
with row3[1]:
    st.caption("toolbox with dataView (default top-right)")
    st.echarts_chart(
        {
            "toolbox": {"feature": {"dataView": {}, "saveAsImage": {}, "restore": {}}},
            "xAxis": {"type": "category", "data": ["Mon", "Tue", "Wed", "Thu"]},
            "yAxis": {"type": "value"},
            "series": [{"type": "bar", "data": [120, 200, 150, 80]}],
        },
        key="toolbox",
    )
with row3[2]:
    st.caption("sankey + graph selected")
    st.echarts_chart(
        {
            "series": [
                {
                    "type": "sankey",
                    "selectedMode": "multiple",
                    "data": [{"name": "a"}, {"name": "b"}, {"name": "c"}],
                    "links": [
                        {"source": "a", "target": "b", "value": 5},
                        {"source": "a", "target": "c", "value": 3},
                    ],
                }
            ]
        },
        on_select="rerun",
        key="sankey_sel",
    )
with row3[3]:
    st.caption("pictorialBar selected")
    st.echarts_chart(
        {
            "xAxis": {"type": "category", "data": ["a", "b", "c"]},
            "yAxis": {"type": "value"},
            "series": [
                {
                    "type": "pictorialBar",
                    "selectedMode": "multiple",
                    "symbol": "rect",
                    "data": [3, 5, 2],
                }
            ],
        },
        on_select="rerun",
        key="pictorial_sel",
    )
