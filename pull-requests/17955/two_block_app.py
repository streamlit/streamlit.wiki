import time

import numpy as np
import pandas as pd

import streamlit as st

CONTROLS = st.query_params.get("variant") == "controls"


def load_live_orders():
    time.sleep(2)  # Slow, uncached query
    return pd.DataFrame({"orders": np.random.default_rng().integers(5, 50, 12)})


@st.fragment(parallel=True, run_every="5s")
def live_orders():
    if CONTROLS:
        st.segmented_control("View", ["Chart", "Table"], default="Chart")
    with st.skeleton():  # Covers the fragment's own refreshes
        st.bar_chart(load_live_orders(), height=340, alt="Orders per minute")


with st.container(border=True, key="card"):
    st.markdown("**Live orders**")
    with st.skeleton(height=340):  # Sizes the first load
        live_orders()
st.caption("Footer below the card")
