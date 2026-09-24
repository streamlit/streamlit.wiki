# Fix plan: issue #17093

**Root cause:** `register_widget` does not set `value_changed` for `persist_state=None` when a previous-run user key already holds a non-default value.
**Approach:** Treat `user_key in _old_state` as a remount/`value_changed` signal for keyed widgets regardless of `persist_state`, while still restoring persist_state remounts from widget-id old state.
**Complexity:** Simple
**Breaking changes:** No

## Alternatives considered

### Alternative 1: Frontend always initializes from the proto value
- **Approach:** Change widget React components to prefer a backend-provided current value over `element.default` even when `set_value` is false.
- **Why not chosen:** Cross-cutting frontend change for every widget; `set_value` is the existing, targeted signal. Backend already knows the resolved value.

### Alternative 2: Preserve widget ids for persist_state=None
- **Approach:** Make default unmount keep the widget value, matching persist_state.
- **Why not chosen:** Changes the documented unmount reset (#3512 / existing e2e). The task requires leaving that default alone. The stored `setdefault` value is user state, not widget state.

## Files to modify

### Backend
- `lib/streamlit/runtime/state/session_state.py`
  - Function: `register_widget()`
  - Change: Drop the `persist_state is not None` requirement when the user key is already in `_old_state`. Keep the persist_state-only branch for values stored under the widget id. Do not set `value_changed` when the frontend already sent a value this run (`widget_id in _new_widget_state`) or when the resolved value is the widget default.

### Frontend (if applicable)
- None. Existing `set_value` handling is sufficient.

### Proto (if applicable)
- None.

## Tests to add or update

### Python unit tests
- `lib/tests/streamlit/runtime/state/session_state_test.py`
  - Update `test_value_changed_false_for_non_persisted_remount` — a user key in `_old_state` must now set `value_changed=True` (this is #17093, not expected unmount)
  - `test_value_changed_true_when_prior_run_user_key_exists` — reporter pattern: previous-run user key, persist_state=None, first register
  - `test_value_changed_false_after_non_persisted_unmount` — register, set via widget state, compact, remove stale, remount → default and `value_changed=False`
  - Existing persist_state `"page"` / `"session"` and same-run assignment tests must keep passing

### Frontend tests (if applicable)
- None

### E2E tests (if applicable)
- Existing app/test files: `e2e_playwright/widget_state.py` and `e2e_playwright/widget_state_test.py`
  - Reporter snippet (#17093): toggle-gated `number_input`; assert the rendered input value and that a follow-up rerun does not clobber it
  - #9082 variant: selectbox-gated `text_input`s after `setdefault`; assert the revealed widget UI shows the stored string
- New app/test pair justification: n/a — `widget_state` already covers widget redisplay vs session state

## Edge cases

- Same-run `st.session_state[key] = value` immediately before the widget: still `is_new_state_value` → `value_changed=True`
- persist_state `"page"` / `"session"` remounts: still restored via user key and/or widget id in old state
- persist_state=None unmount of a widget that was actually registered: compact stores under widget id; cleanup drops it; no independent user key → both sides reset
- Frontend already submitted a value this run: `widget_id in _new_widget_state` → do not override
- Resolved value equals widget default: do not set `value_changed`
- Do not expand into identity-by-key (#12880)

## Backward compatibility

Public API is unchanged. Frontend/backend mismatch for delayed first mount of a keyed widget with a prior user-key value is corrected. Default unmount reset for `persist_state=None` is unchanged because cleanup still drops widget ids only.
