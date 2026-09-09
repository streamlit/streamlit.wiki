# P0.4 — AppTest.session_state dict API

- **Queue ID:** P0.4
- **Wave:** 0 (compatibility)
- **Finding:** F4

## Root cause

`st.session_state` is `SessionStateProxy` (`MutableMapping`), so `.get` / `.keys` /
`.items` / `.values` / `.to_dict` / `len` / iteration work.

`AppTest.session_state` is the inner `SafeSessionState`. Its `__getattr__` treats
missing names as session keys, so `at.session_state.get("x")` raises
`AttributeError: get not found in session_state` instead of acting like `dict.get`.

## Production change

Thin composition wrapper on `AppTest` only — do **not** change production
`SafeSessionState`.

- New private `_AppTestSessionState` in `app_test.py` that forwards
  `__getitem__` / `__setitem__` / `__delitem__` / `__contains__` / attribute
  access to `SafeSessionState`.
- Mapping methods (`get`, `keys`, `items`, `values`, `to_dict`, `__iter__`,
  `__len__`) read `filtered_state`, matching `st.session_state`.
- Keep the real `SafeSessionState` on `AppTest._session_state` for
  `LocalScriptRunner` (`session_state._state`) and `ElementTree` widget access
  (`TESTING_KEY`, widget ids).

Neighbor: `SessionStateProxy` (`lib/streamlit/runtime/state/session_state_proxy.py`).

## Files

- `lib/streamlit/testing/v1/app_test.py` — wrapper + `AppTest` wiring
- `lib/streamlit/testing/v1/element_tree.py` — `session_state` stays
  `SafeSessionState` via `_runner._session_state`
- `lib/tests/streamlit/testing/app_test_test.py` — regressions

Not `chat.py`, `errors.py`, or later queue rows.

## Tests (failing first)

1. `at.session_state.get("x")` after the script sets `x` (wiki regression).
2. `get` missing key returns `None` / default (does not raise).
3. `keys` / `items` / `values` / `to_dict` / `len` / iteration over user keys
   and keyed widgets; internal `TESTING_KEY` omitted.
4. Existing `at.session_state["k"]` and `at.session_state.k` still work.

## Must not include

- P0.5 proto-variant smoke tests
- P1.1 form submit batching
- Wave 5 (`get_by_label`, `snapshot`, cache isolation)
- Click/select APIs, `SafeSessionState` production changes

## Size

Est. well under 200 LOC (wiki). No split.

## Verify

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/runtime/state/session_state_test.py
make check
```
