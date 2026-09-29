# AppTest P1.4 implementation plan

- **Queue ID:** P1.4
- **Wave:** 1 (fidelity)
- **Finding:** F9 — `AppTest.query_params` round-trips through `parse_qs`

## Root cause

After each `.run()`, AppTest rebuilt `query_params` with
`urllib.parse.parse_qs`. That API always wraps values in lists, so
`at.query_params["x"] = "1"` came back as `{"x": ["1"]}`. Testers could
not assert the same shape they set. Repeated keys were already lists, so
`urlencode(..., doseq=True)` on the way in was correct and stays.

Empty values (`""` → `x=`) were also dropped because `parse_qs` defaults
to `keep_blank_values=False`. Production parsing uses
`keep_blank_values=True`.

## Smallest production change

In `lib/streamlit/testing/v1/app_test.py`:

- Parse with `keep_blank_values=True`.
- Unwrap one-element lists to `str`.
- Leave repeated keys as `list[str]` so the next run still doseq-encodes.

Neighbor: `QueryParams.populate_from_query_string` (same unwrap).
Keep `doseq=True` in `LocalScriptRunner.run`.

## Files

- `lib/streamlit/testing/v1/app_test.py` — `_query_params_from_query_string`
- `lib/tests/streamlit/testing/app_test_test.py` — round-trip regressions
- `lib/tests/streamlit/runtime/state/session_state_test.py` — one assertion
  that had snapshotted the list wrap

## Tests

- Tester-set `"1"` stays `"1"` after `.run()`.
- App-set `"bar"` stays `"bar"` (was `["bar"]`).
- Repeated keys stay `["a", "b"]` across a second `.run()` (doseq).
- Blank `""` is preserved.

## Out of scope

- Wave 2 typed collections
- Wave 5 semantic queries / snapshot
- Making `AppTest.query_params` a `QueryParams` / `MutableMapping` proxy
  (`st.query_params.__getitem__` returns the last repeated value; AppTest
  keeps the list so testers get back what they set)

## Est. LOC

~60 (under 80). No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py
make check
```
