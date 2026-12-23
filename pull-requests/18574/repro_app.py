"""Repro for layout queue P0.3 (B3, B4): stretch map, pydeck, and skeleton."""

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

st.set_page_config(layout="wide")

rng = np.random.default_rng(0)
df = pd.DataFrame(rng.normal(size=(40, 4)), columns=list("abcd"))
pts = pd.DataFrame(
    {"lat": 37.76 + rng.normal(size=60) / 50, "lon": -122.4 + rng.normal(size=60) / 50}
)


def deck() -> pdk.Deck:
    return pdk.Deck(
        map_style=None,
        initial_view_state=pdk.ViewState(latitude=37.76, longitude=-122.4, zoom=11),
        layers=[
            pdk.Layer(
                "ScatterplotLayer", data=pts, get_position="[lon, lat]", get_radius=200
            )
        ],
    )


def lines(n: int) -> None:
    for i in range(n):
        st.write(f"Line {i}")


# --- No definite height: the fallback cases ---
st.map(pts, height="stretch")
st.skeleton(height="stretch")

with st.container(key="plain-map"):
    st.map(pts, height="stretch")
with st.container(key="plain-pydeck"):
    st.pydeck_chart(deck(), height="stretch")
with st.container(key="plain-skeleton"):
    st.skeleton(height="stretch")

left, right = st.columns(2)
with left.container(border=True, height="stretch", key="card-dataframe"):
    st.dataframe(df, height="stretch")
with right.container(border=True, height="stretch", key="card-map"):
    st.map(pts, height="stretch")

left, right = st.columns(2)
with left.container(border=True, height="stretch", key="card-line"):
    st.line_chart(df, height="stretch")
with right.container(border=True, height="stretch", key="card-skeleton"):
    st.write("Title")
    st.skeleton(height="stretch")

left, right = st.columns(2)
with left.container(border=True, height="stretch", key="card-skeleton-1"):
    st.skeleton(height="stretch")
with right.container(border=True, height="stretch", key="card-skeleton-2"):
    st.skeleton(height="stretch")

# --- Taller sibling: still grows ---
with st.container(horizontal=True, key="row-tall"):
    with st.container(border=True, key="row-tall-card"):
        lines(18)
    st.map(pts, height="stretch", width=300)
    st.skeleton(height="stretch", width=300)

# --- Horizontal row, nothing taller ---
with st.container(horizontal=True, key="row-map"):
    st.map(pts, height="stretch", width=300)
    st.button("Side")
with st.container(horizontal=True, key="row-skeleton"):
    st.skeleton(height="stretch", width=300)
    st.caption("Side")

# --- Definite height: shrinks to fit, unchanged ---
with st.container(height=300, border=True, key="fixed-map"):
    st.subheader("Map")
    st.map(pts, height="stretch")
with st.container(height=300, border=True, key="fixed-skeleton"):
    st.subheader("Skeleton")
    st.skeleton(height="stretch")
with st.container(height=340, horizontal=True, key="fixed-row"):
    with st.container(border=True, height="stretch", key="fixed-row-map"):
        st.map(pts, height="stretch")
    with st.container(border=True, height="stretch", key="fixed-row-skeleton"):
        st.skeleton(height="stretch")
with st.container(height=80, border=False, key="short-map"):
    st.map(pts, height="stretch")
with st.container(height=30, border=False, key="short-skeleton"):
    st.skeleton(height="stretch")
with st.container(height=300, border=True, key="full-map"):
    lines(9)
    st.map(pts, height="stretch")
    st.write("Below")
with st.container(key="tabs"):
    with st.tabs(["A"], height=320)[0]:
        st.map(pts, height="stretch")

# --- st.grid ---
content_grid = st.grid(2, key="grid-content")
content_grid.map(pts, height="stretch")
content_grid.skeleton(height="stretch")
pixel_grid = st.grid(2, row_height=200, key="grid-pixel")
pixel_grid.map(pts, height="stretch")
pixel_grid.skeleton(height="stretch")

# --- Non-stretch: unchanged ---
with st.container(key="sized"):
    st.map(pts)
    st.map(pts, height=50)
    st.skeleton()
    st.skeleton(height=10)
    st.skeleton(height=200)

# --- with st.skeleton(): loading block, unchanged ---
with st.container(key="end"):
    st.write("End of page")
