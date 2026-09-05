# AppTest P0.2 implementation plan

- **Queue ID:** P0.2
- **Wave:** 0 (compatibility / fail-loud)
- **Finding:** F2
- **Est. LOC:** < 120

## Root cause

`Element.__getattr__` forwards unknown names to the protobuf. Inspectable-only
nodes such as `st.pagination` are `UnknownElement`. The pagination proto has
`bool set_value = 8`, so `node.set_value(2)` resolves to that field and raises
`TypeError: 'bool' object is not callable` instead of `AppTestError`.

The same leak applies to any inspectable-only node whose proto happens to
define `set_value` or `click`.

## Smallest production change

Define `set_value` and `click` on `Element` so they never fall through to proto
fields. Both raise `AppTestError` naming the element type (and key, if any)
and pointing testers at a typed wrapper or Playwright e2e.

- `Widget.set_value` already overrides this with a real implementation.
- `Button` / `DownloadButton` / `MenuButton` already override `click`.
- `UnknownElement` inherits the raising methods.

Neighbor: `Widget._assert_can_interact` (fail-loud `AppTestError` for
impossible interactions).

## Files to change

- `lib/streamlit/testing/v1/element_tree.py` — raising `set_value` / `click` on `Element`
- `lib/streamlit/testing/v1/errors.py` — docstring mentions unsupported interaction
- `lib/tests/streamlit/testing/element_tree_test.py` — regression first

Do **not** change `chat.py`, `app_test.py`, or session state.

## Test plan

1. Add a failing regression: `st.pagination(5, key="pager")` inspects
   (`key`, `.value == 1`); `.set_value(2)` and `.click()` raise `AppTestError`,
   not `TypeError`.
2. Implement the `Element` methods.
3. Confirm typed widgets still work via existing tests.

## Out of scope

- Pagination `set_value` that actually pages (P3.1)
- Chat input empty string / `ChatInputValue` repr (P0.3)
- `session_state.get` (P0.4)
- Proto-variant smoke test (P0.5)
- Form batching, `get()` aliases, semantic queries, snapshot, click APIs on
  charts/dialogs

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py
make check
```
