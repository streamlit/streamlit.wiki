# Implementation plan: #9878 duplicate query-param history entries

**Issue:** https://github.com/streamlit/streamlit/issues/9878
**Branch:** `lukasmasuch/havana-v4` (Conductor workspace branch; do not rename)
**Status:** Feasible. Still present on current `develop`.
**Scope:** Frontend-only. Skip `history.pushState` in `handlePageInfoChanged` when pathname+search are already identical. Keep `setState` and `SET_QUERY_PARAM`.

---

## Bug summary

Apps that write `st.query_params` on every rerun (including a constant assignment like `st.query_params["number"] = 1`) enqueue `page_info_changed` even when the query string is unchanged. `App.handlePageInfoChanged` always calls `window.history.pushState`. The HTML spec creates a history entry even for an identical URL, so Back/Forward fills with no-op entries.

The original Community Cloud report (slider on `issues.streamlit.app/?issue=…`) is the same path plus a host `SET_QUERY_PARAM` that can add a second parent-history entry. Collaborator repro is OSS-local:

```python
import streamlit as st

st.checkbox("Toggle this")
st.query_params["number"] = 1
```

Toggling the checkbox must not grow `history.length`.

## Root cause

`lib/streamlit/runtime/state/query_params.py` `__setitem__` always calls `_send_query_param_msg()`. `frontend/app/src/App.tsx` `handlePageInfoChanged` always `pushState`s.

Widget `bind="query-params"` already skips `replaceState` when the search string is unchanged (`WidgetStateManager.ts`). `st.query_params` does not.

The GitHub suggested snippet is inverted (`return` when the URL *has* changed) and must not be used.

## Intended behavior

- Skip `pushState` when `queryString` matches `document.location.search` (minus leading `?`).
- Still `setState({ queryParams })` and still send `SET_QUERY_PARAM` so the host stays in sync.
- When the query string actually changes, keep `pushState` (do not switch to `replaceState`; that is #13963 / #13853).
- Do not skip redundant `SET_QUERY_PARAM` (Community Cloud parent-history follow-up).
- Do not normalize `+` vs `%20` in this change.

## Files

- `frontend/app/src/App.tsx` — skip identical `pushState`
- `frontend/app/src/App.test.tsx` — unit tests for skip vs push, and host confirmation
- `e2e_playwright/st_query_params_history.py` + `_test.py` — collaborator repro

## Test strategy

- Unit: unchanged URL does not call `pushState`, still sends `SET_QUERY_PARAM`; changed URL still `pushState`s; empty-string reset from a populated search still `pushState`s.
- E2E: after load, checkbox rerun does not increase `history.length`; URL stays `number=1`.
