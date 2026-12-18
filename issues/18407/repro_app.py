"""Manual repro app for https://github.com/streamlit/streamlit/issues/18407.

Run with a pandas < 3 environment to see the write-back (sections 1 and 2):
    streamlit run repro_app.py

Edit the first cell of each editor and compare it with the "original" shown below
it. Section 3 also misbehaves on pandas 3: the edit is silently dropped from the
returned value (the server logs "Failed to apply edit ... Edit ignored.").
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow as pa

import streamlit as st

st.caption(f"pandas {pd.__version__}")

# Objects kept in session state make the corruption persistent across reruns.
if "series" not in st.session_state:
    st.session_state.series = pd.Series([1, 2, 3])
    st.session_state.matrix = np.array([[1, 2], [3, 4], [5, 6]])

st.header("1. Unnamed pd.Series")
edited_series = st.data_editor(st.session_state.series, key="series_editor")
st.write("Returned:", edited_series.tolist())
st.write("Original (should stay [1, 2, 3]):", st.session_state.series.tolist())

st.header("2. 2D np.ndarray")
edited_matrix = st.data_editor(st.session_state.matrix, key="matrix_editor")
st.write("Returned:", edited_matrix.tolist())
st.write(
    "Original (should stay [[1, 2], [3, 4], [5, 6]]):",
    st.session_state.matrix.tolist(),
)

st.header("3. pyarrow.Array (edits are dropped on every pandas version)")
arrow_array = pa.array([1, 2, 3])
edited_arrow = st.data_editor(arrow_array, key="arrow_editor")
st.write("Returned (should include the edit):", edited_arrow.to_pylist())

if st.button("Reset originals"):
    del st.session_state.series
    del st.session_state.matrix
    st.rerun()
