# P3.1 — AppTest `st.pagination`

- Queue ID: **P3.1** (Wave 3, interactive coverage)
- Finding: coverage gap C-style widget wrapper (wiki Wave 3). `save_for_app_testing` already runs in `pagination.py`. No new finding ID beyond the PR-queue row.
- Status: In progress

## Root cause

`parse_tree_from_messages` has no `ty == "pagination"` branch, so `st.pagination` becomes `UnknownElement`. `Element.__getattr__` blocks `set_value` / `click` because the proto field `set_value` is a bool, not a method. Testers cannot change the page.

## Smallest production change

Add a `Pagination` widget in `lib/streamlit/testing/v1/element_tree.py`, copied from `NumberInput` / `Feedback`:

- `.value` is the current page (`int`, 1-indexed): staged `_value`, otherwise `session_state[id]`.
- `_widget_state` sends `int_value` (same wire format as the frontend `setIntValue`).
- `set_value` / `select` call `_assert_can_interact`, then require an `int` in `1 .. num_pages`. Out-of-range, `bool`, and other types raise `AppTestError` (a browser cannot select those pages). Do not silent-clamp; production serde resets invalid UI values to the default, but AppTest is simulating a click, not a forged session-state value.
- `click()` stays unsupported via the existing typed-widget `AppTestError`.
- Register `Pagination` in `_unset_value_marker` with `InitialValue` so form widgets commit only on submit (P1.1).
- `at.pagination` / `Block.pagination` as `WidgetList[Pagination]`.
- No change to `lib/streamlit/elements/widgets/pagination.py`.

## Neighbor

`NumberInput` for numeric `set_value` + `InitialValue`. `Feedback` for an int widget state. `Selectbox.select` for the page-click alias.

## Files

- `lib/streamlit/testing/v1/element_tree.py`
- `lib/streamlit/testing/v1/app_test.py` (public `pagination` property + import)
- `lib/tests/streamlit/testing/element_tree_test.py`
- Move the P0.2 inspectable example off `st.pagination` onto `st.audio_input` (still `UnknownElement`).

## Regression first

`test_pagination_set_value_selects_page` fails today because `at.pagination` does not exist / `set_value` raises `AppTestError`.

Cover: default and custom default, key, sidebar, `select` / `set_value`, `on_change`, session state, disabled, out-of-range / bool, `click()` rejection, form submit vs uncommitted value, `clear_on_submit` back to default.

## Out of scope

- P3.2 audio_input, P3.3 camera_input, P3.4 chat files, P3.5 data_editor, P3.6 leftovers
- `get_by_label`, `snapshot()`, capability registry
- `click()` as navigation
- Playwright e2e
- `testing.md` (P4.1)

## LOC

Well under 400. No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py -k "pagination or inspectable_elements"
uv run pytest lib/tests/streamlit/testing/
make check
```
