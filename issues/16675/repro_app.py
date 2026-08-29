"""Repro for #16675: st.slider corrupts reversed min_value/max_value.

Run with: make debug work-tmp/debug/repro_slider_reversed_bounds.py

Case C raises StreamlitInvalidMinMaxError on current develop; the other
cases render a slider whose proto min/max do not match the intended swap.
"""

from __future__ import annotations

import streamlit as st
from streamlit.errors import StreamlitInvalidMinMaxError

st.header("Issue #16675 — reversed slider bounds")

st.subheader("Case A: positional reversed bounds, value omitted")
st.caption(
    "Expected if swapped: min=1 max=10. Today looks correct only because default value=10 expands max."
)
a = st.slider("a", 10, 1)
st.write(f"return={a}")

st.subheader("Case B: reversed bounds, value inside intended range")
st.caption("Expected if swapped: min=1 max=10 value=5. Today silently becomes 1..5.")
b = st.slider("b", min_value=10, max_value=1, value=5)
st.write(f"return={b}")

st.subheader("Case C: reversed bounds, value equals original max")
st.caption("Expected if swapped: min=1 max=10 value=1. Today raises, quoting 1 and 1.")
try:
    c = st.slider("c", min_value=10, max_value=1, value=1)
    st.write(f"return={c}")
except StreamlitInvalidMinMaxError as exc:
    st.exception(exc)
