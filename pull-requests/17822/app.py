import datetime as dt

import pandas as pd
import plotly.express as px

import streamlit as st

st.session_state.setdefault("runs", 0)
st.session_state.runs += 1
st.text(f"RUNS={st.session_state.runs}")

ms = st.multiselect("Multi", ["a", "b", "c"], default=["a"])
sl = st.slider("Slide", 0, 10, 5)
sl_min = st.slider("SlideMin", 0, 10, 0)
r = st.slider("Range", 0, 100, (20, 80))

st.radio("Radio", ["r1", "r2"])
st.selectbox("Select", ["s1", "s2"])
st.tabs(["Tab1", "Tab2"], on_change="rerun", key="tabs")
st.text_area("TA", "hello")
st.color_picker("CP", "#ff0000")
st.date_input("DI", dt.date(2024, 6, 15))
st.number_input("NI", value=5)
st.number_input("NIE", value=None)

df = pd.DataFrame({"alpha": [3, 1, 2], "beta": [1, 2, 3]})
st.dataframe(df, on_select="rerun", key="df", hide_index=True, width=300)
st.plotly_chart(px.scatter(df, x="alpha", y="beta"), on_select="rerun", key="plotly")
