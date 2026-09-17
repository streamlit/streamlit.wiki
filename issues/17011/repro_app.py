"""Reproduction for GitHub Issue #17011.

https://github.com/streamlit/streamlit/issues/17011

Expected: The open dialog remains responsive after its parent fragment reruns.
Actual: The dialog stays visible, but its widgets stop responding.
Reported version: 1.64.0
"""

import streamlit as st

st.title("Issue #17011: Dialog becomes stale after parent fragment rerun")
st.info(
    "🔗 [View original issue](https://github.com/streamlit/streamlit/issues/17011)"
)
st.write(
    "**Expected:** The Increment button continues to work after Parent runs advances."
)
st.error(
    "**Actual (bug):** The dialog remains visible after Parent runs advances, "
    "but Increment no longer updates Clicks."
)


@st.dialog("Dialog", dismissible=False)
def show_dialog() -> None:
    if st.button("Increment"):
        st.session_state["clicks"] = st.session_state.get("clicks", 0) + 1
    st.write("Clicks:", st.session_state.get("clicks", 0))


@st.fragment(run_every=5)
def parent_fragment() -> None:
    st.session_state["parent_runs"] = st.session_state.get("parent_runs", 0) + 1
    st.write("Parent runs:", st.session_state["parent_runs"])
    if st.button("Open dialog"):
        show_dialog()


st.header("Bug demonstration")
st.write(
    "Click **Open dialog**, verify **Increment** works, wait for **Parent runs** "
    "to advance, and click **Increment** again."
)
parent_fragment()

st.header("Workaround")
st.write(
    "Persist the dialog's open state and call the dialog function on each parent "
    "fragment rerun while it should remain open."
)

st.header("Environment")
st.code(f"Streamlit version: {st.__version__}")
