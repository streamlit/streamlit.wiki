---
author: lukasmasuch
created: 2026-05-13
---

# Dynamic Data Updates for `st.data_editor`

## Status

Phase 1 shipped in [#15884](https://github.com/streamlit/streamlit/pull/15884).

For keyed editors with `num_rows="fixed"`, the backend now derives widget identity from an
editing-relevant schema signature instead of full Arrow data. Cell-value changes therefore keep
the same widget identity, while changes such as row count, schema, meaningful index values, or
disabled columns reset incompatible edit state. The frontend also reconciles stored cell edits
when the user returns to the source value or a new source value catches up to the edit.

Unkeyed editors and keyed editors with row-changing modes retain their previous full-data identity.
The remaining implementation work is the `apply_edits` phase described below. The user-facing
contract is defined in the companion
[product spec](../2026-05-13-data-editor-apply-edits/product-spec.md).

## Remaining problem

Edit state is positional:

```python
{
    "edited_rows": {3: {"amount": 12}},
    "added_rows": [{"amount": 5}],
    "deleted_rows": [7],
}
```

Stable identity alone cannot tell whether source row additions or deletions are independent
changes or the app writing pending operations back to its data source. Keeping state risks
double-applying row operations; resetting state can drop the user's next interaction.

Phase 2 introduces an explicit commit boundary. The app receives the source, the edited dataframe,
and the normalized delta; it persists or rejects the edits and returns the authoritative source.

## Current architecture constraints

1. The frontend and backend apply edits by row position, not logical row identity.
2. `register_widget` exposes a deserialized copy; mutating it does not clear backend session state.
3. Clearing backend state does not clear the frontend `EditingState` or `WidgetStateManager`.
4. The dataframe proto is currently serialized before there is an application-controlled commit
   step.
5. Existing behavior and return-type conversion must remain unchanged without `apply_edits`.

## Phase 2 design: `apply_edits`

### API and validation

Add the optional callback described in the product spec:

```python
def apply_edits(
    source_df: pd.DataFrame,
    edited_df: pd.DataFrame,
    edits: DataEditorEditState,
) -> pd.DataFrame:
    ...
```

Require a user `key`. Reject `apply_edits` together with `on_change`, inside a form, or with
`pandas.Styler` in the initial release.

The callback receives copies of the normalized source, fully edited dataframe, and normalized edit
state. Its return value must be a pandas dataframe. Before rendering, rerun the normal dataframe
preparation and verify that the result preserves the editor's column order, index structure, Arrow
field types/nullability, and parsing data kinds. Row count, index values, and cell values may
change.

`DataEditorValidationError` is the only callback exception handled inline. It preserves the
pending edit state, displays its message at the editor, and makes `st.data_editor` return
`edited_df`. Script-control exceptions and all unexpected exceptions propagate normally.

### Stable identity for callback-driven editors

Extend the phase-1 identity path to every keyed editor that provides `apply_edits`:

```python
use_signature_identity = key is not None and (
    num_rows == "fixed" or apply_edits is not None
)

if use_signature_identity:
    data_signature = _compute_data_editor_signature(
        ...,
        include_row_count=apply_edits is None,
        include_index_values=apply_edits is None,
    )
    key_as_main_identity = {"data_signature", "num_rows"}
else:
    key_as_main_identity = False
```

The existing phase-1 path continues to include row count and meaningful index values as safety
signals. When `apply_edits` is present, exclude both because a successful callback may commit row
operations or return a refreshed meaningful index. `num_rows` itself remains part of identity so
changing the editing mode still resets the widget.

This intentionally does not make independently changing data safe while edits are pending. The app
must keep `data` at the last committed baseline and handle source-version conflicts in the
callback. Row-identity-aware reconciliation remains future work.

### Callback pipeline

Refactor `_data_editor` so callback handling occurs before the dataframe proto is marshalled:

1. Normalize the source dataframe and derive its schema and identity signature.
2. Register the widget and deserialize the pending edit state.
3. If `apply_edits` is set and edits are pending:
   - apply the edit state to a source copy;
   - invoke the callback with defensive copies;
   - validate and normalize the returned dataframe;
   - use that result as the dataframe rendered and returned in the current run; and
   - clear frontend and backend edit state.
4. If `DataEditorValidationError` is raised, render the original source with the preserved edit
   overlay and return the edited dataframe.
5. If `apply_edits` is absent, retain the existing edit-application path.
6. Serialize the final dataframe and enqueue the element.

The callback result is not automatically persisted beyond the current render. This is deliberate:
the app owns its session-state, cache, or database baseline.

### Frontend and backend state clear

Add two optional fields after the existing `Dataframe` fields:

```protobuf
optional string editing_state = 14;
optional string editing_state_nonce = 15;
```

For the initial release:

- An absent `editing_state` leaves frontend state unchanged.
- `editing_state = ""` clears all pending edits.
- A new nonce makes each clear signal one-shot, including consecutive commits with the same empty
  value.
- A non-empty serialized state may be reserved for future backend-driven replacement.

After a successful callback, the backend must:

1. set `editing_state = ""` and a fresh nonce;
2. reset the widget-backed session-state value to the deserializer's empty edit state; and
3. enqueue the delta with `has_one_shot_effect=True`.

When the frontend receives a nonce it has not applied, it replaces its local `EditingState`, then
syncs the cleared value to `WidgetStateManager` with `fromUi: false`. It must record the nonce so a
React rerender cannot clear a subsequent user edit.

Both resets are required: the proto signal controls the visible overlay, while the session-state
reset controls `st.session_state[key]` and the next rerun.

### State transitions

| Input state | Callback outcome | Rendered data | Edit state |
|-------------|------------------|---------------|------------|
| No edits | Not called | `data` | Unchanged |
| Pending edits | Returns compatible dataframe | Callback result | Cleared in frontend and backend |
| Pending edits | Returns original source | Original source | Cleared (explicit revert) |
| Pending edits | Raises `DataEditorValidationError` | Source plus edit overlay | Preserved |
| Pending edits | Raises another exception | Normal exception path | Preserved |

For non-pandas input, convert the success result or validation-error `edited_df` back to the
original input format before returning from `st.data_editor`.

### Feature compatibility

| Feature | Initial behavior |
|---------|------------------|
| All `num_rows` modes | Supported when `key` and `apply_edits` are provided |
| `on_change` | Reject the combination |
| Forms | Reject until submit/callback ordering is designed |
| Fragments | Supported; clear signals must work on fragment reruns |
| `column_config` | Reapply during callback-result validation and rendering |
| `disabled` | No edits means the callback is not invoked |
| `pandas.Styler` | Reject |
| Async callbacks | Not supported |

## Implementation plan

1. **Backend API**
   - Add the parameter overloads, callback type, normalized edit-state type, and
     `DataEditorValidationError`.
   - Add fail-fast validation for `key`, `on_change`, forms, and `pandas.Styler`.
   - Extend `_compute_data_editor_signature` with `include_index_values`.

2. **Commit pipeline**
   - Separate source preparation/registration from final proto marshalling.
   - Invoke and validate the callback only when edits are pending.
   - Preserve the existing path when the parameter is absent.

3. **State synchronization**
   - Add and generate the proto fields.
   - Implement one-shot frontend state replacement.
   - Reset the widget-backed backend state after success.

4. **Documentation and metrics**
   - Document the baseline-persistence requirement, positional semantics, validation exception,
     and unsupported combinations.
   - Track `apply_edits` usage.

## Testing strategy

Phase-1 identity and reconciliation coverage shipped with
[#15884](https://github.com/streamlit/streamlit/pull/15884). Phase 2 needs:

### Backend unit and integration tests

- Callback runs only when edits are present and receives independent source, edited, and delta
  copies.
- Success uses the callback result and empties `st.session_state[key]`.
- `DataEditorValidationError` preserves state and returns the edited data.
- Other exceptions and `st.rerun()`/`st.stop()` propagate.
- Non-dataframe and editing-incompatible callback results fail helpfully.
- Success and validation results preserve the original input return type.
- Identity remains stable after callback-driven value, row-count, and meaningful-index changes.
- Behavior without `apply_edits` is unchanged.
- Unsupported parameter combinations fail early.

### Frontend unit tests

- A new empty-state nonce clears `EditingState` and syncs widget state without causing a rerun.
- The same nonce is applied only once.
- Two different nonces clear two consecutive commits.
- An old clear signal cannot erase an edit made after it was applied.

### E2E tests

- Database-style cell edit, add, and delete commits render refreshed data without an extra rerun.
- The first edit after a successful commit is retained for every `num_rows` mode.
- Validation failure preserves invalid input; correcting it succeeds and clears state.
- Returning the source reverts pending edits.
- Fragment reruns commit and clear state correctly.

## Backward compatibility

`apply_edits` is optional. Without it:

- keyed fixed-row editors keep the phase-1 behavior;
- unkeyed and non-fixed editors keep their current full-data identity; and
- the existing return and `on_change` behavior is unchanged.

With `apply_edits`, keyed non-fixed editors opt into signature identity and explicit commit
semantics. This is new behavior behind the new parameter.

## Deferred work

- Row-identity or source-version metadata for independent external changes
- Automatic detection that the returned dataframe was written back to `data`
- Partial success and per-row validation UI
- Schema-changing commits
- Forms, `pandas.Styler`, and async callback support

## Open implementation decisions

1. Confirm the final callback name and argument shape during API review.
2. Choose the public annotation path, if any, for `DataEditorEditState`.
3. Confirm UUID strings versus a monotonic value for `editing_state_nonce`; the only required
   property is a distinct value for each backend state-control signal.
