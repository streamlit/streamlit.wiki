"""
Reproduction for GitHub Issue #16914
https://github.com/streamlit/streamlit/issues/16914

Expected: The Unicode dataframe renders and execution continues.
Actual:   On the reported environment, rendering allegedly disconnects the
          WebSocket and creates a new session without showing an exception.
Reported version: Streamlit 1.41.0, pandas 2.2.3, Python 3.11
"""

from uuid import uuid4

import pandas as pd

import streamlit as st

st.title("Issue #16914: Unicode dataframe WebSocket disconnect")
st.info("🔗 [View original issue](https://github.com/streamlit/streamlit/issues/16914)")
st.success(
    "Investigation result: could not reproduce with Streamlit 1.41.0 or 1.63.0 "
    "on macOS using Python 3.11 and pandas 2.2.3."
)

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid4())

st.caption(f"Session ID: {st.session_state.session_id}")
st.write(
    "The table combines accented column names with emoji cell values. "
    "Expected: it renders and the success message below appears. "
    "Reported bug: the WebSocket reconnects and the session ID changes."
)

data = pd.DataFrame(
    {
        "Serviço": ["Manutenção Website", "Hospedagem"],
        "Valor/mês": ["R$ 100,00", "R$ 200,00"],
        "Status": ["🟢 Ativo", "🔴 Pausado"],
    }
)

element = st.radio("Element", ["st.dataframe", "st.table"], horizontal=True)
if element == "st.dataframe":
    st.dataframe(data)
else:
    st.table(data)

st.success("Execution continued after rendering the Unicode data.")

st.divider()
st.header("Workaround")
st.write(
    "If affected, rename columns to ASCII-only text or render the values as Markdown "
    "while investigating the environment-specific Arrow failure."
)

st.header("Environment")
st.code(
    f"Streamlit: {st.__version__}\n"
    f"pandas: {pd.__version__}\n"
    f"Python: {__import__('sys').version.split()[0]}"
)
