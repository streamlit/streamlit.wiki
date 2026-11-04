"""Check the P0.2 layout recipes against st.grid (layout queue P0.2, after #17800)."""

import altair as alt
import numpy as np
import pandas as pd
import plotly.express as px
from PIL import Image, ImageOps

import streamlit as st

st.set_page_config(layout="wide")
st.sidebar.write("Filters")

rng = np.random.default_rng(0)
line = pd.DataFrame(rng.standard_normal((60, 2)).cumsum(axis=0), columns=["a", "b"])
bars = pd.DataFrame({"v": rng.integers(1, 10, 12)})
df = pd.DataFrame(rng.standard_normal((40, 4)), columns=list("abcd"))
kpis = [
    ("Revenue", "$1.2M", "+8%"),
    ("Users", "762k", "+12%"),
    ("Orders", "1.4k", "+5%"),
    ("Refunds", "312", "-2%"),
    ("Conversion", "3.4%", "+0.2%"),
    ("Avg. order value", "$84", "+1%"),
    ("Churn", "1.1%", "-0.1%"),
    ("NPS", "48", "+3"),
]

# --- G1: KPI walls -------------------------------------------------------------
st.header("G1 KPI walls")
for n in [6, 8]:
    with st.grid(4, key=f"g1_grid4_{n}"):
        for label, value, delta in kpis[:n]:
            st.metric(label, value, delta, border=True, height="stretch")
with st.grid(key="g1_auto_8"):
    for label, value, delta in kpis:
        st.metric(label, value, delta, border=True, height="stretch")
with st.container(key="g1_columns_6"):
    for start in range(0, 6, 4):
        for col, (label, value, delta) in zip(st.columns(4), kpis[start : start + 4]):
            col.metric(label, value, delta, border=True, height="stretch")
# Mixed metric parts: one without a delta.
with st.grid(3, key="g1_mixed_nostretch"):
    st.metric("Revenue", "$1.2M", "+8%", chart_data=[1, 3, 2, 4], border=True)
    st.metric("Users", "762k", "+12%", border=True)
    st.metric("Orders", "1.4k", border=True)

# --- G2: equal-height cards ----------------------------------------------------
st.header("G2 equal-height cards")
for mode in ["content", "stretch"]:
    with st.grid(3, key=f"g2_{mode}"):
        for i, n in enumerate([1, 4, 2]):
            with st.container(border=True, height=mode, key=f"g2_{mode}_{i}"):
                for j in range(n):
                    st.write(f"Line {j}")
with st.grid(3, border=True, key="g2_cellborder"):
    for i, n in enumerate([1, 4, 2]):
        with st.container(key=f"g2_cellborder_{i}"):
            for j in range(n):
                st.write(f"Line {j}")

# --- G3: stretch through a plain wrapper inside a grid cell --------------------
st.header("G3 wrapper")
grid = st.grid(2, key="g3")
with grid.cell():
    with st.container(key="g3_wrap"):
        with st.container(border=True, height="stretch", key="g3_card"):
            st.write("Short")
with grid.container(border=True, height="stretch", key="g3_tall"):
    for j in range(6):
        st.write(f"Line {j}")


# --- G4: fragments in a grid ---------------------------------------------------
st.header("G4 fragments")


@st.fragment(parallel=True)
def card_inside(n: int, key: str) -> None:
    with st.container(border=True, height="stretch", key=key):
        for j in range(n):
            st.write(f"Line {j}")


@st.fragment(parallel=True)
def body(n: int) -> None:
    for j in range(n):
        st.write(f"Line {j}")


with st.grid(2, key="g4_inside"):
    card_inside(2, "g4_inside_a")
    card_inside(6, "g4_inside_b")

grid = st.grid(2, key="g4_outside")
with grid.container(border=True, height="stretch", key="g4_outside_a"):
    st.subheader("A")
    body(2)
with grid.container(border=True, height="stretch", key="g4_outside_b"):
    st.subheader("B")
    body(6)

# --- G5: bento with metrics ----------------------------------------------------
st.header("G5 bento metrics")
grid = st.grid(3, key="g5_content")
with grid.cell(column_span=2, row_span=3):
    with st.container(border=True, height="stretch", key="g5_content_big"):
        st.subheader("Trend")
        st.line_chart(line, height=360)
for label, value, delta in kpis[:3]:
    grid.metric(label, value, delta, border=True, height="stretch")

grid = st.grid(3, row_height=140, key="g5_fixed")
with grid.cell(column_span=2, row_span=3):
    with st.container(border=True, height="stretch", key="g5_fixed_big"):
        st.subheader("Trend")
        st.line_chart(line, height="stretch")
for label, value, delta in kpis[:3]:
    grid.metric(label, value, delta, border=True, height="stretch")

# --- G6: bento with stacked charts ---------------------------------------------
st.header("G6 bento charts")
for row_height in ["content", 220]:
    grid = st.grid(3, row_height=row_height, key=f"g6_{row_height}")
    with grid.cell(column_span=2, row_span=2):
        with st.container(border=True, height="stretch", key=f"g6_{row_height}_big"):
            st.markdown("**Trend**")
            st.line_chart(line, height="stretch")
    with grid.container(border=True, height="stretch", key=f"g6_{row_height}_a"):
        st.bar_chart(bars, height="stretch")
    with grid.container(border=True, height="stretch", key=f"g6_{row_height}_b"):
        st.dataframe(df, height="stretch")

# --- G7: fixed-height region with a grid ---------------------------------------
st.header("G7 fixed region")
grid = st.grid(3, height=480, key="g7_height")
with grid.cell(column_span=2, row_span=2):
    with st.container(border=True, height="stretch", key="g7_height_big"):
        st.line_chart(line, height="stretch")
with grid.container(border=True, height="stretch", key="g7_height_a"):
    st.bar_chart(bars, height="stretch")
with grid.container(border=True, height="stretch", key="g7_height_b"):
    st.line_chart(line, height="stretch")

with st.container(height=480, border=False, key="g7_box"):
    grid = st.grid(3, height="stretch", key="g7_stretch")
    with grid.cell(column_span=2, row_span=2):
        with st.container(border=True, height="stretch", key="g7_stretch_big"):
            st.line_chart(line, height="stretch")
    with grid.container(border=True, height="stretch", key="g7_stretch_a"):
        st.bar_chart(bars, height="stretch")
    with grid.container(border=True, height="stretch", key="g7_stretch_b"):
        st.line_chart(line, height="stretch")

# --- G8: gallery images --------------------------------------------------------
st.header("G8 images")
images = [
    Image.new("RGB", size, color)
    for size, color in [
        ((400, 300), "red"),
        ((300, 450), "green"),
        ((500, 250), "blue"),
    ]
]
for mode in ["raw", "fit"]:
    with st.grid(3, key=f"g8_{mode}"):
        for i, img in enumerate(images):
            with st.container(border=True, height="stretch", key=f"g8_{mode}_{i}"):
                if mode == "raw":
                    st.image(img)
                else:
                    st.image(ImageOps.fit(img, (400, 300)), width="stretch")
                st.markdown(f"**Item {i}**")

# --- G9: charts side by side ---------------------------------------------------
st.header("G9 charts")
fig = px.line(line, y="a")
option = {
    "xAxis": {"type": "category", "data": list(range(12))},
    "yAxis": {"type": "value"},
    "series": [{"type": "line", "data": [int(v) for v in bars["v"]]}],
}
for mode in ["default", "stretch"]:
    kwargs = {} if mode == "default" else {"height": "stretch"}
    with st.grid(3, key=f"g9_{mode}"):
        st.line_chart(line, **kwargs)
        st.plotly_chart(fig, **kwargs)
        st.echarts_chart(option, **kwargs)

# --- G10: composition charts in grid cells -------------------------------------
st.header("G10 compositions")
small = pd.DataFrame({"x": range(30), "y": range(30), "g": ["p", "q"] * 15})
base = alt.Chart(small).mark_line().encode(x="x:Q", y="y:Q")
for row_height in ["content", 260]:
    with st.grid(2, row_height=row_height, key=f"g10_{row_height}"):
        with st.container(border=True, height="stretch", key=f"g10_{row_height}_comp"):
            st.altair_chart(alt.vconcat(base, base), height="stretch")
        with st.container(
            border=True, height="stretch", key=f"g10_{row_height}_single"
        ):
            st.altair_chart(base, height="stretch")
    st.write("After the grid")

# --- G11: stretch cards inside grid.cell() in content rows --------------------
st.header("G11 cell wrappers")
grid = st.grid(2, key="g11_cell")
with grid.cell():
    with st.container(border=True, height="stretch", key="g11_cell_short"):
        st.write("Short card in grid.cell()")
with grid.container(border=True, height="stretch", key="g11_cell_tall"):
    for j in range(6):
        st.write(f"Line {j}")

grid = st.grid(3, key="g11_colspan")
with grid.cell(column_span=2):
    with st.container(border=True, height="stretch", key="g11_colspan_short"):
        st.write("Short card spanning two columns")
with grid.container(border=True, height="stretch", key="g11_colspan_tall"):
    for j in range(6):
        st.write(f"Line {j}")

grid = st.grid(2, key="g11_rowspan")
with grid.cell(row_span=2):
    with st.container(border=True, height="stretch", key="g11_rowspan_short"):
        st.write("Short card spanning two rows")
for i in range(2):
    with grid.container(border=True, height="stretch", key=f"g11_rowspan_side_{i}"):
        for j in range(4):
            st.write(f"Line {j}")

grid = st.grid(3, key="g11_rowspan_chart")
with grid.cell(column_span=2, row_span=2):
    st.line_chart(line, height="stretch")
with grid.container(border=True, height="stretch", key="g11_rowspan_chart_a"):
    st.bar_chart(bars, height="stretch")
with grid.container(border=True, height="stretch", key="g11_rowspan_chart_b"):
    st.bar_chart(bars, height="stretch")

# --- G12: bento recipes for the skill ------------------------------------------
st.header("G12 bento recipes")
with st.container(key="g12_cellborder"):
    grid = st.grid(3, row_height=220, border=True)
    with grid.cell(column_span=2, row_span=2):
        st.markdown("**Revenue**")
        st.line_chart(line, height="stretch")
    grid.bar_chart(bars, height="stretch")
    grid.dataframe(df, height="stretch")

with st.container(key="g12_cards"):
    grid = st.grid(3, row_height=232)
    with grid.cell(column_span=2, row_span=2):
        with st.container(border=True, height="stretch"):
            st.markdown("**Revenue**")
            st.line_chart(line, height="stretch")
    with grid.container(border=True, height="stretch"):
        st.bar_chart(bars, height="stretch")
    with grid.container(border=True, height="stretch"):
        st.dataframe(df, height="stretch")
st.write("After the bento")
