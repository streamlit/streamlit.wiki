"""QA app for #18066. Select a scenario via ?mode=<name>."""

import datetime
import time

import streamlit as st

mode = st.query_params.get("mode", "button")

st.session_state.runs = st.session_state.get("runs", 0) + 1
st.markdown(f"Runs: {st.session_state.runs}")


def trigger() -> None:
    st.session_state.triggered = True


WIDGETS = {
    "button": lambda s: s.button("Btn", key="w", on_click=trigger),
    "checkbox": lambda s: s.checkbox("Check", key="w", on_change=trigger),
    "toggle": lambda s: s.toggle("Tog", key="w", on_change=trigger),
    "radio": lambda s: s.radio("Radio", ["A", "B"], key="w", on_change=trigger),
    "segmented_control": lambda s: s.segmented_control(
        "Seg", ["A", "B"], key="w", on_change=trigger
    ),
    "pills": lambda s: s.pills("Pills", ["A", "B"], key="w", on_change=trigger),
    "selectbox": lambda s: s.selectbox(
        "Select", ["A", "B"], key="w", on_change=trigger
    ),
    "slider": lambda s: s.slider("Slide", 0, 100, key="w", on_change=trigger),
    "feedback": lambda s: s.feedback("thumbs", key="w", on_change=trigger),
    "text_input": lambda s: s.text_input("Text", key="w", on_change=trigger),
    "number_input": lambda s: s.number_input("Num", key="w", on_change=trigger),
    "date_input": lambda s: s.date_input(
        "Date", value=datetime.date(2024, 1, 15), key="w", on_change=trigger
    ),
}

if mode in WIDGETS:
    slot = st.empty()
    if st.session_state.get("triggered"):
        slot.markdown("Replaced content")
        time.sleep(2)
    else:
        WIDGETS[mode](slot)

elif mode == "frag":
    # Each fragment run inserts 0-2 lines above a keyed text input.
    @st.fragment(run_every=0.8)
    def frag() -> None:
        st.session_state.frag_runs = st.session_state.get("frag_runs", 0) + 1
        n = st.session_state.frag_runs
        for i in range(n % 3):
            st.write(f"Inserted line {i} (fragment run {n})")
        if n % 3:
            time.sleep(0.3)
        st.text_input("Typed", key="typed")
        st.caption(f"Fragment runs: {n}")

    frag()

elif mode == "refill":
    slot = st.empty()
    time.sleep(2)
    slot.text_input("Name", key="name")
    st.button("Rerun")
