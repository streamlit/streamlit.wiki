# Implementation Plan: `commit_edits` callback for `st.data_editor`

Spec: `specs/2026-08-06-data-editor-commit-edits/product-spec.md`

This is a **planning document only** — no code has been written. It is meant to be
detailed enough that an implementer can follow it without re-researching.

---

## 1. Summary of feature requirements

Add an optional keyword-only `commit_edits` callable to `st.data_editor`:

```python
commit_edits: Callable[[pd.DataFrame, pd.DataFrame, DataEditorState], pd.DataFrame] | None = None
```

Behavior:

- `commit_edits(source_df, edited_df, edits)` is invoked **during the rerun caused by an
  edit**, after Streamlit deserialized and applied the pending edit state.
  - `source_df`: normalized dataframe passed to `st.data_editor` **before** pending edits.
  - `edited_df`: a copy with all pending edits already applied.
  - `edits`: the public read-only `DataEditorState` (same object as `st.session_state[key]`).
  - Returns the **new source dataframe** for the current render.
- Unlike `on_change`, this is a transform/commit hook: Streamlit consumes the return value
  and clears edit state on success.
- **No pending edits** → do not call the callback; render `data` normally.
- **Callback returns a df** → validate for "editing compatibility" **before** clearing edit
  state. On success: display the returned frame in the current render and clear pending
  edits. If validation raises `StreamlitAPIException`: preserve edits, show the exception
  UI, and return the last committed baseline (`data`/`source_df`).
- **Callback raises any exception** → preserve edit state, use normal exception handling,
  return baseline. No automatic retry (a new edit is required to re-invoke).
- **Callback calls `st.rerun()`/`st.stop()`** → preserve edits, keep normal control flow.
- **Slow callbacks / in-flight edits**: when `commit_edits` is set, the editor is disabled
  the moment it submits an edit batch and stays disabled until the matching full-script or
  fragment rerun finishes (mirrors `st.chat_input(submit_mode="disable")`). While disabled
  it accepts/queues no further edits. Success clears the committed edits; failure preserves
  them; re-enable happens on the matching `scriptFinished`.
- **Persistence** is the app's responsibility; the callback result is the baseline for the
  current render only.

Initial-release **call-time constraints** (raise `StreamlitAPIException` unless noted):

- `key` **required** (else: `"st.data_editor: commit_edits requires a stable widget
  identity. Pass a key= argument so edit state can be preserved across reruns."`).
- `num_rows`: all of `"fixed"`, `"add"`, `"delete"`, `"dynamic"` supported.
- `on_change`: mutually exclusive with `commit_edits` (`"st.data_editor: commit_edits cannot
  be combined with on_change. Use commit_edits alone for transactional write-back."`).
- Forms: not supported (`"st.data_editor: commit_edits is not supported inside forms."`).
- Fragments: supported.
- `pandas.Styler`: not supported (`"st.data_editor: commit_edits does not support
  pandas.Styler input."`).
- Async callbacks: not supported (raise on `inspect.iscoroutinefunction`).
- Callback result must be a pandas dataframe with an editing-compatible schema (may change
  values / row count / index values, but must preserve column order, index structure, Arrow
  field types/nullability, and parsing data kinds). Incompatible results raise
  `StreamlitAPIException` (edits preserved).

Metrics: usage is tracked automatically by the existing `@gather_metrics("data_editor")`.

---

## 2. Relevant existing patterns

### 2.1 Backend `st.data_editor` (`lib/streamlit/elements/widgets/data_editor.py`)

The command builds a normalized copy of the data, marshals it to Arrow, registers the
widget, applies the deserialized edits **in place** to the copy, enqueues the proto, and
returns the edited frame converted back to the original input type:

```1339:1357:lib/streamlit/elements/widgets/data_editor.py
        serde = DataEditorSerde()

        widget_state = register_widget(
            proto.id,
            on_change_handler=on_change,
            args=args,
            kwargs=kwargs,
            deserializer=serde.deserialize,
            serializer=serde.serialize,
            ctx=ctx,
            value_type="string_value",
            # `disabled` may be a list of column names for partial disabling;
            # only enforce server-side when the entire editor is disabled.
            disabled=disabled is True,
        )

        _apply_dataframe_edits(data_df, widget_state.value, dataframe_schema)
        self.dg._enqueue("dataframe", proto, layout_config=layout_config)
        return dataframe_util.convert_pandas_df_to_data_format(data_df, data_format)
```

Key building blocks in the same file:

- `data_df = dataframe_util.convert_anything_to_pandas_df(data, ensure_copy=True)` (line
  1143) — normalized baseline copy.
- `_check_column_names`, `_fix_column_headers`, `_is_supported_index`,
  `_check_type_compatibilities` — schema/normalization checks.
- `arrow_table = pa.Table.from_pandas(data_df)` → `arrow_bytes =
  dataframe_util.convert_arrow_table_to_arrow_bytes(arrow_table)` (lines 1216, 1226).
- `dataframe_schema = determine_dataframe_schema(data_df, arrow_table.schema)` (line 1220)
  — maps column name → `ColumnDataKind` (used for parsing edits and compatibility checks).
- `compute_and_register_element_id(...)` (line 1260) — widget identity. For keyed +
  `num_rows == "fixed"`, uses a **schema signature** (`_compute_data_editor_signature`) via
  `key_as_main_identity = {"data_signature", "num_rows"}`, so value-only changes don't reset
  edits. For keyed non-fixed, identity currently includes `data=arrow_bytes`.
- Edit application helpers: `_apply_dataframe_edits`, `_apply_cell_edits`,
  `_apply_row_additions`, `_apply_row_deletions` (lines 375-585). `_apply_dataframe_edits`
  mutates the df in place: cell edits, then deletions, then additions.
- Return-type preservation: `dataframe_util.convert_pandas_df_to_data_format(df,
  data_format)` (final return). The callback always deals in `pd.DataFrame`; the final
  conversion back to the original input type reuses this exact path.

The public API surface (both `@overload`s and the implementation) is at lines 736-800; a new
keyword-only `commit_edits` param must be added to all three signatures + docstring.

Call-time policy checks already present to mirror: `check_widget_policies(...)` (line 1103),
`current_form_id(self.dg)` (line 1302), `dataframe_util.is_pandas_styler(data)` (line 1304),
`is_in_form`/`current_form_id` from `streamlit.elements.lib.form_utils`.

### 2.2 `DataEditorState`, `DataEditorSerde`, `ReadOnlyAttributeDictionary`

`DataEditorState(ReadOnlyAttributeDictionary)` is already public and lives in
`lib/streamlit/elements/widgets/data_editor.py` (lines 116-162). It supports attribute and
bracket access, is read-only, and has fields `edited_rows: dict[int, dict]`,
`added_rows: list[dict]`, `deleted_rows: list[int]`. `DataEditorSerde.deserialize` returns a
`DataEditorState`; `register_widget(..., value_type="string_value")` deserializes the JSON
wire value into it. `widget_state.value` in `data_editor()` is therefore exactly the object
the spec calls `edits` and the same object returned by `st.session_state[key]`.

`ReadOnlyAttributeDictionary` is in `lib/streamlit/util.py` (imported at line 75 of
data_editor.py).

### 2.3 Widget registration, value resolution, and "changed this run" signal

- `register_widget(...)` (`lib/streamlit/runtime/state/widgets.py`) → returns
  `RegisterWidgetResult(value, value_changed, incoming_serialized_value, ...)`
  (`lib/streamlit/runtime/state/common.py:209`). Note: `value_changed` means "backend value
  differs from what the frontend last returned" (a frontend-sync flag) — **not** "the user
  just submitted an edit". For a normal edit submission `value_changed` is `False`.
- The real "did this widget's value change between the previous and current run" signal is
  `SessionState._widget_changed(widget_id)`:

```1051:1058:lib/streamlit/runtime/state/session_state.py
    def _widget_changed(self, widget_id: str) -> bool:
        """True if the given widget's value changed between the previous
        script run and the current script run.
        """
        new_value = self._new_widget_state.get(widget_id)
        old_value = self._old_state.get(widget_id)
        changed: bool = new_value != old_value
        return changed
```

This is exactly what gates `on_change` firing in `_call_callbacks` (line 849-873). We need
the same signal available **during the script body** (inside `data_editor()`) to decide
whether a *new* edit batch was submitted this run. It is reliable at call time: at run start
`on_script_will_rerun` → `_compact_state()` moves the previous value into `_old_state` and
`set_widgets_from_proto` fills `_new_widget_state` with this run's frontend value; for an
already-registered widget, `register_widget` does not overwrite `_new_widget_state`.

`SafeSessionState.__getattr__` (`lib/streamlit/runtime/state/safe_session_state.py:121`)
proxies **item** lookups, not method calls, so a dedicated passthrough method is needed
(see step-by-step plan).

### 2.4 Callback timing (`on_change`) vs `commit_edits`

`on_change` callbacks run in `SessionState._call_callbacks()` **before the script body**
(`session_state.py:849`), driven by `_widget_changed`. `commit_edits` is fundamentally
different: it runs **inside `data_editor()` during the render**, after deserialization, so it
can receive `source_df` / `edited_df` and return a replacement frame. It must therefore be
invoked from `data_editor()`, not registered as an `on_change` handler.

### 2.5 Metrics

`@gather_metrics("data_editor")` wraps the command; `_get_command_telemetry`
(`lib/streamlit/runtime/metrics_util.py:422`) iterates positional args and `kwargs` and
records arg metadata per argument. Passing `commit_edits=<fn>` is automatically captured as a
tracked argument — no extra code needed, but confirm with a metrics test.

### 2.6 Frontend DataFrame + editing state

- Main component: `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx`. Props
  include `element: DataframeProto`, `disabled: boolean`, `widgetMgr`, `fragmentId` (lines
  115-132). `disabled` reaches it from `ElementNodeRenderer` where
  `widgetProps.disabled = widgetProps.disabled || dataframeProto.disabled`
  (`ElementNodeRenderer.tsx:699`).
- Editing capabilities come from `useDataFrameCapabilities({ editingMode, disabled, ... })`
  (DataFrame.tsx:281) which computes `canEdit`, `canAddRows`, `canDeleteRows`. Passing a
  computed "effective disabled" here is how we disable editing while in flight.
- Edit handlers: `useDataEditor(...)` (DataFrame.tsx:721) returns `onCellEdited`, `onPaste`,
  `onRowAppended`, `onDelete`, `validateCell`; these are only wired when `canEdit`/`canAddRows`
  /`canDeleteRows` (JSX at lines 1364-1400). Toolbar "Add row"/"Delete row(s)" also gated by
  `canAddRows`/`canDeleteRows`.
- Widget-state sync: `useWidgetState(...)` (`hooks/useWidgetState.ts`). It owns the
  `EditingState` ref, `syncEditState` (debounced 150ms, `DEBOUNCE_TIME_MS`), `flushEditState`,
  `resetEditingState`, `onFormCleared`, and initial hydration from the widget manager.
  `innerSyncEditState` serializes `EditingState.toJson()` and calls
  `widgetMgr.setStringValue(..., { fromUi: true }, fragmentId)` (lines 324-354) which triggers
  the rerun.
- `EditingState` class (`hooks/EditingState.ts`): `toJson`/`fromJson` (the JSON is the widget
  wire value with `edited_rows`/`added_rows`/`deleted_rows`), `getNumRows`, etc. Reset =
  `new EditingState(originalNumRows)`.
- Form-clear reset already exists via `useFormClearHelper` + `onFormCleared` →
  `resetEditingState()` (DataFrame.tsx:824-830, useWidgetState.ts:581). This is the closest
  existing "reset the editing state" mechanism; the commit-success clear is analogous but
  driven by a backend proto signal instead of a form clear.
- One-shot backend→frontend signal precedent: `element.selectionState` is applied once and
  guarded by `processedSelectionStateRef` to avoid reprocessing (DataFrame.tsx:441,
  667-703). Also `ChatInput` guards `element.setValue` with `processedSetValueRef` and resets
  the ref when `element` changes (ChatInput.tsx:163, 916-928). The commit-clear signal should
  follow this exact pattern.

### 2.7 `st.chat_input(submit_mode="disable")` disable-while-in-flight

This is the template for the editor's disable-in-flight behavior.

- Proto: `ChatInput.submit_mode` enum (`proto/streamlit/proto/ChatInput.proto:50-58`).
- Backend maps the string param to the enum (`chat.py:1087-1092`).
- Frontend (`ChatInput.tsx`):
  - `SubmittedRunScope` type (lines 113-127): `{ fragmentId, scriptRunIdAtSubmit,
    scriptRunFinishedSequence }`. Stored via `useWidgetManagerElementState` so it survives
    remounts (lines 192-198).
  - On submit, if not plain "submit" mode, set `submittedRunScope` immediately (lines
    699-712) — intentionally not waiting for `scriptRunState` to flip to RUNNING (closes the
    pre-RUNNING window, matching the spec).
  - Re-enable effect (lines 418-441): clear `submittedRunScope` when a `scriptFinished`
    arrives that (1) is after the submit baseline (`scriptRunFinishedSequence`), (2) is a run
    that started after submit (`scriptRunId !== scriptRunIdAtSubmit`), and (3) matches the
    fragment (`submittedRunMatchesFragmentIds`) or is a full-script run.
  - `isDisabledDuringRun` derived from `submittedRunScope` (lines 452-464); used to disable
    inputs; focus restored on the disable→enable edge (lines 477-483).
- `ScriptRunContext` (`frontend/lib/src/components/core/ScriptRunContext.tsx`) provides
  `scriptRunId`, `scriptRunFinishedSequence`, `scriptRunFinishedFragmentIds`,
  `scriptRunState`, `stopScript`. `DataFrame` does not currently consume it; it will need to.
- `useWidgetManagerElementState` (`frontend/lib/src/hooks/useWidgetManagerElementState`)
  stores per-element UI state in the widget manager.

### 2.8 Proto `Dataframe` message

`proto/streamlit/proto/Dataframe.proto` — shared by `st.dataframe` and `st.data_editor`.
Existing one-shot optional string fields: `selection_state` (11), `selection_default` (12).
Next free field numbers are **15+** (14 is `lazy_data`). New fields go here.

### 2.9 Exception handling + control-flow exceptions

- Inline "normal exception UI": `handle_uncaught_app_exception(ex)` →
  `show_uncaught_app_exception(ex)` (`lib/streamlit/error_util.py:82-127`). This logs and
  renders the standard red exception box (respecting `client.showErrorDetails`). Note it
  renders to `main_dg`; an inline alternative is `self.dg.exception(ex)`.
- Control-flow exceptions to re-raise (never swallow): `RerunException`, `StopException` in
  `lib/streamlit/runtime/scriptrunner_utils/exceptions.py` (both subclass
  `ScriptControlException`). Catch and re-raise `ScriptControlException` before the generic
  `except`.

### 2.10 Tests

- Python: `lib/tests/streamlit/elements/data_editor_test.py` (uses
  `DeltaGeneratorTestCase`; reads protos via `self.get_delta_from_queue().new_element.dataframe`
  and `convert_arrow_bytes_to_pandas_df`). Helper functions are unit-tested directly. There is
  no existing test that feeds widget edits back into a live `data_editor` call, so new tests
  either (a) unit-test new helper functions directly, or (b) use `AppTest`
  (`lib/streamlit/testing/v1/app_test.py`; `at.dataframe` exposes elements) to simulate the
  edit→rerun→commit loop.
- Typing: `lib/tests/streamlit/typing/` (e.g. `chat_input_types.py`). A
  `data_editor_types.py` (create if missing) should assert the new param + `DataEditorState`
  attribute/bracket access.
- Frontend: co-located `*.test.tsx`; existing `DataFrame.test.tsx`,
  `hooks/useWidgetState.test.ts`, `ChatInput.test.tsx` (submit_mode disable tests are the
  template).
- E2E: `e2e_playwright/st_data_editor_editing.py` + `_test.py` are the closest existing
  editing suites; add a new `st_data_editor_commit_edits.py` + `_test.py`.

---

## 3. Files to create / modify

### Proto
- `proto/streamlit/proto/Dataframe.proto` — add two fields to `Dataframe`:
  - `bool commit_edits = 15;` — commit-edits mode active → frontend enables disable-in-flight.
  - `bool clear_edits = 16;` — one-shot: reset frontend editing state + clear stored widget
    value (set only on the render after a successful commit).
  - Run `make protobuf` to regenerate Python + TS bindings.

### Backend
- `lib/streamlit/elements/widgets/data_editor.py`:
  - Add `commit_edits` to both `@overload`s and the implementation signature + docstring +
    a `CommitEditsCallback` type alias.
  - Add call-time validation (key required, on_change mutual-exclusion, no forms, no Styler,
    no async).
  - Set `proto.commit_edits = commit_edits is not None`.
  - New branch after `register_widget`: detect pending edits + widget-changed-this-run, run
    `commit_edits`, validate result, re-marshal Arrow on success, set `proto.clear_edits`,
    choose the render/return frame.
  - New helpers: `_has_pending_edits(state)`, `_validate_edited_dataframe_compatibility(...)`.
- `lib/streamlit/runtime/state/session_state.py` — add public
  `def widget_changed(self, widget_id: str) -> bool: return self._widget_changed(widget_id)`.
- `lib/streamlit/runtime/state/safe_session_state.py` — add a `widget_changed(widget_id)`
  passthrough (under the lock, delegating to `self._state.widget_changed`).

### Frontend
- `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx`:
  - Consume `ScriptRunContext`; track `submittedRunScope` via `useWidgetManagerElementState`.
  - Compute `commitEditsActive = element.commitEdits`, `isDisabledDuringRun`, and
    `effectiveDisabled = disabled || isDisabledDuringRun`; pass `effectiveDisabled` to
    `useDataFrameCapabilities`, `useDataEditor`, `useButtonColumnInteractions`, and the grid.
  - Set `submittedRunScope` when an edit batch is submitted (see `onEditsSubmitted` wiring).
  - Re-enable effect (clear `submittedRunScope` on the matching `scriptFinished`) — ported
    from `ChatInput`.
  - Handle `element.clearEdits` one-shot: reset `EditingState` + clear stored widget value,
    guarded by a `processedClearEditsRef` reset on `element` change.
- `frontend/lib/src/components/widgets/DataFrame/hooks/useWidgetState.ts`:
  - Accept `commitEditsActive` + an `onEditsSubmitted` callback (or expose a `flushNow`) so a
    submitted batch can immediately flush (bypass debounce) and notify the component to enter
    running mode.
  - Add a `clearEditsAndWidgetValue()` helper: `resetEditingState()` **and**
    `widgetMgr.setStringValue(id, new EditingState(0).toJson([]), { fromUi: false }, fragmentId)`
    so the empty edits are persisted without triggering an extra rerun.

### Tests
- `lib/tests/streamlit/elements/data_editor_test.py` — new unit tests (helpers + call-time
  validation + proto flags + commit flow via AppTest).
- `lib/tests/streamlit/typing/data_editor_types.py` — typing test (create if missing).
- `frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx` and/or
  `hooks/useWidgetState.test.ts` — disable-in-flight + clear-edits behavior.
- `e2e_playwright/st_data_editor_commit_edits.py` + `st_data_editor_commit_edits_test.py`.
- Consider adding a `commit_edits` example to `lib/tests/streamlit/element_mocks.py` only if
  needed (not required for a new param).

---

## 4. Implementation steps (in order)

Follow the repo order-of-implementation (proto → backend → py tests → frontend → vitest →
e2e → autofix → check).

### Step 1 — Proto
1. Add `bool commit_edits = 15;` and `bool clear_edits = 16;` to `Dataframe` in
   `proto/streamlit/proto/Dataframe.proto`, with clear comments.
2. Run `make protobuf`. Confirm `Dataframe_pb2` and TS `Dataframe` expose `commitEdits` /
   `clearEdits`.

### Step 2 — Backend `data_editor.py`

1. **Imports/types**: add `import inspect`; add
   `CommitEditsCallback: TypeAlias = Callable[["pd.DataFrame", "pd.DataFrame",
   DataEditorState], "pd.DataFrame"]`; import `handle_uncaught_app_exception` from
   `streamlit.error_util`; import `ScriptControlException` from
   `streamlit.runtime.scriptrunner_utils.exceptions`; import `is_in_form` from
   `streamlit.elements.lib.form_utils`.

2. **Signatures**: add `commit_edits: CommitEditsCallback | None = None` (keyword-only, place
   near `on_change`) to both `@overload`s and the implementation. Add a docstring section
   describing the callback contract and the initial-release constraints.

3. **Call-time validation** (near the top, after `key = to_key(key)`; the Styler check can go
   next to the existing `is_pandas_styler` usage but must run before proto build):
   ```python
   if commit_edits is not None:
       if key is None:
           raise StreamlitAPIException(
               "st.data_editor: commit_edits requires a stable widget identity. "
               "Pass a key= argument so edit state can be preserved across reruns."
           )
       if on_change is not None:
           raise StreamlitAPIException(
               "st.data_editor: commit_edits cannot be combined with on_change. "
               "Use commit_edits alone for transactional write-back."
           )
       if runtime.exists() and is_in_form(self.dg):
           raise StreamlitAPIException(
               "st.data_editor: commit_edits is not supported inside forms."
           )
       if dataframe_util.is_pandas_styler(data):
           raise StreamlitAPIException(
               "st.data_editor: commit_edits does not support pandas.Styler input."
           )
       if inspect.iscoroutinefunction(commit_edits):
           raise StreamlitAPIException(
               "st.data_editor: commit_edits does not support async callbacks."
           )
   ```
   (Import `from streamlit import runtime` if not already available, mirroring `chat.py`.)

4. **Proto flag**: after building `proto`, set `proto.commit_edits = commit_edits is not None`.

5. **Replace the final apply/enqueue/return block** with a branch:
   ```python
   widget_state = register_widget(... on_change_handler=on_change ...)  # unchanged

   if commit_edits is None:
       # Existing behavior (unchanged):
       _apply_dataframe_edits(data_df, widget_state.value, dataframe_schema)
       self.dg._enqueue("dataframe", proto, layout_config=layout_config)
       return dataframe_util.convert_pandas_df_to_data_format(data_df, data_format)

   # commit_edits mode:
   edits = widget_state.value  # DataEditorState (read-only, == st.session_state[key])
   has_pending = _has_pending_edits(edits)
   widget_changed = ctx.session_state.widget_changed(proto.id) if ctx is not None else False
   should_commit = has_pending and widget_changed

   render_df = data_df  # baseline; NEVER apply edits to the render in commit_edits mode

   if should_commit:
       edited_df = data_df.copy(deep=True)
       _apply_dataframe_edits(edited_df, edits, dataframe_schema)
       try:
           committed = commit_edits(data_df, edited_df, edits)
           committed = _validate_edited_dataframe_compatibility(
               committed, baseline_df=data_df,
               baseline_arrow_schema=arrow_table.schema,
               baseline_dataframe_schema=dataframe_schema,
           )
           # Success: render committed result and signal the frontend to clear edits.
           render_df = committed
           proto.clear_edits = True
           committed_arrow = pa.Table.from_pandas(committed)
           proto.arrow_data.data = dataframe_util.convert_arrow_table_to_arrow_bytes(
               committed_arrow
           )
       except ScriptControlException:
           raise  # st.rerun()/st.stop(): preserve edits, keep control flow
       except Exception as ex:  # noqa: BLE001 - validation or user callback error
           handle_uncaught_app_exception(ex)  # preserve edits, show normal exception UI
           render_df = data_df  # baseline

   self.dg._enqueue("dataframe", proto, layout_config=layout_config)
   return dataframe_util.convert_pandas_df_to_data_format(render_df, data_format)
   ```
   Notes:
   - In commit-edits mode we **never** call `_apply_dataframe_edits` on the frame we
     render/return. When not committing, we render the baseline `data`; the frontend overlays
     any preserved edits from its own `EditingState`. This satisfies "while edits are pending,
     `data` must remain the last committed baseline."
   - `arrow_table` (baseline) is already computed earlier and reused for validation.
   - On success we recompute only the Arrow **bytes** from the committed frame; the schema is
     guaranteed identical by validation, so the previously computed `element_id`, column
     config, and `dataframe_schema` remain valid.

6. **New helper `_has_pending_edits`**:
   ```python
   def _has_pending_edits(state: DataEditorState) -> bool:
       return bool(
           state.get("edited_rows") or state.get("added_rows") or state.get("deleted_rows")
       )
   ```

7. **New helper `_validate_edited_dataframe_compatibility`** — reuse existing schema
   machinery; raise `StreamlitAPIException` on mismatch. Compare against the baseline:
   ```python
   def _validate_edited_dataframe_compatibility(
       result: Any,
       *,
       baseline_df: pd.DataFrame,
       baseline_arrow_schema: pa.Schema,
       baseline_dataframe_schema: DataframeSchema,
   ) -> pd.DataFrame:
       import pandas as pd
       import pyarrow as pa

       if not isinstance(result, pd.DataFrame):
           raise StreamlitAPIException(
               "st.data_editor: commit_edits must return a pandas DataFrame, got "
               f"{type(result).__name__}."
           )
       # Column order must be preserved.
       if list(result.columns) != list(baseline_df.columns):
           raise StreamlitAPIException("st.data_editor: commit_edits result must preserve the column order.")
       # Index structure must be preserved (type + names); values/labels may change.
       if type(result.index) is not type(baseline_df.index) or (
           list(result.index.names) != list(baseline_df.index.names)
       ):
           raise StreamlitAPIException("st.data_editor: commit_edits result must preserve the index structure.")
       if not _is_supported_index(result.index):
           raise StreamlitAPIException("st.data_editor: commit_edits result has an unsupported index type.")
       # Arrow field types/nullability must match. (Raises if the frame is not Arrow-convertible.)
       result_arrow = pa.Table.from_pandas(result)
       def _fields(schema): return [(f.name, str(f.type), f.nullable) for f in schema]
       if _fields(result_arrow.schema) != _fields(baseline_arrow_schema):
           raise StreamlitAPIException("st.data_editor: commit_edits result must preserve Arrow field types/nullability.")
       # Parsing data kinds must match.
       if determine_dataframe_schema(result, result_arrow.schema) != baseline_dataframe_schema:
           raise StreamlitAPIException("st.data_editor: commit_edits result must preserve column data kinds.")
       return result
   ```
   Detail: `pa.Table.from_pandas` in this helper is computed once; the success branch above
   can reuse it (e.g., have the helper return `(result, result_arrow)` to avoid a second
   Arrow conversion). Also decide whether to run `_fix_column_headers` / the incompatible-
   column fixups on the result before validation. Recommendation: validate strictly and do
   **not** silently normalize, so incompatibilities surface as `StreamlitAPIException` (edits
   preserved). Because `edited_df` is derived from the already-normalized `data_df`, a
   well-behaved callback returns a compatible frame.

### Step 3 — `session_state` accessor
1. `SessionState.widget_changed(widget_id)` → returns `self._widget_changed(widget_id)`
   (public, documented).
2. `SafeSessionState.widget_changed(widget_id)` → `with self._lock: return
   self._state.widget_changed(widget_id)`.

### Step 4 — Python unit tests (see §6.1). Run:
`uv run pytest lib/tests/streamlit/elements/data_editor_test.py`.

### Step 5 — Frontend

1. `useWidgetState.ts`:
   - Add `commitEditsActive: boolean` and `onEditsSubmitted?: () => void` params.
   - When `commitEditsActive`, `innerSyncEditState` should flush immediately (or the edit
     handlers should call `flushEditState()` right away) and call `onEditsSubmitted()` after
     `setStringValue(..., { fromUi: true })`.
   - Add `clearEditsAndWidgetValue()` that calls `resetEditingState()` and
     `widgetMgr.setStringValue(id, new EditingState(0).toJson([]), { fromUi: false },
     fragmentId)`.

2. `DataFrame.tsx`:
   - `const commitEditsActive = element.commitEdits`.
   - `const { scriptRunId, scriptRunFinishedSequence, scriptRunFinishedFragmentIds } =
     useContext(ScriptRunContext)`.
   - `const [submittedRunScope, setSubmittedRunScope] =
     useWidgetManagerElementState<SubmittedRunScope | undefined>({ widgetMgr, id: element.id,
     key: "commitEditsRunScope", defaultValue: undefined })` (guard: only when `widgetMgr`
     defined; DataFrame's `widgetMgr` is optional).
   - `onEditsSubmitted`: `if (commitEditsActive) setSubmittedRunScope({ fragmentId:
     fragmentId || null, scriptRunIdAtSubmit: scriptRunId, scriptRunFinishedSequence })`.
     Pass it into `useWidgetState`.
   - `const isDisabledDuringRun = commitEditsActive && submittedRunScope !== undefined &&
     !disabled`. `const effectiveDisabled = disabled || isDisabledDuringRun`. Pass
     `effectiveDisabled` to `useDataFrameCapabilities`, `useDataEditor`,
     `useButtonColumnInteractions`, and the grid `disabled` usages (row/column select gating).
   - Re-enable effect: port the ChatInput effect that clears `submittedRunScope` on a
     matching `scriptFinished` (sequence guard + `scriptRunId !== scriptRunIdAtSubmit` +
     fragment match / full-script run).
   - Clear-edits one-shot: `processedClearEditsRef` (reset on `element` change like
     `ChatInput`'s `processedSetValueRef`); when `element.clearEdits && !processed`, call
     `clearEditsAndWidgetValue()` and set the ref. This runs on the success render; the grid
     then displays the new `element.arrowData` with an empty `EditingState`.

3. Verify the toolbar Add/Delete buttons and keyboard editing are disabled when
   `effectiveDisabled` (they are gated by `canAddRows`/`canDeleteRows`/`canEdit` derived from
   the disabled flag, so passing `effectiveDisabled` is sufficient).

### Step 6 — Vitest tests (see §6.2). Run from `frontend`:
`yarn test lib/src/components/widgets/DataFrame/DataFrame.test.tsx`.

### Step 7 — E2E app + test (see §6.3). Run:
`make run-e2e-test st_data_editor_commit_edits_test.py`.

### Step 8 — `make autofix` then `make check`.

---

## 5. Key decisions and trade-offs

### (a) Where/how to invoke `commit_edits` in the backend
- **Decision**: Invoke inside `data_editor()` after `register_widget`, gated by
  `has_pending_edits AND ctx.session_state.widget_changed(proto.id)`.
- **Why the "changed this run" gate is required**: After a failed commit, edits are preserved
  in widget state. If an *unrelated* widget triggers a later rerun, the same pending edits
  arrive again; without the gate we would re-invoke `commit_edits` (violating "no automatic
  retry"). `_widget_changed` is exactly the signal `on_change` already uses and is accurate at
  call time. `RegisterWidgetResult.value_changed` is **not** usable (different semantics —
  backend-vs-frontend sync, `False` on a normal edit submission).
- **Trade-off**: Requires a small public passthrough (`SessionState.widget_changed` +
  `SafeSessionState.widget_changed`). Alternative (rejected): make edits a one-shot
  "commit request" trigger via a new proto nonce — more proto/state complexity and duplicates
  existing machinery.
- **In commit-edits mode we never apply edits to the returned/rendered frame.** Returned frame
  is the committed result (success) or the baseline `data` (otherwise); the frontend overlays
  preserved edits visually. This matches "while edits are pending, `data` must remain the last
  committed baseline."

### (b) Clearing frontend editing state on success
- **Decision**: New one-shot proto field `Dataframe.clear_edits` (bool). On the success
  render the backend sets it; the frontend resets its `EditingState` and writes an empty edits
  JSON to the widget manager with `{ fromUi: false }` (no extra rerun), guarded by a
  `processedClearEditsRef` reset on `element` change (mirrors `ChatInput.setValue`).
- **Why not reuse the form-clear path**: forms are unsupported for `commit_edits`, and the
  form-clear helper is tied to form submission, not to a per-run backend signal.
- **Why a boolean is safe**: each rerun delivers a fresh `element` proto; the ref-reset-on-
  element-change pattern guarantees the clear runs exactly once per success render. (A
  monotonically increasing token was considered but is unnecessary given this pattern.)
- **Double-commit safety**: even if the frontend clear were skipped, the `widget_changed`
  gate prevents re-commit on subsequent unrelated reruns.
- **Display of the committed result**: because the frontend renders `element.arrowData` with a
  cleared `EditingState`, the backend must also replace `proto.arrow_data.data` with the
  committed frame's Arrow bytes on success (schema is identical, so identity/column config are
  unaffected).

### (c) Disable-while-in-flight on the frontend
- **Decision**: Port the `ChatInput submit_mode="disable"` mechanism: `SubmittedRunScope`
  stored in `useWidgetManagerElementState`, set immediately on edit submission (not waiting
  for RUNNING), cleared on the matching `scriptFinished` via `ScriptRunContext`
  (`scriptRunFinishedSequence` / `scriptRunId` / `scriptRunFinishedFragmentIds`). Gate editing
  with `effectiveDisabled = disabled || isDisabledDuringRun` passed to
  `useDataFrameCapabilities` and the edit handlers.
- **New proto field `Dataframe.commit_edits` (bool)** tells the frontend to enable this mode
  (analogous to `submit_mode != "submit"`).
- **Batching**: when `commit_edits` is active, flush the edit immediately (bypass the 150ms
  debounce) and disable on submit, so a "batch" is one user action (single cell edit, a
  paste/fill producing multiple cells in one event, or one row add/delete). This matches
  "does not accept or queue additional cell edits while disabled."
- **Fragment scoping** is inherited from the ChatInput logic (fragment vs full-script run
  matching).
- **Trade-off**: `DataFrame` gains a `ScriptRunContext` dependency and per-element UI state;
  keep the disable-in-flight code paths inert when `element.commitEdits` is false so
  `st.dataframe`/plain `data_editor` are unaffected.

### (d) Validating the returned dataframe ("editing compatibility")
- **Decision**: `_validate_edited_dataframe_compatibility` reuses the existing schema stack —
  `pa.Table.from_pandas` + `determine_dataframe_schema` + `_is_supported_index` — and compares
  against the baseline: column order, index type+names, Arrow field `(name, type, nullable)`,
  and per-column `ColumnDataKind`. Values, row count, and index labels may differ. Validation
  runs **before** `clear_edits` is set, so a failure preserves edits.
- **Trade-off**: strict validation (no silent normalization) surfaces incompatibilities as
  `StreamlitAPIException`. Because `edited_df` is derived from the already-normalized
  `data_df`, compatible callbacks pass; app authors get a precise error otherwise.

### (e) Reusing return-type preservation
- **Decision**: The final `convert_pandas_df_to_data_format(render_df, data_format)` is
  unchanged and used for both branches, so the committed frame (or baseline) is converted back
  to the original input type via the exact existing path. `commit_edits` always receives and
  returns `pd.DataFrame`; only the outermost conversion restores the original type.

### (f) Exception handling
- **Decision**: Catch `ScriptControlException` (`RerunException`/`StopException`) first and
  re-raise (preserve edits, keep control flow). Catch the generic `Exception` (covers both
  the user callback raising and validation `StreamlitAPIException`) → call
  `handle_uncaught_app_exception(ex)` to render the standard exception UI, preserve edits, and
  fall back to the baseline. Enqueue the proto after commit resolution so the editor still
  renders (with preserved edits) on failure.
- **Trade-off**: On a control-flow exception the proto isn't enqueued for that aborted run
  (the editor re-renders on the next run with preserved edits) — acceptable and consistent
  with how `st.rerun()`/`st.stop()` in a callback behave elsewhere. If inline placement is
  preferred over `main_dg`, use `self.dg.exception(ex)` instead of
  `handle_uncaught_app_exception`.

---

## 6. Test strategy

### 6.1 Python unit tests (`lib/tests/streamlit/elements/data_editor_test.py`)

Direct-helper tests (no widget round-trip needed):
- `_has_pending_edits`: true/false for each of edited_rows/added_rows/deleted_rows and empty.
- `_validate_edited_dataframe_compatibility`:
  - passes for value-only changes, row additions/deletions, index-label changes;
  - raises `StreamlitAPIException` for: non-DataFrame return, reordered columns, added/removed
    column, changed dtype/nullability (Arrow field mismatch), changed `ColumnDataKind`,
    unsupported index type.

Call-time validation tests (build the widget and assert `StreamlitAPIException` with the exact
message):
- `commit_edits` without `key`.
- `commit_edits` + `on_change`.
- `commit_edits` inside `st.form`.
- `commit_edits` with a `pandas.Styler` input.
- `commit_edits` with an `async def` callback.

Proto tests:
- `proto.commit_edits` is `True` when set, `False`/default otherwise.
- Default `data_editor` sets neither `commit_edits` nor `clear_edits`.

Commit-flow tests (prefer `AppTest` to exercise edit→rerun→commit):
- No pending edits → callback not called; returns/renders `data`; `clear_edits` not set.
- Pending edits + widget changed → callback receives `source_df` (baseline), `edited_df`
  (edits applied), and `edits` (a `DataEditorState` with attribute + bracket access); on
  success the rendered Arrow equals the returned frame and `proto.clear_edits` is `True`.
- Rejection: callback returns `source_df` unchanged → treated as success (edits cleared, baseline shown).
- Callback raises `Exception` → exception surfaced, `clear_edits` not set, `data_editor`
  returns baseline, edits preserved (widget value unchanged next run).
- Validation failure (incompatible return) → `StreamlitAPIException` surfaced, `clear_edits`
  not set, baseline returned, edits preserved.
- `st.rerun()`/`st.stop()` inside the callback → propagates (edits preserved), `clear_edits`
  not set.
- Pending edits but widget **not** changed this run (simulate unrelated rerun) → callback not
  re-invoked (guards "no automatic retry").
- Return-type preservation: a non-DataFrame input (e.g. list/np array) with `commit_edits`
  returns the committed data converted back to the original type.
- Metrics: assert `commit_edits` is recorded as a tracked argument for the `data_editor`
  command (follow existing metrics-assertion patterns).

Typing test `lib/tests/streamlit/typing/data_editor_types.py`: `assert_type` on the return
type, and assert both `edit_state.edited_rows` and `edit_state["edited_rows"]` (per the
lib test guide for `ReadOnlyAttributeDictionary` return values).

### 6.2 Frontend unit tests

`DataFrame.test.tsx` (and/or `useWidgetState.test.ts`), using the `ChatInput.test.tsx`
submit_mode tests as the template:
- When `element.commitEdits` is true and an edit is submitted, the grid becomes disabled
  (no further edits accepted) until a matching `scriptFinished`; assert it re-enables after
  the finish and does **not** re-enable on an unrelated/earlier finish (sequence + scriptRunId
  + fragment matching).
- When `element.clearEdits` is true, `EditingState` is reset and the widget value is set to
  empty edits with `fromUi: false` (assert `setStringValue` called with the empty JSON and no
  rerun-triggering `fromUi: true`); processed only once per `element`.
- When `element.commitEdits` is false, none of the above behavior activates (regression guard
  for `st.dataframe`/plain `data_editor`).
- Focus is restored on the disable→enable transition (mirrors ChatInput), if applicable.

### 6.3 E2E tests (`e2e_playwright/`)

`st_data_editor_commit_edits.py` app covering: success commit (callback mutates and returns a
frame; edits clear and committed values show), rejection/revert (callback returns
`source_df`), failure (callback raises → exception shown, edits preserved), each `num_rows`
mode ("fixed"/"add"/"delete"/"dynamic"), and a fragment-scoped editor. Use `st.session_state`
to persist committed results across reruns.

`st_data_editor_commit_edits_test.py` (run via `make run-e2e-test`): edit a cell → editor
disables while the run is in flight → on success edits clear and committed value is shown;
on failure the exception is visible and the edit is preserved (still shown, editor
re-enabled); verify the disabled state blocks further edits during the in-flight window;
verify add/delete-row flows for the relevant `num_rows` modes; verify the fragment case
re-enables on fragment completion.

---

## 7. Open questions / notes for the implementer

- **Exception placement**: `handle_uncaught_app_exception` renders to `main_dg` (matches the
  standard uncaught-exception look). If the team prefers the exception directly under the
  editor, switch to `self.dg.exception(ex)`. Either satisfies "normal exception UI".
- **`num_rows` non-fixed identity**: not a blocker — during the pending-edit phase the app
  passes the unchanged baseline `data`, so `element_id` is stable and edits are preserved;
  after a successful commit the app persists the result and passes it as new `data` on the
  next run (new identity is fine because edits were cleared). Only the Arrow **bytes** are
  swapped on the success render; identity is untouched that run.
- **`widget_state.value` mutation**: `edits` must remain the read-only `DataEditorState`; apply
  edits to a `copy(deep=True)` (`edited_df`) so the object handed to `commit_edits` is not
  mutated (it must equal `st.session_state[key]`).
- **`ctx is None`** (bare-script execution): fall back to no-commit behavior (render baseline)
  since `widget_changed` needs a context.
