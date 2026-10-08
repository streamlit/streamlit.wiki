# `st.data_editor` `on_change="ignore"` implementation plan

## Goal

Add `on_change="ignore"` to `st.data_editor` only. An edit commit still writes the same editing-state JSON (`edited_rows`, `added_rows`, `deleted_rows` from `EditingState.toJson`) on the same events as today. `"ignore"` only stops that write from scheduling a rerun: set `ignore_rerun` on the shared `Dataframe` proto and pass `triggerRerun: false` from the one edit-state `setStringValue`. Python keeps the previous value until something else reruns (for example a button). `"rerun"` (new default), `None` (legacy alias), and a callable still rerun; a callable also runs. Do not change when a commit happens. Typing in the open cell editor still does not commit until the edit is applied.

## Files to change

| File | Change |
| --- | --- |
| `proto/streamlit/proto/Dataframe.proto` | Add `ignore_rerun = 16` on `message Dataframe`, immediately after `optional string alt = 15`. |
| Generated proto outputs | `make protobuf` only. Do not hand-edit `lib/streamlit/proto/Dataframe_pb2.py` / `.pyi` or the frontend `@streamlit/protobuf` output. `element.ignoreRerun` then exists on `Dataframe` from `@streamlit/protobuf`. No hand-written TS element type. |
| `lib/streamlit/elements/widgets/data_editor.py` | Import `OnChangeMode`. Update all 5 overloads (defs at lines 783, 806, 829, 852, 875) and the implementation (`data_editor` at line 898). Replace the `validate_on_change_mode` assignment. Set `proto.ignore_rerun`. Docstring. |
| `lib/tests/streamlit/elements/data_editor_test.py` | New `DataEditorOnChangeModeTest`, copied from `NumberInputOnChangeModeTest`. |
| `lib/tests/streamlit/typing/data_editor_types.py` | `assert_type` for `None`, `"rerun"`, `"ignore"`, and a callable. |
| `frontend/lib/src/components/widgets/DataFrame/hooks/useWidgetState.ts` | Spread `triggerRerun: false` in `innerSyncEditState` only. |
| `frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx` | Real `WidgetStateManager` commit-path tests. Existing glide `DataEditor` mock stays. |
| `e2e_playwright/st_data_editor_editing.py` | One ignore scenario on this page. There is no `st_data_editor.py`. |
| `e2e_playwright/st_data_editor_editing_test.py` | One aggregated Playwright test. |

`st.dataframe` (`lib/streamlit/elements/arrow.py`) shares `Dataframe.proto`. Do not add `on_change` there. Proto3 default `false` keeps its selection reruns.

## Commit paths

The widget value is editing-state JSON. Every path below calls `syncEditState` (150ms debounce, `DEBOUNCE_TIME_MS` in `useWidgetState.ts`) or `flushEditState` (immediate). Both end in `innerSyncEditState`. Suppress rerun only there. `useEditReconciliation` also calls `syncEditState` when a pending edit already matches new source data; that is the same write. Do not special-case it.

| Commit | Caller | Write |
| --- | --- | --- |
| Cell commit (Enter, Tab, blur, checkbox/select/date editors, fill-handle) | `onCellEdited` in `frontend/lib/src/components/widgets/DataFrame/hooks/useDataEditor.ts` | `syncEditState` |
| Leave the grid while a cell editor is open | `handleFinishedEditing` in `DataFrame.tsx` calls `flushEditState` after `isOutsideClick` arms the flush (`handleOutsideClick`) | `flushEditState` |
| Paste | `onPaste` | `syncEditState` |
| Add row | `onRowAppended` (only when adding rows is allowed) | `syncEditState` |
| Delete rows | `onDelete` when `selection.rows.length > 0` | `syncEditState` |
| Clear cells | `onDelete` on a cell range; it calls `onCellEdited` with an empty cell, then `syncEditState` | `syncEditState` |

Current write (`innerSyncEditState`):

```ts
widgetMgr.setStringValue(element.id, currentEditingState, {
  formId: element.formId ?? undefined,
  fragmentId,
  fromUser: true,
})
```

Do not change the other `setStringValue` calls in this file (selection sync around the `fromUser: true` selection update, and the `fromUser: false` selection-default / required-row / programmatic selection writes). Do not change `setStringTriggerValue` in `hooks/useButtonColumnInteractions.ts`. Do not change lazy loading.

## Bind

No. `st.data_editor` has no `bind`. Skip URL assertions and the bind / query-param docstring paragraph.

## Proto

Insert immediately after `optional string alt = 15`. Copy this comment from `NumberInput.proto`. Do not add a `// Next:` line; this file has none.

```protobuf
// Set by on_change="ignore": do not schedule a rerun; buffer the value until
// the next rerun. Bound widgets still update the URL when the value is
// committed. Inside a form, this flag has no effect because the form batches
// values until submit.
bool ignore_rerun = 16;
```

Then `make protobuf` before frontend tests that read `ignoreRerun`.

## Python API

Import `OnChangeMode` in the existing `streamlit.runtime.state` import.

On every overload and the implementation, change:

```python
on_change: WidgetCallback | None = None,
```

to:

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun",
```

Today the implementation replaces `on_change`:

```python
on_change = validate_on_change_mode(
    on_change,
    supported_modes=(),
)
```

and passes that result to `check_widget_policies` and `register_widget` (`on_change_handler=on_change`). That drops the mode string. Replace it with the current `number_input` shape. Keep `default_value=None` and `writes_allowed=False`.

```python
on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore"),
)

check_widget_policies(
    self.dg,
    key,
    on_change_callback,
    default_value=None,
    writes_allowed=False,
)
```

Leave `compute_and_register_element_id` unchanged. Do not pass `on_change` or `ignore_rerun` into it. Toggling `"rerun"` / `"ignore"` must not remount the widget.

After `proto = DataframeProto()` and before `register_widget`:

```python
if isinstance(on_change, str) and on_change == "ignore":
    proto.ignore_rerun = True
```

```python
widget_state = register_widget(
    proto.id,
    on_change_handler=on_change_callback,
    # args, kwargs, deserializer, serializer, ctx, value_type, disabled unchanged
)
```

Passing the narrowed callback (not the mode string) is what allows `"ignore"` inside `st.form`.

Replace the `on_change` docstring (implementation only; overloads have no docstring). Match `st.number_input` / `st.feedback`. No bind paragraph.

```text
on_change : callable, "rerun", "ignore", or None
    How the data editor should respond to value changes. This controls
    whether or not Streamlit reruns the app when the user interacts
    with the data editor. ``on_change`` can be one of the following:

    - ``"rerun"`` (default): Streamlit will rerun the app when the
      user commits an edit: committing a cell edit (Enter, Tab, or
      leaving the cell), pasting, adding a row, deleting a row, or
      clearing cell contents. Typing in the open cell editor does not
      commit until the edit is applied.

    - ``"ignore"``: Streamlit will not rerun the app when the user
      commits an edit: committing a cell edit (Enter, Tab, or leaving
      the cell), pasting, adding a row, deleting a row, or clearing
      cell contents. The data editor still updates in the UI. The new
      value is available on the next rerun triggered by something else,
      such as another widget interaction. Ignored commits are held in
      the browser and are lost if the page is refreshed before that
      rerun. Inside ``st.form``, ``"ignore"`` has no effect because the
      form already defers commits until submit.

    - A ``callable``: Streamlit will rerun the app and execute the
      ``callable`` as a callback function before the rest of the app.

    - ``None``: This is the same as ``on_change="rerun"``. This value
      exists for backwards compatibility and shouldn't be used.
```

## Frontend

One call site: `innerSyncEditState` in `useWidgetState.ts`. Add `element.ignoreRerun` to that callback's dependency array.

```ts
widgetMgr.setStringValue(element.id, currentEditingState, {
  formId: element.formId ?? undefined,
  fragmentId,
  fromUser: true,
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
})
```

When `ignoreRerun` is unset/false, omit `triggerRerun` so the default payload is unchanged. `WidgetStateManager` already ignores `triggerRerun` inside forms. Do not add commit sites. Do not commit on each keystroke.

## Test matrix

### Python — `lib/tests/streamlit/elements/data_editor_test.py`

Copy `NumberInputOnChangeModeTest` from `lib/tests/streamlit/elements/number_input_test.py` as `DataEditorOnChangeModeTest(DeltaGeneratorTestCase)`. Pass a small data value (`st.data_editor` requires `data`). Read the proto at `self.get_delta_from_queue().new_element.dataframe` (form case: index `1`, same as number input, because the form block is delta 0).

| Case | Assertion |
| --- | --- |
| `on_change="ignore"` | `ignore_rerun is True` |
| `on_change="rerun"` | `ignore_rerun is False` |
| `on_change=None` | `ignore_rerun is False` |
| `on_change` callable | `ignore_rerun is False` |
| `on_change="invalid"` | `pytest.raises(StreamlitValueError)`; message contains `"on_change"`, `"'rerun'"`, `"'ignore'"`, and `"a callback function"` |
| non-string non-callable (for example `[]`) | `pytest.raises(StreamlitValueError)`; message contains `"on_change"` |
| `"ignore"` inside `st.form` | does not raise; `ignore_rerun is True` (patch `streamlit.runtime.Runtime.exists` like the number-input test) |

### Typing — `lib/tests/streamlit/typing/data_editor_types.py`

Inside the existing `TYPE_CHECKING` block, next to the other `data_editor` assertions. Use the existing `df` (`pd.DataFrame`). Return type does not change with `on_change`.

```python
assert_type(data_editor(df, on_change=None), pd.DataFrame)
assert_type(data_editor(df, on_change="rerun"), pd.DataFrame)
assert_type(data_editor(df, on_change="ignore"), pd.DataFrame)
assert_type(data_editor(df, on_change=lambda: None), pd.DataFrame)
```

These are not pytest tests. Do not add `def test_*`.

### Frontend — `frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx`

Prefer the number-input suite in `NumberInput.test.tsx` (`passes triggerRerun: false when ignoreRerun is true`, `does not pass triggerRerun when ignoreRerun is false`, `does not change form batching when ignoreRerun is true`). Do not put this only in `useDataEditor.test.ts`; that file mocks `syncEditState`.

Use a real `new WidgetStateManager({ sendRerunBackMsg, formsDataChanged })`. Set `element.id`. Build the proto with `DataframeProto.create({ ..., ignoreRerun: true })`. Keep the file's glide `DataEditor` mock and invoke the callbacks on `dataEditorMockFn.mock.lastCall[0]`, the same way the existing outside-click tests call `onCellEdited` / `onFinishedEditing`.

`renderEditableDataFrame` in this file uses `vi.useFakeTimers()` and a mocked `setStringValue`. Do not reuse that mock for these assertions. In this describe, use real timers (`vi.useRealTimers()` in `beforeEach`, restore in `afterEach`).

After each commit, before asserting `sendRerunBackMsg`:

1. Wait out the 150ms `syncEditState` debounce (`DEBOUNCE_TIME_MS`) inside `act`.
2. Flush the `scheduleFlush` macrotask the way number input does: `setTimeout(0)` inside `act` (`flushScheduledRerun`).

Outside-click uses `flushEditState` (immediate), so the write is not waiting on 150ms. Still flush `setTimeout(0)` before the assertion. Waiting 150ms as well is fine.

Spy `setStringValue` on the real manager.

| Case | How to fire | Assertions |
| --- | --- | --- |
| Cell edit, `ignoreRerun: true`, `EditingMode.FIXED` | `onCellEdited([col, row], updatedCell)` using a cell from `getCellContent` with a changed value the column accepts (same shape as the existing `data: 999` test) | Last `setStringValue` options include `fromUser: true` and `triggerRerun: false`. After both flushes, `sendRerunBackMsg` was not called. |
| Cell edit, `ignoreRerun` false/unset | Same callback | Last `setStringValue` options omit `triggerRerun` (do not assert a `triggerRerun: true` key). After both flushes, `sendRerunBackMsg` was called. |
| Paste, ignore | `onPaste([col, row], [["999"]])` (or another string that column accepts; a rejected error cell does not commit) | `triggerRerun: false`; no rerun after both flushes |
| Add row, ignore | `EditingMode.DYNAMIC` (FIXED rejects adds). `onRowAppended()` | `triggerRerun: false`; no rerun after both flushes |
| Delete row, ignore | `DYNAMIC` or `DELETE_ONLY`. `onDelete` with `rows` a non-empty `CompactSelection` | `triggerRerun: false`; no rerun after both flushes |
| Clear cells, ignore | `onDelete` with empty `rows` and `current.range` covering an editable cell | `triggerRerun: false`; no rerun after both flushes |
| Outside-click flush, ignore | Copy the existing test: `isOutsideClick` with `pointerdown` target `document.body`, then `onCellEdited`, then `onFinishedEditing(updatedCell, [0, 0])` | `setStringValue` ran without waiting for the debounce; options include `triggerRerun: false`; after `setTimeout(0)`, no rerun |
| In-form ignore | `formId: "testForm"`, `ignoreRerun: true`, one cell commit | `setStringValue` includes `formId: "testForm"` and `triggerRerun: false`. After both flushes, `sendRerunBackMsg` was not called and `formsDataChanged`'s `formsWithPendingChanges` equals `new Set(["testForm"])`. Do not only assert the flag was forwarded. |

Enter, Tab, checkbox, select, date, and fill-handle all go through `onCellEdited`. One cell-edit case covers that path. Do not add a keystroke test; typing in the open editor must not call `setStringValue`.

### E2E — `e2e_playwright/st_data_editor_editing.py` and `st_data_editor_editing_test.py`

One aggregated scenario. Reuse helpers already in the test file (`_edit_first_cell`, `_expect_marker`, `_click_button`). `_click_button` already calls `wait_for_app_run`.

App script:

- If `"runs"` is missing, set `st.session_state.runs = 0`, then increment it every run. Render it in a `data-testid` marker.
- Fixed editor: constant source `DataFrame` (module-level or session state that is never assigned from the editor result), `key` set, `num_rows="fixed"`, `on_change="ignore"`. Render a cell of the returned frame in a marker. Do not write the edited frame back into the source data; that changes widget identity.
- `num_rows="fixed"` cannot add or delete rows. On the same page, a second editor with `num_rows="dynamic"`, its own stable key, `on_change="ignore"`, and its own constant source (also not written back). Render row count (or equivalent) so add/delete are visible in Python.
- `st.button("Apply")` with no body. The click is the rerun that delivers buffered widget state.
- No `bind`. No URL reads or assertions. No hardcoded `localhost`.

Test, in order:

1. Record `runs` and the fixed editor's displayed source cell.
2. Commit a cell edit. `wait_for_app_run`. `runs` is unchanged. The marker still shows the previous Python value.
3. Paste (preferred) or clear a cell on the fixed editor, if it fits. `wait_for_app_run`. `runs` still unchanged.
4. Add a row on the dynamic editor. `wait_for_app_run`. `runs` unchanged. Python row count still the original.
5. Delete a row on the dynamic editor. `wait_for_app_run`. `runs` unchanged. Python still shows the original frame.
6. Click Apply. `runs` increased. The fixed editor's marker shows the committed edit. The dynamic editor's marker shows the add and delete.

`wait_for_app_run` after each non-rerunning action is intentional. Ignore snapshot mismatches. Do not add widgets to scripts that count `stDataFrame` (`column_types`, `index_types`, `input_data`). This editing test file has no `to_have_count`; do not add one.

## Out of scope

- Selection `setStringValue` calls, including user selection (`fromUser: true`).
- Button-column `setStringTriggerValue`.
- Lazy loading.
- `bind` and any URL assertion or docstring paragraph.
- `commit_edits` (not in this checkout).
- `InputInstructions` copy.
- A shared `on_change` helper. Copy the per-widget block.
- `st.dataframe` Python API.
- `lib/streamlit/.agents/skills/developing-with-streamlit/` during implementation (Phase 3).

## Phase 5

Not part of the implementation diff before the PR exists. `st.data_editor` is the last spec widget that lacks `OnChangeMode` (`st.feedback` already has it). After the PR exists, update `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md` and `references/performance.md` so widget `on_change="ignore"` is documented in general: no rerun until something else triggers one; unbound values are lost on refresh unless `bind="query-params"`; no effect inside `st.form`. Do not list every widget.

## Verification

Do not run the full suite. From the repo root, after the proto edit and before frontend tests:

```bash
make protobuf
uv run pytest lib/tests/streamlit/elements/data_editor_test.py -k OnChangeMode
```

Frontend (from `frontend/`):

```bash
yarn test lib/src/components/widgets/DataFrame/DataFrame.test.tsx -t "ignoreRerun"
```

Name the new tests so `-t "ignoreRerun"` matches them. E2E needs a frontend build first because the runner serves the built frontend:

```bash
make frontend-fast
make run-e2e-test st_data_editor_editing_test.py
```

Typing tests are not pytest. A later check can cover `lib/tests/streamlit/typing/data_editor_types.py`; do not run the full type or unit suite for this change.
