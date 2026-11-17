import time

import streamlit as st

mode = st.query_params.get("mode", "direct")

if mode == "replace":
    # No st.empty(): a markdown element replaces the pills at the same path.
    if st.session_state.get("picked"):
        st.write(f"Picked {st.session_state.picked}. Working for 3 seconds...")
        time.sleep(3)
    else:
        st.pills("Follow up", ["A", "B"], key="picked")
elif mode == "refill":
    # The same keyed widget is written into the slot again after some work.
    slot = st.empty()
    time.sleep(2)
    slot.text_input("Name", key="name")
    st.button("Rerun")
else:
    slot = st.empty()

    if st.session_state.get("picked"):
        st.write(f"Picked {st.session_state.picked}. Working for 3 seconds...")
        time.sleep(3)
    elif mode == "direct":
        slot.pills("Follow up", ["A", "B"], key="picked")
    else:
        with slot.container():
            st.pills("Follow up", ["A", "B"], key="picked")
