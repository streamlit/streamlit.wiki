"""
Reproduction for GitHub Issue #17093
Title: BUG: wrong value returned by backend vs frontend, when a widget is
rendered after a previous page run set a default value in session state
URL: https://github.com/streamlit/streamlit/issues/17093

Expected: The keyed number_input shows 100.0, matching the backend return.
Actual:   The widget displays 0.00 while the backend reports 100.0. A follow-up
          rerun then overwrites session state with 0.0.
Reported version: 1.64.0
"""
import streamlit as st

st.title("Issue #17093: session-state default vs keyed widget")
st.info(
    "🔗 [View original issue](https://github.com/streamlit/streamlit/issues/17093)"
)

st.header("Issue Overview")
st.write(
    "**Expected:** After turning on Show, the number input and the printed "
    "return value both show `100.0`."
)
st.error(
    "**Actual (Bug):** The number input shows `0.00` while `You entered:` "
    "prints `100.0`. Pressing `r` to rerun then overwrites the stored default "
    "with `0.0`."
)

st.divider()

st.header("Bug Demonstration")
st.write(
    """
**Steps:**
1. Load this page (the default is stored in session state on this first run).
2. Turn on **Show**.
3. Compare the number input with the printed return value.
4. Optionally press `r` to rerun and watch the stored default get overwritten.
"""
)

# Sets default on first page run, before the keyed widget is rendered.
st.session_state.setdefault("foo", 100.0)

if st.toggle("Show"):
    foo = st.number_input("Foo", key="foo")
    st.write("You entered:", foo)
    st.write("session_state.foo:", st.session_state.foo)

st.divider()

st.header("Workaround")
st.write(
    "Pass `persist_state=\"page\"` (or `\"session\"`) on the widget so the "
    "backend tells the frontend to adopt the stored value on mount. Setting "
    "the session-state key on the **same** run that first renders the widget "
    "also works, because that path already sets `value_changed`."
)
st.code(
    '''st.session_state.setdefault("foo", 100.0)

if st.toggle("Show"):
    foo = st.number_input("Foo", key="foo", persist_state="page")
''',
    language="python",
)

st.divider()

st.header("Environment")
st.code(f"Streamlit version: {st.__version__}")
