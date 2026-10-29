import numpy as np
import pandas as pd

import streamlit as st

df = pd.DataFrame(
    np.random.default_rng(0).standard_normal((20, 3)), columns=list("abc")
)

col1, col2 = st.columns(2)
with col1, st.container(border=True):
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.segmented_control(
            "Unit",
            ["$", "%"],
            default="$",
            label_visibility="collapsed",
            key="seg_chart",
        )
    st.line_chart(df, height=200)

with col2, st.container(border=True):
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.segmented_control(
            "Unit",
            ["$", "%"],
            default="%",
            label_visibility="collapsed",
            key="seg_df",
        )
    st.dataframe(df, height=200)
