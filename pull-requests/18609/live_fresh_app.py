"""A new dataframe on every fragment tick. With 250 ms latency each way, ticks (300 ms) overlap."""

import numpy as np
import pandas as pd

import streamlit as st

st.button("tick")


@st.fragment(run_every=0.3)
def live() -> None:
    k = st.session_state.get("k", 0)
    st.session_state["k"] = k + 1
    st.write(f"run {k}")
    st.dataframe(pd.DataFrame(np.random.default_rng(k).random((500, 12))))


live()
