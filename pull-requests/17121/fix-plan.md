# Fix plan: issue #17119

**Root cause:** Unmount of a registered `persist_state=None` keyed widget drops the widget id but does not pin a default under the user key, so `setdefault` / leftover lookup can desync session state from the remounted UI.
**Approach:** When cleanup drops a stale `persist_state=None` keyed widget that has no independent leftover user-key entry, store the element default under the user key.
**Complexity:** Simple
**Breaking changes:** No public API change. While the widget is hidden, `st.session_state[key]` may now be the widget default instead of missing.

## Alternatives considered

### Alternative 1: Ignore leftover / setdefault on remount in `register_widget`
- **Approach:** On remount of persist_state=None, always resolve to the element default and set `value_changed` if needed.
- **Why not chosen:** Same-run `st.session_state[key] = ...` immediately before the widget must still win. `setdefault` after unmount is indistinguishable from that assignment unless the key already exists.

### Alternative 2: Drop the user key on every persist_state=None unmount
- **Approach:** `_drop_widget_value` for stale unbound keyed widgets.
- **Why not chosen:** That would delete pre-registration leftover keys and regress delayed-mount remount after edit/hide (#17093 / #17106).

## Files to modify

### Backend
- `lib/streamlit/runtime/state/session_state.py`
  - Function: `_remove_stale_widgets()`
  - Change: For a stale `persist_state=None` keyed widget whose user key is not already in `_old_state`, write `deserializer(None)` under that user key before dropping the widget id.
  - Function: `register_widget()` comment
  - Change: Document that already-registered persist_state=None remounts reset both sides because cleanup pinned the default.

## Tests to add or update

### Python unit tests
- `lib/tests/streamlit/runtime/state/session_state_test.py`
  - Update unmount tests that asserted the user key is absent from `_old_state`
  - `test_registered_unmount_pins_default_under_user_key` — cleanup stores the default; remount returns default on both the widget result and `session_state[user_key]`
  - Existing leftover test still adopts the pre-registration value
- AppTest covering the QA A/B selectbox sequence: remount run has empty widget value **and** empty `session_state["input2"]`

### E2E tests
- `e2e_playwright/widget_state.py` and `e2e_playwright/widget_state_test.py`
  - Assert printed `st.session_state` as well as the input 2 field on the remount run

## Edge cases

- Pre-registration leftover (`user_key in _old_state`) is not overwritten; delayed first mount and leftover-key remount still adopt it
- `persist_state="session"` / `"page"` still go through `preserved_by_key` and remount the last edit
- Explicit `st.session_state[key] = value` while hidden still lives in `_new_session_state` and wins on the next remount
- Same-run assignment immediately before the widget still sets `value_changed`

## Backward compatibility

No public API change. The #3512 contract is that a remounted `persist_state=None` widget resets both sides in the same run; this makes session state match the UI that already reset.
