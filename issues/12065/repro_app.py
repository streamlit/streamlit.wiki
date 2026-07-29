# ruff: noqa: INP001
"""Reproduce GitHub issue #12065.

Run from a Streamlit source checkout:

    make debug agent-wiki/issues/12065/repro_app.py
"""

import streamlit as st


def expanded_page() -> None:
    st.set_page_config(initial_sidebar_state="expanded")
    st.title("Expanded page")
    st.sidebar.success("The sidebar is intentionally expanded on this page.")
    st.write(
        "Collapse and re-expand the sidebar once to persist the expanded state, "
        "then open **No sidebar** followed by **Collapsed**."
    )


def no_sidebar_page() -> None:
    st.title("No sidebar page")
    st.write(
        "This page intentionally has no sidebar content. Continue to "
        "**Collapsed** using the top navigation."
    )


def collapsed_page() -> None:
    st.set_page_config(initial_sidebar_state="collapsed")
    st.title("Collapsed page")
    st.sidebar.error("This content should initially be hidden.")
    st.write(
        'Expected: the sidebar honors `initial_sidebar_state="collapsed"`.  \n'
        "Affected behavior: the persisted expanded state wins and the sidebar "
        "remains open."
    )


page = st.navigation(
    [
        st.Page(expanded_page, title="Expanded", default=True),
        st.Page(no_sidebar_page, title="No sidebar"),
        st.Page(collapsed_page, title="Collapsed"),
    ],
    position="top",
)
page.run()
