# B2: stretch dataframe / data editor fallback (expected: auto rows, up to ~10)
import numpy as np
import pandas as pd

import streamlit as st

st.set_page_config(layout="wide")

rng = np.random.default_rng(0)
df = pd.DataFrame(rng.standard_normal((40, 4)), columns=list("abcd"))
small_df = df.head(2)

st.dataframe(df, height="stretch", key="df_root")

with st.container(key="plain"):
    st.dataframe(df, height="stretch")

with st.container(key="plain_small"):
    st.dataframe(small_df, height="stretch")

with st.container(key="plain_editor"):
    st.data_editor(df, height="stretch", num_rows="dynamic", key="editor")

left, right = st.columns(2)
with left.container(border=True, height="stretch", key="card_df"):
    st.dataframe(df, height="stretch")
with right.container(border=True, height="stretch", key="card_chart"):
    st.line_chart(df, height="stretch")

left, right = st.columns(2)
with left.container(border=True, height="stretch", key="tall_df"):
    st.dataframe(df, height="stretch")
with right.container(border=True, height="stretch", key="tall_sibling"):
    st.line_chart(df, height=600)

with st.container(height=300, border=True, key="fixed"):
    st.markdown("**Fixed-height card**")
    st.dataframe(df, height="stretch")

with st.container(height=340, horizontal=True, key="fixed_row"):
    with st.container(border=True, height="stretch", key="fixed_row_df"):
        st.dataframe(df, height="stretch")
    with st.container(border=True, height="stretch", key="fixed_row_chart"):
        st.line_chart(df, height="stretch")
