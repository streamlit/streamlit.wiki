import streamlit as st

st.set_page_config(layout="wide")

left, right = st.columns([3, 2])
with left.card("Tall neighbor"):
    st.container(height=360, border=True)
with right.card("Short card"):
    with st.container(horizontal=True):
        for label in ("Activation", "Invites", "Paid"):
            st.metric(
                label,
                "44.4%",
                "+4.4 pts",
                delta_description="vs. previous period",
                border=True,
                height="stretch",
            )
st.subheader("Content below the row")
