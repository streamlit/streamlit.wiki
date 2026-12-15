# Implementation Plan: `commit_edits` Callback for `st.data_editor`

## 1. Feature Requirements Summary

Based on [`specs/2026-08-06-data-editor-commit-edits/product-spec.md`](../specs/2026-08-06-data-editor-commit-edits/product-spec.md):

- **Public API**: Add optional keyword-only parameter `commit_edits` to `st.data_editor`:
  ```python
  commit_edits: Callable[
      [pd.DataFrame, pd.DataFrame, DataEditorState],
      pd.DataFrame,
  ] | None = None
  ```
- **Callback contract**:
  - Invoked on edit-driven reruns when pending edits are non-empty, after Streamlit deserializes and applies pending edits.
  - Arguments: `(source_df, edited_df, edits)`:
    - `source_df`: normalized `pd.DataFrame` baseline before pending edits (defensive copy).
    - `edited_df`: `pd.DataFrame` copy with all pending edits already applied.
    - `edits`: read-only `DataEditorState` from `streamlit.typing` (supporting both `edits.edited_rows` and `edits["edited_rows"]`).
  - Always receives and returns `pd.DataFrame` even for non-pandas inputs; Streamlit converts the validated return value back to the original input format using the existing `convert_pandas_df_to_data_format` path.
  - Result is the baseline for the **current render only**; apps remain responsible for persisting to session state, DB, or cache.
- **Behavior matrix**:
  1. **No pending edits**: Do not call `commit_edits`; render `data` normally and return converted baseline.
  2. **Callback succeeds**: Validate return value for editing compatibility **before** clearing pending edits. On valid return: render the returned dataframe in the current render, clear pending edits on backend and frontend (including when returning unchanged `source_df` to reject/revert), and return the converted result.
  3. **Validation raises `StreamlitAPIException` or callback raises any `Exception`**: Preserve pending edit state on backend and frontend, render the editor with the baseline data (so preserved edits remain visible for correction), surface Streamlit's normal exception UI (`handle_user_script_exception`), and return the last committed baseline (converted to original format) — never the rejected result or uncommitted edits. Do **not** auto-retry on unrelated reruns; only another edit-driven rerun invokes `commit_edits` again.
  4. **Callback calls `st.rerun()` or `st.stop()`**: Preserve pending edit state (no successful return) and let `RerunException` / `StopException` propagate normally without infinite replay loops.
- **Call-time constraints** (all raise `StreamlitAPIException` or a specific subclass at call time):
  - `key` is required (`key is None` raises).
  - `on_change` is mutually exclusive with `commit_edits` (callable `on_change`, `on_change="ignore"`, `args`, and `kwargs` raise; default `on_change="rerun"` and `on_change=None` are allowed).
  - Inside `st.form` is not supported (raises).
  - `pandas.Styler` input is not supported (raises).
  - Non-callable or async (`inspect.iscoroutinefunction`) `commit_edits` is not supported (raises).
  - `num_rows`: supported for `"fixed"`, `"add"`, `"delete"`, and `"dynamic"`.
  - Fragments: supported for execution, state clearing, and scoped in-flight disabling.
- **Schema compatibility validation**:
  - Allowed to change: cell values, row count, index values.
  - Must preserve: `pd.DataFrame` type, supported index type, column names & exact order, index structure (type, `nlevels`, names), Arrow field names/types/nullability, and parsing `ColumnDataKind` schema (`DataframeSchema`).
- **Frontend in-flight disabling**:
  - When `commit_edits` is configured, disable the editor immediately when an edit batch is submitted and keep it disabled until the matching full-script or fragment rerun finishes (matching `st.chat_input(submit_mode="disable")`, including closing the brief window before `SCRIPT_STARTED`).
  - While disabled, reject/prevent additional cell edits, pastes, fill-handle edits, row additions, and row deletions.
- **Telemetry**: Track `commit_edits` parameter usage automatically via `@gather_metrics("data_editor")`.

---

## 2. Relevant Existing Patterns in the Codebase

| Area | File & Lines | Pattern to Follow |
|------|--------------|-------------------|
| Data editor backend & serde | `lib/streamlit/elements/widgets/data_editor.py` (L129–295, L1315–1657) | `DataEditorState`, `DataEditorSerde`, `_compute_data_editor_signature` (already accepts `include_row_count: bool` from PR #15884!), `_apply_dataframe_edits`, `determine_dataframe_schema`, `convert_pandas_df_to_data_format` |
| One-shot frontend sync | `lib/streamlit/elements/arrow.py` (L1410–1435), `lib/streamlit/delta_generator.py` (L554, L627), `frontend/lib/src/render-tree/AppRoot.ts` (L55–68) | Passing `has_one_shot_effect=True` to `self.dg._enqueue(...)` prevents `AppRoot` from reusing the cached `ElementNode`, ensuring a fresh `element` object reference even when Arrow bytes are identical |
| Widget state change detection | `lib/streamlit/runtime/state/session_state.py` (L890–985, L1359–1397, L1606–1842), `lib/streamlit/runtime/state/common.py` (L230–280), `lib/streamlit/runtime/state/safe_session_state.py` | `SessionState._widget_changed(wid)` compares `_new_widget_state` vs `_old_state`; `RegisterWidgetResult` carries per-run widget metadata back to the widget |
| Uncaught exception handling | `lib/streamlit/error_util.py` (L82–211), `lib/streamlit/runtime/scriptrunner/exec_code.py` (L135–166), `lib/streamlit/runtime/scriptrunner_utils/exceptions.py` | `RerunException` & `StopException` inherit from `ScriptControlException(BaseException)` (not `Exception`); `handle_user_script_exception(ex, ctx.on_script_error)` logs, invokes `on_script_error`, and renders with `apply_show_error_details=True` |
| Reusable Streamlit errors | `lib/streamlit/errors.py` (L420–470, L593, L738), `lib/tests/streamlit/errors_test.py` | Prefer `StreamlitMissingRequiredParameterError`, `StreamlitIncompatibleParametersError`, `StreamlitInvalidLayoutContextError`, `StreamlitInvalidParameterTypeError`; any bare `StreamlitAPIException` must pass kebab-case `error_id=` |
| In-flight run-scope disabling | `frontend/lib/src/components/widgets/ChatInput/ChatInput.tsx` (L105–130, L188–204, L403–474, L710–723), `frontend/lib/src/components/core/ScriptRunContext.tsx` | `SubmittedRunScope` (`fragmentId`, `scriptRunIdAtSubmit`, `scriptRunFinishedSequence`) persisted via `widgetMgr` element state, cleared on matching `scriptRunFinishedSequence` + `scriptRunId` + `scriptRunFinishedFragmentIds` |
| DataFrame frontend state & capabilities | `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx` (L310–370, L756–779, L1147–1176, L1466–1550), `hooks/useWidgetState.ts`, `hooks/useDataFrameCapabilities.ts`, `hooks/useColumnLoader.ts`, `hooks/useEditReconciliation.ts` | Passing `effectiveDisabled` into `useDataFrameCapabilities`, `useColumnLoader`, `useButtonColumnInteractions`, and `useSelectionHandler` disables all editing, adding, deleting, pasting, fill-handle, and cell overlays |
| Agent API coverage | `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py` (L100–125) | Every public parameter on `st.data_editor` must be either described in `agent_spec.element(...)` or listed in `_OMITTED["data_editor"]` |
| Public typing tests | `lib/tests/streamlit/typing/data_editor_types.py` | All 5 overloads tested with `assert_type` under both `mypy` and `ty` |

---

## 3. Detailed Design of Critical Areas

### 3.1. Stable Widget Identity (`element_id`) Across Commits

When `commit_edits` is configured, a successful commit may legitimately change cell values, row count (adds/deletes or DB reload), and index values (new primary keys or shifted RangeIndex stop). On the next rerun, the app passes the updated dataframe as `data`, while the browser sends subsequent edits under the `element.id` from the previous render.

- **If `element_id` hashed `arrow_bytes`, row count, or index values**, the next rerun would compute a new `element_id` and silently drop the user's next edit!
- **Solution**:
  - Extend `_compute_data_editor_signature` with `include_index_values: bool = True` (default preserves existing PR #15884 behavior for `num_rows="fixed"` without `commit_edits`).
  - Set `use_signature_identity = key is not None and (num_rows == "fixed" or commit_edits is not None)`.
  - When `commit_edits is not None`:
    - `key_as_main_identity = {"data_signature", "num_rows"}`
    - Call `_compute_data_editor_signature(..., include_row_count=False, include_index_values=False)`.
  - **Invariant**: The exact properties hashed by `_compute_data_editor_signature(..., include_row_count=False, include_index_values=False)` — `data_format`, `columns`, `index_type`, `index_names`, `arrow_schema` `(name, type, nullable)`, `dataframe_schema` — are the exact properties validated by `_validate_committed_dataframe`. Therefore, any validated committed dataframe produces the **identical `element_id`** on subsequent reruns, while any incompatible schema change (or `num_rows` / `disabled` change) cleanly resets the widget.

### 3.2. Edit-Driven Rerun Detection (Avoiding Retries on Unrelated Reruns)

To ensure `commit_edits` runs **only** on edit-driven reruns (and does **not** re-run when an unrelated widget triggers a rerun after a preserved failure, nor infinite-loop after `st.rerun()`):

- Add two small, **element-agnostic** capabilities to `SessionState` / `SafeSessionState` / `RegisterWidgetResult`:
  1. `RegisterWidgetResult.incoming_value_changed: bool = False`:
     - Track `_changed_widget_ids_this_run: set[str]` on `SessionState`.
     - Reset in `SessionState.clear()`, at the start of `on_script_will_rerun(...)`, and in `on_script_finished(...)` (so an explicit `st.rerun()` from inside `commit_edits` starts the next run with an empty set, preventing infinite loops).
     - In `on_script_will_rerun(...)`:
       - Before `_compact_state()`: for any `user_key` in `_new_session_state` mapped to a known `wid`, compare `_new_session_state[user_key]` to the previous value (`_new_widget_state.get(wid)` if present else `_old_state.get(wid)`); if different, add `wid` to `_changed_widget_ids_this_run`. This ensures `AppTest` (`at.session_state["editor"] = {...}; at.run()`) works identically to browser `BackMsg`s.
       - After `set_widgets_from_proto(fresh_widget_states)`: for each `wid` in `_new_widget_state`, if `self._widget_changed(wid)`, add `wid` to `_changed_widget_ids_this_run`. (No extra widget scan: `_call_callbacks` already iterates `_new_widget_state` and calls `_widget_changed`.)
     - In `register_widget(...)` (after `_set_widget_metadata` and `disabled` enforcement, before default initialization):
       ```python
       has_incoming_first_run_value = (
           not metadata.disabled
           and not url_binding_resolved
           and widget_id in self._new_widget_state
           and widget_id not in self._old_state
       )
       incoming_value_changed = not metadata.disabled and (
           widget_id in self._changed_widget_ids_this_run
           or has_incoming_first_run_value
       )
       ```
  2. `SessionState.reset_widget_value(widget_id: str, value: Any) -> None` (mirrored on `SafeSessionState`):
     - Sets `self._new_widget_state.set_from_value(widget_id, value)`, `self._old_state[widget_id] = value`, and `self._changed_widget_ids_this_run.discard(widget_id)`.
     - Ensures:
       - `st.session_state[key]` immediately reflects empty `DataEditorState` right after `st.data_editor` returns.
       - On the next rerun, `_old_state[element_id]` is empty, so even if the user makes the **exact same edit again** after a reject-by-returning-`source_df`, `_widget_changed` sees `empty != edit` (`True`) and invokes `commit_edits` again.
       - If downstream script code calls `st.rerun()` after a successful commit, edits stay cleared.

- **Invocation condition inside `data_editor()`**:
  - Normalize `edits = _ensure_data_editor_state(widget_state.value)` (handles plain dicts assigned via `AppTest`).
  - `_has_pending_edits(edits)` is `bool(edits["edited_rows"] or edits["added_rows"] or edits["deleted_rows"])`.
  - Invoke `commit_edits` if and only if:
    ```python
    commit_edits is not None
    and disabled is not True
    and widget_state.incoming_value_changed
    and _has_pending_edits(edits)
    ```
  - **Return value rule when `commit_edits is not None`**:
    - On successful commit: return `convert_pandas_df_to_data_format(committed_df, data_format)`.
    - Otherwise (no edits, unrelated rerun with preserved failed edits, or commit failure this run): return `convert_pandas_df_to_data_format(baseline_df, data_format)`. Uncommitted or failed edits **never** leak into the return value.

### 3.3. Exception Handling & Control-Flow Semantics

```python
baseline_df = data_df  # Normalized copy of `data` before pending edits
result_df = baseline_df
should_clear_editing_state = False
commit_error: Exception | None = None

if (
    commit_edits is not None
    and disabled is not True
    and widget_state.incoming_value_changed
    and _has_pending_edits(edits)
):
    edited_df = _apply_dataframe_edits(
        baseline_df.copy(), edits, dataframe_schema
    )
    try:
        committed = commit_edits(baseline_df.copy(), edited_df, edits)
        validated_df, committed_arrow_bytes = _validate_committed_dataframe(
            committed,
            source_df=baseline_df,
            source_arrow_schema=arrow_table.schema,
            source_dataframe_schema=dataframe_schema,
        )
    except Exception as ex:
        # Preserve pending edits; defer error display until after the editor
        # proto is enqueued so the editor stays visible for correction.
        commit_error = ex
    else:
        proto.arrow_data.data = committed_arrow_bytes
        proto.clear_editing_state = True
        should_clear_editing_state = True
        result_df = validated_df
        if ctx is not None:
            ctx.session_state.reset_widget_value(
                proto.id, _empty_data_editor_state()
            )
elif commit_edits is None:
    result_df = _apply_dataframe_edits(baseline_df, edits, dataframe_schema)
```

Then:
1. Enqueue `proto` with `has_one_shot_effect=should_clear_editing_state`.
2. If `commit_error is not None`:
   - Call `handle_user_script_exception(commit_error, ctx.on_script_error if ctx else None)`.
   - This logs the exception (respecting `logger.enableRich`), invokes any custom `on_script_error` handler, and renders Streamlit's normal exception element right below the editor (respecting `client.showErrorDetails` redaction, setting `agent_props(uncaught=True)`, and populating `AppTest.exception`).
   - Because `proto` was already enqueued with baseline `arrow_bytes` and `clear_editing_state=False`, the editor stays mounted on screen with the user's preserved edits intact so they can correct them and trigger another edit-driven rerun.
3. `st.rerun()` (`RerunException`) and `st.stop()` (`StopException`) inherit from `ScriptControlException(BaseException)`, so `except Exception` never catches them — they propagate cleanly while leaving pending edits preserved in `SessionState`.
4. Return `dataframe_util.convert_pandas_df_to_data_format(result_df, data_format)`.

### 3.4. Schema Compatibility Validation (`_validate_committed_dataframe`)

Checked **before** clearing pending edits:

1. **Return type**: `isinstance(result, pd.DataFrame)`. If not (e.g. `None`, `dict`, `pl.DataFrame`, coroutine), close coroutine if `inspect.iscoroutine(result)` to avoid unawaited-coroutine warnings, and raise `StreamlitAPIException(..., error_id="data-editor-commit-edits-invalid-return-type")`.
2. **Supported index**: `_is_supported_index(result.index)`. Rejects unsupported types like `MultiIndex`, `IntervalIndex`, `PeriodIndex`.
3. **Columns & order**: Reject `isinstance(result.columns, pd.MultiIndex)` or `tuple(result.columns) != tuple(source_df.columns)`. (Because `source_df.columns` are already unique, non-`_index` strings after `_fix_column_headers`, tuple equality verifies exact names, exact order, and string type.)
4. **Index structure**: Verify `type(result.index) is type(source_df.index)`, `result.index.nlevels == source_df.index.nlevels`, and `tuple((n is None, n) for n in result.index.names) == tuple((n is None, n) for n in source_df.index.names)`.
   - **Actionable RangeIndex hint**: When `isinstance(source_df.index, pd.RangeIndex)` and `not isinstance(result.index, pd.RangeIndex)` (common when a callback deletes a non-edge row from a 4+ row `RangeIndex` dataframe via `edited_df` without calling `reset_index(drop=True)`, because pandas downgrades non-arithmetic index sequences to `Index(int64)`), include a clear hint in the error message advising `reset_index(drop=True)`.
5. **Arrow conversion & field types/nullability**: Convert `pa.Table.from_pandas(result)` (wrapping Arrow conversion errors in `StreamlitAPIException`), then assert:
   ```python
   [(f.name, str(f.type), f.nullable) for f in committed_arrow_table.schema]
   == [(f.name, str(f.type), f.nullable) for f in source_arrow_schema]
   ```
6. **Parsing data kinds**: Compute `determine_dataframe_schema(result, committed_arrow_table.schema)` and assert equality with `source_dataframe_schema`.
7. All schema mismatches raise `StreamlitAPIException` with `error_id="data-editor-commit-edits-incompatible-schema"`.
8. On success, return `(result, dataframe_util.convert_arrow_table_to_arrow_bytes(committed_arrow_table))` (single Arrow conversion).

### 3.5. Call-Time Validation & Exact Error Types

Run at call time (never caught by the commit handler) when `commit_edits is not None`:

1. **Callable & synchronous check**:
   - `if not callable(commit_edits): raise StreamlitInvalidParameterTypeError("commit_edits", type(commit_edits).__name__, ["callable", "None"])`
   - `if inspect.iscoroutinefunction(commit_edits) or inspect.iscoroutinefunction(getattr(commit_edits, "__call__", None)): raise StreamlitAPIException("st.data_editor: `commit_edits` does not support async callbacks. Pass a synchronous callable.", error_id="data-editor-commit-edits-async-callback")`
2. **Required `key`**:
   - `if key is None: raise StreamlitMissingRequiredParameterError("key", detail="st.data_editor: `commit_edits` requires a stable widget identity. Pass a `key=` argument so edit state can be preserved across reruns.")`
3. **Mutually exclusive with `on_change` / `args` / `kwargs`**:
   - `if on_change_callback is not None: raise StreamlitIncompatibleParametersError("commit_edits", "on_change", explanation="Use `commit_edits` alone for transactional write-back.")`
   - `if on_change == "ignore": raise StreamlitIncompatibleParametersError("commit_edits", 'on_change="ignore"', explanation="Use `commit_edits` alone for transactional write-back.")`
   - `if args is not None: raise StreamlitIncompatibleParametersError("commit_edits", "args", explanation="`commit_edits` receives `(source_df, edited_df, edits)` directly.")`
   - `if kwargs is not None: raise StreamlitIncompatibleParametersError("commit_edits", "kwargs", explanation="`commit_edits` receives `(source_df, edited_df, edits)` directly.")`
4. **Disallowed inside `st.form`**:
   - `if is_in_form(self.dg): raise StreamlitInvalidLayoutContextError("st.data_editor: `commit_edits` is not supported inside forms.")`
5. **Disallowed with `pandas.Styler`**:
   - `if dataframe_util.is_pandas_styler(data): raise StreamlitAPIException("st.data_editor: `commit_edits` does not support `pandas.Styler` input.", error_id="data-editor-commit-edits-unsupported-styler")`

Note: All five error classes (`StreamlitInvalidParameterTypeError`, `StreamlitMissingRequiredParameterError`, `StreamlitIncompatibleParametersError`, `StreamlitInvalidLayoutContextError`, `StreamlitAPIException`) are subclasses of `StreamlitAPIException`.

### 3.6. Protobuf Changes (`proto/streamlit/proto/Dataframe.proto`)

Add two fields to `message Dataframe` and run `make protobuf`:

```protobuf
  // One-shot flag set when the backend cleared pending edits (e.g. after a
  // successful commit_edits callback). Paired with has_one_shot_effect=true so
  // the frontend resets local EditingState and WidgetStateManager even when
  // arrow_data is unchanged (such as reverting edits by returning source_df).
  bool clear_editing_state = 17;

  // When true (commit_edits is configured), the frontend disables editing as
  // soon as an edit batch is submitted and keeps it disabled until the
  // matching full-script or fragment rerun finishes.
  bool disable_on_edit = 18;
```

### 3.7. Frontend Edit-State Clearing & In-Flight Disabling

#### A. Shared `useSubmittedRunScope` hook (`frontend/lib/src/hooks/useSubmittedRunScope.ts`)
Per `frontend/AGENTS.md` ("Move a helper to a shared module once a second element needs it"), extract the `SubmittedRunScope` state + completion-matching effect from `ChatInput.tsx` into `frontend/lib/src/hooks/useSubmittedRunScope.ts`:
- Inputs: `{ widgetMgr: WidgetStateManager | undefined, id: string, fragmentId?: string }`.
- Persists `SubmittedRunScope | undefined` in `widgetMgr` element state (`key: "submittedRunScope"`) when `widgetMgr` is defined and `id` is non-empty (falling back to local `useState` when `widgetMgr` is `undefined`).
- Consumes `ScriptRunContext` (`scriptRunId`, `scriptRunFinishedSequence`, `scriptRunFinishedFragmentIds`).
- Exposes `{ isRunPending: boolean, markRunSubmitted: () => void }`.
- Completion guard (identical to `ChatInput`): clears `submittedRunScope` only when:
  1. `scriptRunFinishedSequence > submittedRunScope.scriptRunFinishedSequence`, AND
  2. `scriptRunId !== submittedRunScope.scriptRunIdAtSubmit`, AND
  3. `submittedRunMatchesFragmentIds(scriptRunFinishedFragmentIds) || scriptRunFinishedFragmentIds.length === 0`.
- Update `ChatInput.tsx` to use `useSubmittedRunScope` (zero behavior change; covered by existing `ChatInput.test.tsx`).

#### B. Clearing edit state in `useWidgetState.ts`
- **Mount-with-clear guard**: In the initial hydration `useEffect`, skip hydrating from `widgetMgr` when `element.clearEditingState` is `true` (handles the case where `commit_edits` calls `st.warning(...)` before returning and shifts delta path, causing a remount on the commit render).
- **Render-time reset (no flash of stale edits)**: Track `processedClearRenderRef = useRef<DataframeProto | null>(null)` and inside `useExecuteWhenChanged([element])`:
  - If `element.clearEditingState` and `processedClearRenderRef.current !== element`:
    - `processedClearRenderRef.current = element`
    - `editingStateRef.current = new EditingState(originalNumRows)`
    - `setNumRows(editingStateRef.current.getNumRows())`
- **Effect-time `widgetMgr` sync**: Track `processedClearEffectRef = useRef<DataframeProto | null>(null)` and in `useEffect([element, widgetMgr, fragmentId, cancelSyncEditState])`:
  - If `element.clearEditingState` and `processedClearEffectRef.current !== element`:
    - `processedClearEffectRef.current = element`
    - `cancelSyncEditState()` (cancels any queued debounced edit)
    - If `widgetMgr`: `widgetMgr.setStringValue(element.id, new EditingState(0).toJson([]), { formId: element.formId, fragmentId, fromUser: false })`
  - Because `has_one_shot_effect=True` guarantees a fresh `element` reference on every successful commit, back-to-back reverts returning identical `source_df` each get a new `element` reference and reliably clear both `editingStateRef` and `widgetMgr`.
  - Because `has_one_shot_effect=True` also provides a fresh `element.arrowData` object, `DataFrame`'s `useMemo` constructs a fresh `Quiver` -> fresh `getCellContent` -> Glide repaints reverted cells immediately.

#### C. Disabling during commit in `DataFrame.tsx` & `useWidgetState.ts`
- In `DataFrame.tsx`:
  - Call `const { isRunPending, markRunSubmitted } = useSubmittedRunScope({ widgetMgr, id: element.id, fragmentId })`.
  - Derive:
    ```ts
    const isDisabledDuringCommit =
      !disabled && element.disableOnEdit && isRunPending
    const effectiveDisabled = disabled || isDisabledDuringCommit
    ```
  - Pass `onEditBatchSubmitted={element.disableOnEdit && !element.ignoreRerun && !isValidFormId(element.formId) ? markRunSubmitted : undefined}` to `useWidgetState`.
  - Pass `disabled={effectiveDisabled}` (instead of `disabled`) to:
    - `useDataFrameCapabilities` -> sets `canEdit = false`, `canAddRows = false`, `canDeleteRows = false`, `supportsFillHandle = false`, removes `onCellEdited`, `onPaste`, `onDelete`, `onRowAppended`, trailing row, and toolbar Add/Delete buttons.
    - `useColumnLoader` -> sets `isEditable = false` on all columns (blocks opening cell editors and hides editable column icons).
    - `useButtonColumnInteractions`, `useSelectionHandler`, and `rowSelect` / `columnSelect` props on `GlideDataEditor`.
  - Set `aria-disabled={effectiveDisabled || undefined}` on `StyledResizableContainer` (improves accessibility and provides a clean semantic signal for E2E & unit tests).
  - In `useWidgetState.ts` inside `innerSyncEditState`:
    - Only when `currentEditingState !== currentWidgetState`: call `widgetMgr.setStringValue(...)`, and then immediately invoke `onEditBatchSubmitted?.()`. (Because `onEditBatchSubmitted` only fires when an actual rerun is triggered, the editor can never become stuck disabled on a no-op.)
    - Also guard `syncEditState` against firing while `isDisabledDuringCommit` is true (belt-and-suspenders alongside removing Glide's edit handlers).

---

## 4. Files to Create or Modify

### Protobuf
1. **`proto/streamlit/proto/Dataframe.proto`** — Add `bool clear_editing_state = 17;` and `bool disable_on_edit = 18;`, then run `make protobuf` (updates generated Python & TS protobuf files).

### Backend (Python)
2. **`lib/streamlit/runtime/state/common.py`** — Add `incoming_value_changed: bool = False` field to `RegisterWidgetResult`.
3. **`lib/streamlit/runtime/state/session_state.py`** — Add element-agnostic `_changed_widget_ids_this_run`, populate in `on_script_will_rerun`, clear in `clear()` / `on_script_finished()`, compute `incoming_value_changed` in `register_widget()`, and add `reset_widget_value(widget_id, value)`.
4. **`lib/streamlit/runtime/state/safe_session_state.py`** — Expose thread-safe `reset_widget_value(widget_id, value)`.
5. **`lib/streamlit/elements/widgets/data_editor.py`** —
   - Add `commit_edits` parameter to all 5 `@overload` signatures, implementation signature, and Numpydoc docstring (including `commit_edits` documentation, reject-by-return, `RangeIndex` `reset_index(drop=True)` note, and runnable example).
   - Add `include_index_values: bool = True` to `_compute_data_editor_signature` and use signature identity (`include_row_count=False, include_index_values=False`) when `commit_edits is not None`.
   - Add private helpers: `_validate_commit_edits_args(...)`, `_ensure_data_editor_state(...)`, `_has_pending_edits(...)`, `_empty_data_editor_state()`, `_validate_committed_dataframe(...)`.
   - Set `proto.disable_on_edit = commit_edits is not None`.
   - Implement commit execution, validation, state clearing (`proto.clear_editing_state = True`, `has_one_shot_effect=True`, `reset_widget_value`), deferred exception handling via `handle_user_script_exception`, and baseline return on failure/unrelated reruns.

### Frontend (TypeScript)
6. **`frontend/lib/src/hooks/useSubmittedRunScope.ts`** *(new)* — Shared run-scope disabling hook extracted from `ChatInput.tsx`, supporting optional `widgetMgr`.
7. **`frontend/lib/src/hooks/useSubmittedRunScope.test.ts`** *(new)* — Unit tests for run-scope tracking, fragment matching, unrelated in-flight runs, full-script superseding, and missing `widgetMgr`.
8. **`frontend/lib/src/components/widgets/ChatInput/ChatInput.tsx`** — Refactor to use `useSubmittedRunScope` (removes duplicated `SubmittedRunScope` state & clearing effect).
9. **`frontend/lib/src/components/core/ScriptRunContext.tsx`** — Update JSDoc comment on `scriptRunFinishedSequence` / `scriptRunFinishedFragmentIds` to note `DataFrame` / `useSubmittedRunScope`.
10. **`frontend/lib/src/components/widgets/DataFrame/hooks/useWidgetState.ts`** — Handle `element.clearEditingState` (skip initial hydration on clear, render-time `EditingState` reset, effect-time debounce cancel + `widgetMgr` clear) and invoke `onEditBatchSubmitted` when an edit batch is submitted.
11. **`frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx`** — Wire `useSubmittedRunScope`, compute `effectiveDisabled = disabled || isDisabledDuringCommit`, pass `effectiveDisabled` to capabilities/column-loader/interactions, pass `onEditBatchSubmitted` to `useWidgetState`, and set `aria-disabled={effectiveDisabled || undefined}`.

### Agent API, Embedded Skills, & Tests
12. **`lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py`** — Add `"commit_edits": _CALLBACK` to `_OMITTED["data_editor"]`.
13. **`lib/streamlit/.agents/skills/developing-with-streamlit/references/data-display.md`** — Add concise `commit_edits` guidance under "Editing data with st.data_editor".
14. **`lib/tests/streamlit/elements/data_editor_test.py`** — Comprehensive Python unit tests (plus AppTest integration tests).
15. **`lib/tests/streamlit/typing/data_editor_types.py`** — Typing tests for `commit_edits` across overloads and invalid callbacks.
16. **`frontend/lib/src/components/widgets/DataFrame/hooks/useWidgetState.test.ts`** — Unit tests for `clearEditingState` (unchanged data, back-to-back clears, mount-with-clear, cancelling debounced sync) and `onEditBatchSubmitted`.
17. **`frontend/lib/src/components/widgets/DataFrame/DataFrame.test.tsx`** — Unit tests for in-flight disabling on submit, re-enabling on matching full/fragment run finish, ignoring unrelated runs/fragments, and `aria-disabled`.
18. **`e2e_playwright/st_data_editor_commit_edits.py` & `e2e_playwright/st_data_editor_commit_edits_test.py`** *(new, or added to `st_data_editor_editing` — see Section 6)* — Full-stack Playwright E2E tests.

### Shared-Code Touchpoints Justification
- `SessionState` / `SafeSessionState` / `RegisterWidgetResult`: Two tiny, completely element-agnostic primitives (`incoming_value_changed` and `reset_widget_value`) with zero element-type branching and zero extra per-rerun scans.
- `useSubmittedRunScope.ts`: Shared hook used by two widgets (`ChatInput` and `DataFrame`), directly following `frontend/AGENTS.md`.
- `ElementNodeRenderer.tsx`, `App.tsx`, `WidgetStateManager.ts`, `DeltaGenerator`: **Zero changes needed** (`has_one_shot_effect`, `ScriptRunContext`, and `DataframeProto` wiring already exist).

---

## 5. Ordered Implementation Steps

1. **Protobuf**: Edit `proto/streamlit/proto/Dataframe.proto` (add `clear_editing_state` and `disable_on_edit`) and run `make protobuf`.
2. **Backend state primitives**: Update `lib/streamlit/runtime/state/common.py`, `session_state.py`, and `safe_session_state.py` to add `incoming_value_changed` and `reset_widget_value`. Run `uv run pytest lib/tests/streamlit/runtime/state/`.
3. **Backend `st.data_editor`**: Update `lib/streamlit/elements/widgets/data_editor.py` with:
   - Overloads, signature, docstring
   - Call-time validation
   - Signature identity update (`include_index_values`)
   - `_validate_committed_dataframe` and edit-state helpers
   - Commit execution, state clearing, exception handling, baseline return
4. **Agent API & Typing**: Update `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py` and `lib/tests/streamlit/typing/data_editor_types.py`. Run `make python-types` and `uv run pytest lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py lib/tests/streamlit/errors_test.py`.
5. **Backend unit & AppTest tests**: Add comprehensive tests to `lib/tests/streamlit/elements/data_editor_test.py` and run `uv run pytest lib/tests/streamlit/elements/data_editor_test.py`.
6. **Frontend shared hook**: Create `frontend/lib/src/hooks/useSubmittedRunScope.ts` + `useSubmittedRunScope.test.ts`, migrate `ChatInput.tsx`, and update `ScriptRunContext.tsx` JSDoc. Run `yarn test` on `useSubmittedRunScope.test.ts` and `ChatInput.test.tsx`.
7. **Frontend DataFrame**: Update `useWidgetState.ts` and `DataFrame.tsx` for `clearEditingState` and `disableOnEdit`, add unit tests in `useWidgetState.test.ts` and `DataFrame.test.tsx`, and run Vitest + `make frontend-types` + `make frontend-lint` + `make frontend-fast`.
8. **Embedded agent skill**: Add concise `commit_edits` note to `lib/streamlit/.agents/skills/developing-with-streamlit/references/data-display.md`.
9. **Playwright E2E tests**: Write and run Playwright E2E tests (`make run-e2e-test ...`) covering cell edits, row add/delete, reject-by-return (`source_df`), exception preservation + no retry on unrelated rerun + retry on next edit, incompatible schema rejection, fragment rerun, and slow-callback in-flight disabling.
10. **Final verification**: Run `make check` (and `make frontend-knip`) to verify formatting, linting, types, and unit tests across all changed files.

---

## 6. Key Decisions & Trade-Offs

1. **Catching `Exception` inside `data_editor()` + `handle_user_script_exception` after enqueueing `proto`**:
   - *Why*: Letting a callback exception abort `data_editor()` before enqueueing `proto` would remove the editor from the page, making it impossible for the user to see their preserved edits or make another edit to retry, and impossible for `st.data_editor(...)` to return the last committed baseline as required by the spec.
   - *Trade-off*: Downstream script lines continue executing with the baseline dataframe (matching the spec: "the `st.data_editor(...)` call returns the last committed baseline"), while `handle_user_script_exception` still provides full standard exception UI, logging, `client.showErrorDetails` redaction, and `on_script_error` hook support. `RerunException` / `StopException` are `BaseException` subclasses and propagate untouched.
2. **Strict `RangeIndex` preservation with actionable hint**:
   - *Why*: In `st.data_editor`, `RangeIndex` vs non-`RangeIndex` changes `has_range_index`, `hide_index` defaults, `_index` requiredness, and Arrow schema (`__index_level_0__`). Allowing `RangeIndex -> Index` would break `element_id` stability and unexpectedly flip index visibility/requiredness on the next rerun.
   - *Mitigation*: Reject with a clear `StreamlitAPIException` explicitly suggesting `reset_index(drop=True)` when deleting rows from a `RangeIndex` dataframe.
3. **`has_one_shot_effect=True` + `clear_editing_state` boolean instead of a monotonically incrementing counter**:
   - *Why*: Reuses Streamlit's existing `has_one_shot_effect` mechanism (already used by `st.dataframe`'s `selection_state` and every `set_value` widget) with zero per-session counter state. Guarantees a fresh `element` object reference even for back-to-back identical `source_df` reverts.
4. **Extracting `useSubmittedRunScope` vs duplicating in `DataFrame`**:
   - *Why*: Follows `frontend/AGENTS.md` ("Move a helper to a shared module once a second element needs it") and ensures `DataFrame`'s in-flight disabling matches `st.chat_input(submit_mode="disable")` in every edge case (pre-`SCRIPT_STARTED` window, concurrent unrelated runs, fragment scoping, remount preservation).
5. **Defensive `baseline_df.copy()` passed as `source_df`**:
   - *Why*: Protects the baseline dataframe from in-place mutation if a callback mutates `source_df` and then raises an exception. Negligible cost since `commit_edits` only runs on edit-driven reruns.
6. **Dedicated E2E test script (`st_data_editor_commit_edits.py` / `_test.py`)**:
   - *Why*: `st_data_editor_editing.py` already has many editors and snapshot tests; a dedicated script lets us group all `commit_edits` scenarios (including slow-callback timing, exceptions, fragments, and dynamic row add/delete) into aggregated scenario tests without affecting existing snapshot tests or element indices.

---

## 7. Comprehensive Test Strategy

### Python Unit & AppTest Tests (`lib/tests/streamlit/elements/data_editor_test.py` + `session_state_test.py`)
- **Call-time validation**:
  - Missing `key` -> raises `StreamlitMissingRequiredParameterError` (is `StreamlitAPIException`).
  - `on_change=callable`, `on_change="ignore"`, `args=(...)`, `kwargs={...}` -> raises `StreamlitIncompatibleParametersError`.
  - `on_change="rerun"` and `on_change=None` -> allowed.
  - Inside `st.form` -> raises `StreamlitInvalidLayoutContextError`.
  - `pandas.Styler` input -> raises `StreamlitAPIException`.
  - Non-callable `commit_edits` -> raises `StreamlitInvalidParameterTypeError`.
  - `async def` callback (and callable class with `async def __call__`) -> raises `StreamlitAPIException`.
- **Execution & state lifecycle (via `AppTest` & `ScriptRunner`/SessionState)**:
  - Initial render / no pending edits: `commit_edits` is NOT called; returns baseline; `proto.disable_on_edit is True`, `proto.clear_editing_state is False`.
  - Cell edit, row addition (`num_rows="add"` & `"dynamic"`), row deletion (`num_rows="delete"` & `"dynamic"`): `commit_edits` receives `(source_df, edited_df, edits)` where `edits` is read-only `DataEditorState` supporting both attribute and bracket access; `source_df` has original pre-edit rows; `edited_df` has edits applied; mutating `source_df` inside callback before raising does not corrupt returned baseline.
  - Success with modified dataframe (changed values, changed row count, changed index values): `proto.arrow_data` contains committed df, `proto.clear_editing_state is True`, `has_one_shot_effect is True`, `st.session_state[key]` cleared to empty `DataEditorState`, return value matches committed df, `element_id` stays stable on next rerun with persisted committed df.
  - Success returning `source_df` (reject/revert): still clears pending edits, sets `clear_editing_state=True`, and allows the exact same edit to trigger `commit_edits` again on the following run.
  - Non-pandas input types (`list[dict]`, `dict[str, list]`, `np.ndarray`, `set`, `pd.Series`, `pa.Table`, plus `polars` with `@pytest.mark.require_integration`): callback receives & returns `pd.DataFrame`; return value converted back to original type on both success and failure.
  - Callback raises exception: pending edits preserved in `st.session_state[key]`, `proto.clear_editing_state is False`, editor still rendered with baseline data, exception shown in `at.exception`, return value is baseline (not edited_df).
  - Unrelated rerun after preserved failure (e.g., clicking a button): `commit_edits` is NOT called again; edits remain preserved; return value remains baseline; no new exception shown.
  - Subsequent edit after preserved failure: `commit_edits` IS called with updated batch; succeeds and clears edits.
  - `st.rerun()` and `st.stop()` inside `commit_edits`: propagate normally, preserve pending edits, and `st.rerun()` does not infinite-loop.
  - Fragment rerun: `commit_edits` executes and clears state inside `@st.fragment`.
  - `disabled=True`: forged incoming edit state is discarded and does not invoke `commit_edits`.
- **Schema compatibility validation**:
  - Non-DataFrame return (`None`, `dict`, `list`, coroutine object) -> rejected with `StreamlitAPIException`, edits preserved, baseline returned.
  - Column added, removed, renamed, or reordered -> rejected.
  - Index type changed (`RangeIndex` -> `Index`, `Index` -> `DatetimeIndex`, `MultiIndex`), index name changed -> rejected (and `RangeIndex -> Index` error mentions `reset_index(drop=True)`).
  - Arrow field type changed (`int64` -> `float64`, `int64` -> `string`) or nullability changed -> rejected.
  - Parsing `ColumnDataKind` changed -> rejected.
  - Allowed changes: cell values changed, row count increased/decreased (including 0 rows with preserved typed dtypes), custom index values changed -> accepted.
- **SessionState unit tests**:
  - `incoming_value_changed` is `True` on changed incoming widget state and pre-run `session_state` update, `False` on unchanged rerun and after `on_script_finished` / `st.rerun()`.
  - `reset_widget_value` updates both `_new_widget_state` and `_old_state` and discards from `_changed_widget_ids_this_run`.

### Python Typing Tests (`lib/tests/streamlit/typing/data_editor_types.py`)
- Valid `commit_edits` callback with `pd.DataFrame`, `list[...]`, `dict[...]`, `set[...]`, `pd.Series[...]` preserves return type.
- `edits.edited_rows`, `edits["edited_rows"]`, `edits.added_rows`, `edits.deleted_rows` type-check inside callback.
- `commit_edits=None` accepted.
- Invalid callback return type / argument signature rejected by both `mypy` and `ty`.

### Frontend Unit Tests (Vitest + RTL)
- **`useSubmittedRunScope.test.ts`**:
  - Idle initially; enters pending immediately on `markRunSubmitted()` (before `scriptRunState` changes).
  - Ignores `scriptFinished` with stale `scriptRunFinishedSequence` or matching `scriptRunIdAtSubmit`.
  - Re-enables on matching full-script run or matching fragment ID; stays pending when an unrelated fragment finishes; re-enables when a full-script run supersedes a fragment run.
  - Persists pending state across remount when `widgetMgr` is provided; works without `widgetMgr`.
- **`useWidgetState.test.ts`**:
  - `clearEditingState=true` resets `editingState` and `numRows` and writes empty JSON to `widgetMgr` (`fromUser: false`) even when `originalNumRows` is unchanged.
  - Back-to-back `clearEditingState=true` on fresh `element` references clears both times; re-rendering with the same `element` reference does not re-clear subsequent user edits.
  - Cancels pending debounced `syncEditState` when `clearEditingState=true` arrives.
  - Mount with `clearEditingState=true` skips hydrating stale edits from `widgetMgr` and clears `widgetMgr`.
  - `onEditBatchSubmitted` fires when `innerSyncEditState` actually submits a changed state, and does NOT fire on no-op syncs.
- **`DataFrame.test.tsx`**:
  - With `disableOnEdit=true`, submitting an edit immediately sets `aria-disabled="true"` and disables editing capabilities (no cell editing / add / delete) before `scriptRunState` changes, and re-enables once the matching full-script or fragment run finishes.
  - Stays disabled when an unrelated fragment finishes; re-enables on matching fragment or full-script finish.
  - With `disableOnEdit=false`, submitting an edit does NOT disable the editor.

### Playwright E2E Tests (`e2e_playwright/st_data_editor_commit_edits.py` & `_test.py`)
1. **Commit flow (cell edit, add row, delete row, reject-by-return)**:
   - Cell edit persists and updates displayed table & clears `st.session_state[key]`.
   - Dynamic row add & delete deliver accurate `source_df`, `edited_df`, and `edits` (including `source_df.iloc[pos]` for deleted rows), update displayed rows, and clear edit state; subsequent edit on the updated table still works (verifies stable `element_id`).
   - Reject-by-return (`return source_df` with `st.toast`) reverts the displayed cell visually and clears `st.session_state[key]`; repeating the same edit invokes `commit_edits` again.
2. **Failure preservation & recovery**:
   - Callback raises exception -> exception UI shown, edited cell stays visible in grid and in `st.session_state[key]`, return value is baseline.
   - Clicking an unrelated button does NOT re-invoke `commit_edits` (callback invocation counter unchanged) and preserves pending edits.
   - Making a fixing edit re-invokes `commit_edits`, succeeds, clears pending edits, and removes the exception UI.
   - Incompatible schema return raises `StreamlitAPIException`, preserves pending edits, and returns baseline.
3. **Slow callback in-flight disabling (app-level & `@st.fragment`)**:
   - Slow `commit_edits` (`time.sleep(...)`) immediately disables the editor (`aria-disabled="true"`, cell click does not open editor overlay, Add row toolbar button hidden) until the run finishes, then re-enables with committed data and cleared edits.
   - Same inside `@st.fragment`: disables on edit, ignores unrelated fragment/outside state, re-enables when the owning fragment finishes, and clears pending edits.
