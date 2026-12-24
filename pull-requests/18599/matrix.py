"""One layout case per page load: ?case=<name>. Measured by measure.py."""

import numpy as np
import pandas as pd
import plotly.express as px

import streamlit as st

st.set_page_config(layout="wide")

df = pd.DataFrame({"x": range(20), "y": [i % 7 for i in range(20)]})
tall_df = pd.DataFrame(np.arange(200).reshape(40, 5))
S = "stretch"


def metric(i, **kw):
    kw.setdefault("height", S)
    st.metric(
        f"Metric {i}", "44.4%", "+4.4 pts",
        delta_description="vs. previous period", border=True, **kw,
    )


def row(**kw):
    return st.container(horizontal=True, key="row", **kw)


def metrics(n=3):
    for i in range(n):
        metric(i)


def text_card(lines, **kw):
    with st.container(border=True, **kw):
        for i in range(lines):
            st.write(f"Line {i}")


def narrow():
    """A column where each metric and chart takes its own line."""
    return st.columns([1, 3])[0]


ELEMENTS = {
    "metric": lambda: metric(0),
    "vega": lambda: st.line_chart(df, x="x", y="y", height=S),
    "plotly": lambda: st.plotly_chart(px.line(df, x="x", y="y"), height=S),
    "echarts": lambda: st.echarts_chart(
        {"xAxis": {"type": "category"}, "yAxis": {}, "series": [{"type": "line", "data": [1, 3, 2]}]},
        height=S,
    ),
    "dataframe": lambda: st.dataframe(tall_df, height=S),
    "text_area": lambda: st.text_area("Area", "line\n" * 60, height=S),
    "code": lambda: st.code("\n".join(map(str, range(80))), height=S),
    "iframe": lambda: st.iframe("<div style='height:900px;background:#cde'>x</div>", height=S),
    "card": lambda: text_card(1, height=S),
    "tall_card": lambda: text_card(20, height=S),
    "tabs": lambda: _tabs(),
    "graphviz": lambda: st.graphviz_chart("digraph { a -> b -> c -> a }", height=S),
    "map": lambda: st.map(pd.DataFrame({"lat": [37.76], "lon": [-122.4]}), height=S),
    "skeleton": lambda: st.skeleton(height=S),
}


def _tabs():
    for tab in st.tabs(["A"], height=S):
        with tab:
            for i in range(20):
                st.write(f"Tab line {i}")


def issue_card():
    left, right = st.columns([3, 2])
    with left.card("Tall neighbor"):
        st.container(height=360, border=True)
    with right.card("Short card"), row():
        metrics()


def issue_no_card():
    left, right = st.columns([3, 2])
    with left:
        st.container(height=360, border=True)
    with right, row():
        metrics()


def content_no_neighbor():
    with narrow(), row():
        metrics()


def content_no_columns():
    with st.container(width=300), row():
        metrics()


def content_two_plus_one():
    with st.columns([2, 2])[0], row():
        metrics()


def content_unequal_line():
    with row():
        metric(0)
        text_card(8)
        metric(1)


def content_unequal_two_lines():
    with st.container(width=560), row():
        text_card(6, width=250)
        metric(0, width=250)
        text_card(2, width=250)
        metric(1, width=250)


def content_chart_lines():
    with narrow(), row():
        ELEMENTS["vega"]()
        metric(0)
        ELEMENTS["dataframe"]()


def content_nested_stretch_card():
    with narrow(), row():
        for _ in range(3):
            with st.container(border=True, height=S):
                metric(0)


def content_single_line():
    with row():
        metrics()


def content_nowrap():
    with row(wrap=False):
        metrics()
        text_card(8)


def stretch_in_content_columns():
    left, right = st.columns([3, 2])
    with left:
        st.container(height=700, border=True)
    with right, row(height=S):
        metrics()


def stretch_single_line_beside_taller():
    left, right = st.columns([1, 3])
    with left:
        st.container(height=500, border=True)
    with right, row(height=S):
        metrics()


def fixed_wrapped_metrics():
    with narrow(), row(height=400):
        metrics()


def fixed_wrapped_two_metrics():
    with narrow(), row(height=400):
        metrics(2)


def fixed_wrapped_two_charts():
    with narrow(), row(height=400):
        ELEMENTS["vega"]()
        ELEMENTS["vega"]()


def fixed_wrapped_chart_below_tall_card():
    with narrow(), row(height=400):
        text_card(12)
        ELEMENTS["vega"]()


def fixed_wrapped_dataframes():
    with narrow(), row(height=400):
        ELEMENTS["dataframe"]()
        ELEMENTS["dataframe"]()


def fixed_nowrap():
    with row(height=400, wrap=False):
        metrics(2)
        ELEMENTS["vega"]()


def fixed_card_stretch_row_wrapped():
    """A wrapped stretch row between siblings in a fixed-height card."""
    with narrow(), st.container(height=600, border=True):
        st.write("Title")
        with row(height=S):
            metrics()
        st.write("Footer in card")


def fixed_card_content_row_wrapped():
    with narrow(), st.container(height=600, border=True):
        st.write("Title")
        with row():
            metrics()
        st.write("Footer in card")


def fixed_card_stretch_row_single():
    with st.container(height=600, border=True):
        st.write("Title")
        with row(height=S):
            metric(0)
            ELEMENTS["vega"]()
        st.write("Footer in card")


def grid_content():
    grid = st.grid(3)
    with grid.cell():
        text_card(16)
    with grid.cell(), row():
        metrics()
    with grid.cell():
        st.write("Cell")


def grid_fixed():
    grid = st.grid(3, row_height=600)
    with grid.cell(), row():
        metrics()
    with grid.cell(), st.container(key="row2", horizontal=True, height=S):
        metrics()


def _fixed_card(*body, height=600):
    with narrow(), st.container(height=height, border=True):
        st.write("Title")
        with row(height=S):
            for b in body:
                b()
        st.write("Footer in card")


def fixed_card_stretch_row_two_charts():
    _fixed_card(ELEMENTS["vega"], ELEMENTS["vega"])


def fixed_card_stretch_row_metrics_and_chart():
    _fixed_card(ELEMENTS["metric"], lambda: metric(1), ELEMENTS["vega"])


def fixed_card_stretch_row_tall_card_and_chart():
    _fixed_card(lambda: text_card(12), ELEMENTS["vega"])


def fixed_card_stretch_row_wrapped_overfull():
    _fixed_card(lambda: metrics(4), height=400)


def fixed_wrapped_code():
    with narrow(), row(height=400):
        ELEMENTS["code"]()
        metric(0)


def fixed_card_stretch_row_code():
    _fixed_card(ELEMENTS["code"], lambda: metric(0))


def fixed_two_lines_mixed():
    """Pixel-height row where a chart and two metrics share two lines."""
    with st.columns([2, 2])[0], row(height=400):
        metrics(2)
        ELEMENTS["vega"]()


def tabs_fixed_wrapped():
    with narrow():
        for tab in st.tabs(["A"], height=400):
            with tab, row(height=S):
                metrics()


def form_content_wrapped():
    with narrow(), st.form("f"), row():
        metrics()
        st.form_submit_button("Go")


CASES = {
    name: fn
    for name, fn in list(globals().items())
    if callable(fn)
    and name.startswith(("issue_", "content_", "stretch_", "fixed_", "grid_", "tabs_", "form_"))
}
for el_name, render in ELEMENTS.items():

    def _fixed(render=render):
        with row(height=400):
            metric(9)
            render()

    def _content(render=render):
        with st.container(width=300), row():
            metric(9)
            render()

    CASES[f"el_fixed_single_{el_name}"] = _fixed
    CASES[f"el_content_wrapped_{el_name}"] = _content

name = st.query_params.get("case")
if name:
    CASES[name]()
    st.subheader("Below", anchor=False)
else:
    st.write("CASES:" + ",".join(CASES))
