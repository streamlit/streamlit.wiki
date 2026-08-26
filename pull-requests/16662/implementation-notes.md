# Implementation notes: live update mode for `st.text_input`

## Spec / plan divergences

### Protobuf presence on the frontend

The plan gates live mode with `element.liveDelayMs !== undefined`. Generated
protobufjs code sets `TextInput.prototype.liveDelayMs = null` for unset
optional uint32, so **unset is `null`, not `undefined`**. `null !== undefined`
would treat every text input as live-on with delay 0.

The implementation uses `notNullOrUndefined(element.liveDelayMs)` (equivalent
to `!= null`), which treats both `null` and `undefined` as off and keeps `0`
as live-on. Python `HasField("live_delay_ms")` still distinguishes unset vs 0.
No companion `bool live` field was added.

### Same-value commit skip

`tryCommitOutsideForm` skips a commit when the value equals the last committed
value (and clears dirty). This makes `live="0ms"` IME `compositionend` plus a
trailing `input` event a single commit, matching the plan's idempotency note.

### `useOnInputChange.additionalAction`

The shared hook now passes the accepted `newValue` into `additionalAction`
after the `max_chars` gate. Live-commit logic stays in `TextInput`. Callers
with a zero-arg callback (e.g. `TextArea`) remain type-compatible.

### E2E bind / history

Query-param bind + history-length was left as optional; URL replacement is
already covered by existing bind/ignore tests and unit-level `fromUser: true`
commits. Fragment, ignore, validate, form, search-clear, and debounce are
covered in e2e.

### Blur / Enter / search-clear "flush"

Matches the plan: **cancel** the debounce timer, then the existing immediate
commit path (not `flush()`), so there is no double-commit.

### `time_to_seconds` call

The plan used `time_to_seconds(live, coerce_none_to_inf=False)` plus
`assert seconds is not None`. After the `isinstance(live, str)` guard, `str`
never returns `None`, so the implementation calls `time_to_seconds(live)`
(default overload → `float`) to satisfy ruff's no-assert rule.

### Live commit value flash

`useBasicWidgetState` writes the committed string into `currentValue` in an
effect, so the render that clears `dirty` still has the previous widget-manager
value. `useUpdateUiValue` would copy that stale string into the input for a
frame. Debounced live commits make this obvious (flash of the last committed
query); `live="0ms"` is usually only one character behind. `commitEchoPendingRef`
keeps UI sync suppressed until `value` catches up.

### E2E `expect_markdown` vs exact text

`expect_markdown("Live ignore value: staged")` also matches "Revealed live
ignore value: staged". The ignore e2e uses `get_by_text(..., exact=True)`.
