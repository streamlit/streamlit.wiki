"""Popover containing widgets with their own overlays, for #17901 regression checks."""

import datetime

import pandas as pd

import streamlit as st

with st.popover("Overlay popover"):
    st.write("Overlay popover content")
    st.multiselect("Inner multiselect", ["m1", "m2", "m3"], key="inner_multi")
    st.selectbox("Inner selectbox", ["s1", "s2", "s3"], key="inner_select")
    st.date_input("Inner date", datetime.date(2026, 12, 15), key="inner_date")
    st.time_input("Inner time", datetime.time(10, 0), key="inner_time")
    st.color_picker("Inner color", "#ff0000", key="inner_color")
    st.menu_button("Inner menu", options=["Edit", "Delete"], key="inner_menu")
    st.slider("Inner slider", 0, 10, 5, key="inner_slider")
    st.toggle("Inner toggle", key="inner_toggle")
    with st.popover("Nested popover"):
        st.write("Nested popover content")
        st.checkbox("Nested checkbox", key="nested_checkbox")
    st.data_editor(
        pd.DataFrame({"a": [1, 2], "b": ["x", "y"]}), key="inner_editor", height=120
    )

st.write(
    "values:",
    {
        k: str(st.session_state.get(k))
        for k in [
            "inner_multi",
            "inner_select",
            "inner_date",
            "inner_time",
            "inner_color",
            "inner_menu",
            "inner_slider",
            "inner_toggle",
            "nested_checkbox",
        ]
    },
)


@st.dialog("Dialog with popover")
def _dialog() -> None:
    st.write("Dialog text outside the popover")
    st.checkbox("Dialog checkbox outside popover", key="dialog_outside_checkbox")
    with st.popover("Popover in dialog"):
        st.write("Popover in dialog content")
        st.checkbox("Dialog popover checkbox", key="dialog_popover_checkbox")


if st.button("Open dialog with popover"):
    _dialog()
