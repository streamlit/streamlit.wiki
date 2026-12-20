"""Test app for PR #18470: Vega tooltips stuck on screen during touch scroll.

Expected: on a phone, a chart tooltip hides once a touch turns into a scroll.
Actual (before the fix): the tooltip stays frozen at the same viewport
position while the page scrolls away. Affects st.metric sparklines and
Vega-Lite charts such as st.line_chart. Tested on Streamlit 1.68.0 (develop).
"""

import numpy as np

import streamlit as st

rng = np.random.default_rng(0)

st.title("Metric sparkline tooltip")

for _ in range(3):
    st.write("Filler text to make the page scroll. " * 20)

cols = st.columns(2)
with cols[0]:
    st.metric(
        "Line sparkline",
        "1,234",
        "+12",
        chart_data=rng.integers(0, 100, 20).tolist(),
        border=True,
    )
with cols[1]:
    st.metric(
        "Bar sparkline",
        "567",
        "-3",
        chart_data=rng.integers(0, 100, 20).tolist(),
        chart_type="bar",
        border=True,
    )

for _ in range(6):
    st.write("Filler text to make the page scroll. " * 20)

st.line_chart(rng.standard_normal((20, 2)))

for _ in range(10):
    st.write("Filler text to make the page scroll. " * 20)
