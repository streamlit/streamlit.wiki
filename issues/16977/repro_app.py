"""
Reproduction for GitHub Issue #16977
https://github.com/streamlit/streamlit/issues/16977

Expected: The dashboard initially remains scrolled to the top.
Actual: A bottom chat input scrolls the dashboard to the bottom on initial load.
Reported version: Streamlit 1.63.0
"""

import streamlit as st

with st.sidebar:
    st.header("Issue overview")
    st.write("**Expected:** The dashboard starts at the top.")
    st.error("**Actual:** The dashboard starts scrolled to the bottom.")
    st.write(
        "**Workaround:** Use `st.text_input` for the persistent assistant input."
    )
    st.code(f"Streamlit version: {st.__version__}")
    st.link_button(
        "View GitHub issue",
        "https://github.com/streamlit/streamlit/issues/16977",
    )

st.title("Dashboard heading")
st.caption("Issue #16977: bottom chat input initial scrolling")

for number in range(30):
    st.write(f"Dashboard row {number}")

with st.bottom:
    st.chat_input("Ask about the dashboard")
