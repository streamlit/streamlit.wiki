# st.segmented_control on_change="ignore"

## Commit paths

One user commit path: `handleSelectionChange` in `ButtonGroup.tsx` calls `setValueWithSource({ fromUser: true })`, which writes through `syncWithWidgetManager`. That covers:

- single-select: select, replace, and clear (clear is blocked when `required=True`)
- multi-select: add and remove
- keyboard activation (same React Aria selection change as a click)

`ignore` must not change when a commit happens. It only sets `triggerRerun: false` on that existing write. The frontend already does this for every button group when `element.ignoreRerun` is set. No new commit sites.

## Bind

Yes. `st.segmented_control` supports `bind="query-params"`. Ignore-mode commits still update the URL. Python receives the value on the next rerun.

## Proto

`ButtonGroup.proto` already has `bool ignore_rerun = 18` (shared with `st.pills`). Do not add a field. Do not pass `ignore_rerun` into `compute_and_register_element_id`.

## Frontend

`syncWithWidgetManager` already spreads `triggerRerun: false` when `element.ignoreRerun` is set. No frontend behavior change. Add one segmented-control style case next to the existing pills ignore tests so this widget's commit is covered explicitly. Do not duplicate the pills suite.

## Python API

In `lib/streamlit/elements/widgets/button_group.py`:

- On every `segmented_control` overload and the implementation, change `on_change` to `WidgetCallback | OnChangeMode | None = "rerun"`.
- Docstring: match `st.pills`. Name select, replace, clear, multi add/remove, and keyboard. Keep `None` as a legacy alias. Add the ignore-mode URL paragraph to `bind`.
- In `_button_group`, accept `("rerun", "ignore")` for both styles. The proto flag is already set when `on_change == "ignore"`. Do not change the pills public API.

## Tests

- Python: replace `test_segmented_control_rejects_on_change_modes` with a `SegmentedControlOnChangeModeTest` copied from `PillsOnChangeModeTest` (proto flag, invalid string, non-callable, form, element id).
- Typing: `lib/tests/streamlit/typing/segmented_control_types.py` — `None`, `"rerun"`, `"ignore"`, callable, plus single/multi and required overloads.
- Frontend: one `SEGMENTED_CONTROL` select case in the existing ignore suite.
- E2E: extend `e2e_playwright/st_segmented_control.py` and `st_segmented_control_test.py`. Reuse the existing `Runs:` counter. One scenario: single select, deselect, reselect, multi add/remove, apply button delivers buffered values, reload restores bound query params. `wait_for_app_run` after non-rerunning clicks. No hardcoded localhost URLs.
