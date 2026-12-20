"""Repro for https://github.com/streamlit/streamlit/issues/17901.

Sections 1-2 are the issue's repro. Section 3 has React Aria widgets outside a
popover to check whether clicking them dismisses an open popover. Sections 4-5
hide the trigger from a button inside the popover (programmatic path).
"""

import pathlib

import streamlit as st

if st.query_params.get("app") == "overlays":
    # Serve the inner-overlay regression app from the same debug session.
    _src = pathlib.Path(__file__).with_name("inner_overlays.py")
    exec(compile(_src.read_text(), str(_src), "exec"))  # noqa: S102
    st.stop()

print("REPRO full run, dialog_popover =", st.session_state.get("dialog_popover"), flush=True)

st.header("1. Issue repro: tabs")
tab_a, tab_b = st.tabs(["A", "B"])
with tab_a:
    with st.popover("Popover in tab"):
        st.write("Popover content in tab")
        st.text_input("Text inside tab popover", key="tab_text")
with tab_b:
    st.write("Tab B content")
st.write(f"tab_text value: {st.session_state.get('tab_text', '')!r}")

st.header("2. Issue repro: expander")
with st.expander("Expander", expanded=True):
    with st.popover("Popover in expander"):
        st.write("Popover content in expander")

st.header("3. React Aria widgets outside a popover")
st.checkbox("Outside checkbox", key="outside_checkbox")
st.radio("Outside radio", ["r1", "r2"], key="outside_radio", horizontal=True)
st.segmented_control("Outside segmented", ["s1", "s2"], key="outside_seg")
st.selectbox("Outside selectbox", ["o1", "o2"], key="outside_select")
st.button("Outside button")
with st.popover("Standalone popover"):
    st.write("Standalone popover content")
    st.selectbox("Selectbox inside popover", ["x", "y", "z"], key="inner_select")


def _go_to_tab_d() -> None:
    st.session_state.prog_tabs = "D"


def _collapse_expander() -> None:
    st.session_state.prog_expander = False


st.header("4. Programmatic tab switch from inside the popover")
tab_c, tab_d = st.tabs(["C", "D"], key="prog_tabs", on_change="rerun")
with tab_c:
    with st.popover("Popover in tab C"):
        st.write("Popover content in tab C")
        st.button("Switch to tab D", on_click=_go_to_tab_d)
with tab_d:
    st.write("Tab D content")

st.header("5. Programmatic expander collapse from inside the popover")
with st.expander(
    "Programmatic expander", expanded=True, key="prog_expander", on_change="rerun"
):
    with st.popover("Popover in programmatic expander"):
        st.write("Popover content in programmatic expander")
        st.button("Collapse expander", on_click=_collapse_expander)


@st.dialog("Dialog from popover")
def _dialog() -> None:
    print("REPRO dialog run, dialog_popover =", st.session_state.get("dialog_popover"), flush=True)
    st.write("Dialog body")
    st.checkbox("Dialog checkbox", key="dialog_checkbox")
    st.button("Dialog button")


st.header("6. Dialog opened from a popover")
with st.popover("Popover with dialog", key="dialog_popover", on_change="rerun"):
    st.write("Popover content with dialog")
    if st.button("Open dialog"):
        _dialog()
st.write(f"dialog_popover open: {st.session_state.get('dialog_popover')}")
