"""Minimal repro: st.vega_lite_chart does not redraw when new data has the same shape."""

import numpy as np
import pandas as pd

import streamlit as st

seed = st.number_input("Seed", value=0, step=1)
rng = np.random.default_rng(int(seed))
df = pd.DataFrame({"x": np.arange(100), "y": rng.random(100)})

st.vega_lite_chart(
    df,
    {
        "mark": "line",
        "encoding": {
            "x": {"field": "x", "type": "quantitative"},
            "y": {"field": "y", "type": "quantitative"},
        },
    },
)
st.text(f"first y value: {df['y'].iloc[0]:.4f}")
