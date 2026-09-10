# gh-16914: Unicode dataframe WebSocket disconnect

## Summary

The issue reports that accented dataframe column names combined with emoji cell
values cause `st.dataframe` and `st.table` to terminate the script and reconnect
the browser with a new session. The supplied minimal example did not reproduce
locally on either the reported Streamlit release or the current release.

## Finding

**Cannot reproduce.** Both elements rendered all supplied Unicode values, execution
continued past the element call, and the session identifier remained unchanged
through the widget-triggered rerun.

## Reproduction

The canonical app uses the issue's three columns and values:

- `Serviço`: `Manutenção Website`, `Hospedagem`
- `Valor/mês`: `R$ 100,00`, `R$ 200,00`
- `Status`: `🟢 Ativo`, `🔴 Pausado`

Playwright loaded `st.dataframe`, verified the post-render success message, switched
the same session to `st.table`, verified the Unicode cell content and success
message, and asserted that the displayed session UUID did not change.

| Stack | Result |
| --- | --- |
| Streamlit 1.41.0, pandas 2.2.3, PyArrow 18.1.0, Python 3.11.6 | Passed for `st.dataframe` and `st.table` |
| Streamlit 1.63.0, pandas 2.2.3, PyArrow 25.0.1, Python 3.11.6 | Passed for `st.dataframe` and `st.table` |

Both runs were on macOS 25.6.0. Docker was unavailable, so the reporter's
`python:3.11-slim` Linux environment could not be tested directly.

As a separate backend check, PyArrow 18.1.0 converted the exact dataframe to a
three-string-column table, serialized it to 1,384 Arrow IPC bytes, and restored an
equal pandas dataframe.

Evidence:

- `work-tmp/debug/gh-16914/st_dataframe_streamlit_1_41_0.png`
- `work-tmp/debug/gh-16914/st_table_streamlit_1_41_0.png`
- `work-tmp/debug/gh-16914/st_dataframe_streamlit_1_63_0.png`
- `work-tmp/debug/gh-16914/st_table_streamlit_1_63_0.png`

## Root cause

No failure occurred, so a root cause could not be established from the supplied
reproduction. The issue's WebSocket UTF-8-frame hypothesis is not supported by the
1.41.0 code path: `lib/streamlit/dataframe_util.py:799-825` converts the pandas
dataframe to a PyArrow table and Arrow IPC bytes, while
`lib/streamlit/elements/arrow.py:565-590` assigns those bytes to the dataframe
protobuf. `st.table` reaches the same Arrow conversion through
`lib/streamlit/elements/arrow.py:881-907`.

The report may depend on an unreported native dependency version, Linux-specific
behavior, or data omitted from the minimal example. Useful follow-up information
would be the exact PyArrow and NumPy versions, browser console close code/reason,
complete container logs, and a runnable image or lockfile from the affected
deployment.

## Classification

- **Type:** Unconfirmed bug
- **Status:** Cannot reproduce on Streamlit 1.41.0 or 1.63.0
- **Areas:** Backend Arrow serialization, `st.dataframe`, `st.table`
- **Priority:** P4 — the supplied minimal example passes and there is one report,
  so the broken behavior has insufficient confirmed reach to justify scheduling
  work before more evidence arrives.
- **Fix complexity:** Unknown — no failing code path was identified.
