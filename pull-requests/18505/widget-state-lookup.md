# Preserve widget behavior during Session State lookups

Widgets read Session State before registration to choose their default value
or decide whether to use a range. The original fixes used the full filtered
dictionary to make that decision. Every affected widget built the dictionary
again, so a run with many widgets scanned the same state repeatedly.
[Range initialization](https://github.com/streamlit/streamlit/pull/5007) ·
[Empty defaults](https://github.com/streamlit/streamlit/pull/8529) ·
[Performance report](https://github.com/streamlit/streamlit/issues/12090)

## Lookup decisions

- Read the requested key under the existing Session State lock. Preserve the
  existing value precedence, visibility rules, and presentation. Keep a
  missing key distinct from a stored `None`.
- Use the existing snapshot if a previous widget ID can still supply the
  value. A format change and immediate rerun can leave both IDs in state.
  Reusing the snapshot preserves the default and range choice in that case.
- Use the snapshot if the history of previous IDs exceeds the number of
  stored entries. This bounds the work to check old IDs in long sessions.
- Keep the Session State accessor call for unkeyed widgets. This preserves
  the existing warning when someone runs the script directly with Python.

[Lookup](https://github.com/streamlit/streamlit/blob/5ab87f7761/lib/streamlit/runtime/state/session_state.py#L781) ·
[Lock and accessor](https://github.com/streamlit/streamlit/blob/5ab87f7761/lib/streamlit/runtime/state/safe_session_state.py#L124) ·
[Date range regression](https://github.com/streamlit/streamlit/blob/5ab87f7761/lib/tests/streamlit/runtime/state/session_state_test.py#L3792) ·
[Bare-mode regression](https://github.com/streamlit/streamlit/blob/5ab87f7761/lib/tests/streamlit/runtime/state/session_state_proxy_test.py#L209)

The direct lookup avoids incidental reads of unrelated widget values.
Those reads could call methods on a custom component's state dictionary
during initialization of another widget. The component still presents
its value when the app reads it.
[Component presentation](https://github.com/streamlit/streamlit/blob/5ab87f7761/lib/streamlit/components/v2/presentation.py#L122) ·
[Benchmarks and verification](https://github.com/streamlit/streamlit/pull/18505)
