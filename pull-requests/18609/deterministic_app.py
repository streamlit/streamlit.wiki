import numpy as np
import pandas as pd

import streamlit as st

k = st.session_state.get("k", 0)
st.session_state["k"] = k + 1
st.write(f"run {k}")
st.button("tick")
if k in (0, 3):
    st.dataframe(pd.DataFrame(np.arange(6000).reshape(500, 12)))
