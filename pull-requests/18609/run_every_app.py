"""No clicks: the RTT is longer than run_every, so ticks overlap. The driver never clicks (--noclick)."""

import numpy as np
import pandas as pd

import streamlit as st

st.button("tick")


@st.fragment(run_every=0.3)
def live() -> None:
    k = st.session_state.get("k", 0)
    st.session_state["k"] = k + 1
    st.write(f"run {k}")
    for m in (2, 3, 4, 5, 7):
        if k % m == 0:
            rng = np.random.default_rng(m)
            st.dataframe(pd.DataFrame(rng.random((500, 12))))


live()
