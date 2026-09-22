"""
Reproduction for GitHub Issue #17074
Title: Pills/ToggleButtonGroup: all options render with "selected" style on fresh page load in Safari
URL: https://github.com/streamlit/streamlit/issues/17074

Expected: With selection_mode="multi" and default=None, pills render unselected on a fresh load.
Actual: In real Safari, every option paints with the selected (primary outline/fill) style even though the value is [].
Reported version: 1.64.0
"""

import streamlit as st

st.title("Issue #17074: Safari pills selected style on fresh load")
st.info("🔗 [View original issue](https://github.com/streamlit/streamlit/issues/17074)")

st.header("Issue overview")
st.write(
    "**Expected:** On a fresh load with `default=None`, every pill is unselected "
    "(plain border), matching the empty selection."
)
st.error(
    "**Reported (Bug):** In real Safari (macOS/iOS), every pill paints with the "
    "selected purple outline/fill on first paint, while the value stays `[]`."
)
st.success(
    "**Triage:** Not reproduced on Streamlit 1.64.0 in Playwright Chromium, "
    "Playwright WebKit, or a Safari screenshot of this app — pills stay unselected."
)

st.divider()

st.header("Bug demonstration")
st.write(
    """
**Steps:**
1. Open this app in a **new Safari tab or window** (not a warm reload).
2. Before clicking anything, look at the pills below.
3. Compare the pill chrome with the printed value.
"""
)

selected = st.pills(
    "Filter",
    options=["Option A", "Option B", "Option C"],
    selection_mode="multi",
    default=None,
    key="filter_pills",
)
st.write("Selected value:", repr(selected))

st.divider()

st.header("Workaround")
st.write(
    "If it still happens on your Safari: click a pill and click it again to "
    "deselect — the reporter said interaction resyncs the chrome. This triage "
    "run did not trigger the first-paint selected style."
)

st.divider()

st.header("Environment")
st.code(f"Streamlit version: {st.__version__}")
