"""Verify the S1-S8 layout recipes before documenting them (layout queue P0.2)."""

import time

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

# --- S2: fragments and stretch cards -------------------------------------------
st.header("S2 fragments")


@st.fragment(parallel=True)
def parallel_card_inside(n: int, key: str) -> None:
    with st.container(border=True, height="stretch", key=key):
        st.markdown("**Card built inside the fragment**")
        for i in range(n):
            st.write(f"Line {i}")


c1, c2 = st.columns(2)
with c1:
    parallel_card_inside(2, "s2_inside_a")
with c2:
    parallel_card_inside(6, "s2_inside_b")


@st.cache_data
def slow_load(n: int) -> list[str]:
    time.sleep(1)
    return [f"Line {i}" for i in range(n)]


@st.fragment(parallel=True)
def parallel_body(n: int, key: str) -> None:
    with st.skeleton(height=120):
        for line_text in slow_load(n):
            st.write(line_text)
    st.button("Refresh", key=f"{key}_btn")


c1, c2 = st.columns(2)
with c1.container(border=True, height="stretch", key="s2_par_a"):
    st.subheader("Parallel A")
    parallel_body(2, "s2_par_a")
with c2.container(border=True, height="stretch", key="s2_par_b"):
    st.subheader("Parallel B")
    parallel_body(6, "s2_par_b")


@st.fragment
def regular_body(n: int, key: str) -> None:
    for i in range(n):
        st.write(f"Line {i}")
    st.button("Refresh", key=f"{key}_btn")


c1, c2 = st.columns(2)
with c1.container(border=True, height="stretch", key="s2_reg_a"):
    st.subheader("Regular A")
    regular_body(2, "s2_reg_a")
with c2.container(border=True, height="stretch", key="s2_reg_b"):
    st.subheader("Regular B")
    regular_body(6, "s2_reg_b")

# --- S3: stretch propagation through wrappers ----------------------------------
st.header("S3 propagation")
c1, c2 = st.columns(2)
with c1:
    with st.container(key="s3_plain_wrap"):
        with st.container(border=True, height="stretch", key="s3_plain_card"):
            st.write("Short card in a plain wrapper")
with c2.container(border=True, height="stretch", key="s3_tall_a"):
    for i in range(6):
        st.write(f"Line {i}")

c1, c2 = st.columns(2)
with c1:
    with st.container(height="stretch", key="s3_stretch_wrap"):
        with st.container(border=True, height="stretch", key="s3_stretch_card"):
            st.write("Short card in a stretch wrapper")
with c2.container(border=True, height="stretch", key="s3_tall_b"):
    for i in range(6):
        st.write(f"Line {i}")

# --- S4: mixed chart libraries -------------------------------------------------
st.header("S4 mixed charts")
fig = px.line(line, y="a")
echarts_option = {
    "xAxis": {"type": "category", "data": list(range(12))},
    "yAxis": {"type": "value"},
    "series": [{"type": "line", "data": [int(v) for v in bars["v"]]}],
}
for mode in ["default", 300, "stretch"]:
    kwargs = {} if mode == "default" else {"height": mode}
    card_height = "stretch" if mode == "stretch" else "content"
    c1, c2, c3 = st.columns(3)
    with c1.container(border=True, height=card_height, key=f"s4_vega_{mode}"):
        st.line_chart(line, **kwargs)
    with c2.container(border=True, height=card_height, key=f"s4_plotly_{mode}"):
        st.plotly_chart(fig, **kwargs)
    with c3.container(border=True, height=card_height, key=f"s4_echarts_{mode}"):
        st.echarts_chart(echarts_option, **kwargs)

# --- S5: bento -----------------------------------------------------------------
st.header("S5 bento")
with st.container(key="s5_metrics_row"):
    big, side = st.columns([2, 1])
    with big.container(border=True, key="s5_big"):
        st.subheader("Trend")
        st.line_chart(line, height=360)
    with side:
        st.metric("Revenue", "$1.2M", "+8%", border=True, height="stretch")
        st.metric("Users", "762k", "+12%", border=True, height="stretch")
        st.metric("Orders", "1.4k", "+5%", border=True, height="stretch")

big, side = st.columns([2, 1])
with big.container(border=True, key="s5c_big"):
    st.subheader("Trend")
    st.line_chart(line, height=360)
with side:
    with st.container(border=True, height="stretch", key="s5c_a"):
        st.bar_chart(bars, height="stretch")
    with st.container(border=True, height="stretch", key="s5c_b"):
        st.line_chart(line, height="stretch")

# --- S6: fixed region ----------------------------------------------------------
st.header("S6 fixed region")
with st.container(height=480, horizontal=True, border=False, key="s6_region"):
    with st.container(border=True, height="stretch", key="s6_big"):
        st.markdown("**Trend**")
        st.line_chart(line, height="stretch")
    with st.container(width=320, height="stretch", key="s6_side"):
        with st.container(border=True, height="stretch", key="s6_a"):
            st.bar_chart(bars, height="stretch")
        with st.container(border=True, height="stretch", key="s6_b"):
            st.dataframe(df, height="stretch")

with st.container(height=480, border=False, key="b6_region"):
    big, side = st.columns([2, 1])
    with big.container(border=True, height="stretch", key="b6_big"):
        st.line_chart(line, height="stretch")
    with side:
        with st.container(border=True, height="stretch", key="b6_a"):
            st.bar_chart(bars, height="stretch")
        with st.container(border=True, height="stretch", key="b6_b"):
            st.line_chart(line, height="stretch")

# --- S7: composition charts ----------------------------------------------------
st.header("S7 composition charts")
small = pd.DataFrame({"x": range(30), "y": range(30), "g": ["p", "q"] * 15})
base = alt.Chart(small).mark_line().encode(x="x:Q", y="y:Q")
compositions = {
    "hconcat": alt.hconcat(base, base),
    "vconcat": alt.vconcat(base, base),
    "facet": base.facet(column="g:N"),
}
for name, chart in compositions.items():
    cols = st.columns(4)
    for col, mode in zip(cols, ["stretch", "content", 250, "single"]):
        with col.container(border=True, height="stretch", key=f"s7_{name}_{mode}"):
            if mode == "single":
                st.altair_chart(base, height="stretch")
            else:
                st.altair_chart(chart, height=mode)

# --- S1: KPI rows --------------------------------------------------------------
st.header("S1 KPI rows")
metrics = [
    ("Revenue", "$1.2M", "+8%"),
    ("Users", "762k", "+12%"),
    ("Orders", "1.4k", "+5%"),
    ("Refunds", "312", "-2%"),
    ("Conversion", "3.4%", "+0.2%"),
    ("Avg. order value", "$84", "+1%"),
    ("Churn", "1.1%", "-0.1%"),
    ("NPS", "48", "+3"),
]
for n in [5, 6, 8]:
    with st.container(horizontal=True, key=f"s1_h{n}"):
        for label, value, delta in metrics[:n]:
            st.metric(label, value, delta, border=True)

with st.container(key="s1_chunked"):
    for start in range(0, len(metrics), 4):
        for col, (label, value, delta) in zip(
            st.columns(4), metrics[start : start + 4]
        ):
            col.metric(label, value, delta, border=True)

# --- S8: gallery images --------------------------------------------------------
st.header("S8 images")
images = [
    Image.new("RGB", size, color)
    for size, color in [
        ((400, 300), "red"),
        ((300, 450), "green"),
        ((500, 250), "blue"),
    ]
]
with st.container(key="s8_raw"):
    for col, (i, img) in zip(st.columns(3), enumerate(images)):
        with col.container(border=True, height="stretch", key=f"s8_raw_{i}"):
            st.image(img)
            st.markdown(f"**Item {i}**")
with st.container(key="s8_fit"):
    for col, (i, img) in zip(st.columns(3), enumerate(images)):
        with col.container(border=True, height="stretch", key=f"s8_fit_{i}"):
            st.image(ImageOps.fit(img, (400, 300)))
            st.markdown(f"**Item {i}**")

# --- S7b: composition charts with an integer height, followed by text ----------
st.header("S7b composition overflow")
for name, chart in compositions.items():
    for mode in ["content", 250]:
        with st.container(border=True, key=f"s7b_{name}_{mode}"):
            st.altair_chart(chart, height=mode)
            st.write("After the chart")

# --- S7c: size composition views in Altair -------------------------------------
st.header("S7c sized views")
sized = {
    "hconcat": alt.hconcat(base.properties(height=150), base.properties(height=150)),
    "vconcat": alt.vconcat(base.properties(height=120), base.properties(height=120)),
    "facet": base.properties(height=150).facet(column="g:N"),
}
for name, chart in sized.items():
    with st.container(border=True, key=f"s7b_sized_{name}"):
        st.altair_chart(chart)
        st.write("After the chart")
