import numpy as np
import pandas as pd

import streamlit as st


@st.cache_data
def table(seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.random((500, 12)), columns=[f"c{i}" for i in range(12)])


k = st.session_state.get("k", 0)
st.session_state["k"] = k + 1
st.write(f"run {k}")
st.button("tick")

# Each table is over minCachedMessageSize, and each one appears on only some runs.
for m in (2, 3, 4, 5, 7):
    if k % m == 0:
        st.dataframe(table(m))
