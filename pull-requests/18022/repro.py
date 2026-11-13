import pandas as pd

import streamlit as st

st.title("Resizable dataframe overlap")

jobs = pd.DataFrame(
    {
        "job_id": range(1000, 1060),
        "status": ["done", "error", "queued"] * 20,
        "description": ["Mock processing job"] * 60,
    }
)

st.dataframe(jobs, height=300, width="stretch", key="case_root")
st.button("Button below the table")
st.write("Text below the table. After resizing, the table paints over this.")

st.header("Bordered container")
with st.container(border=True, key="card"):
    st.dataframe(jobs, height=300, width="stretch")
    st.write("Text inside the card below the table.")
st.write("Text below the card.")

st.header("Data editor")
st.data_editor(jobs, height=300, width="stretch", num_rows="dynamic", key="editor")
st.write("Text below the data editor.")

st.header("Fixed-height container")
with st.container(height=400, border=True, key="fixed"):
    st.dataframe(jobs, height=300, width="stretch")
    st.write("Text inside the fixed container below the table.")
st.write("Text below the fixed container.")

st.header("Height larger than content")
st.dataframe(jobs.head(3), height=300, width="stretch")
st.write("Text below the short table.")

st.header("Columns")
c1, c2 = st.columns(2)
with c1:
    st.dataframe(jobs, height=300)
    st.write("Text below the table in column 1.")
with c2:
    st.write("Column 2")
