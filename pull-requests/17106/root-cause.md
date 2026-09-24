# Root cause: issue #17093

**Title:** BUG: wrong value returned by backend vs frontend, when a widget is rendered after a previous page run set a default value in session state
**Date:** 2026-09-24
**Issue:** https://github.com/streamlit/streamlit/issues/17093

## Summary

`SessionState.register_widget` resolves a previous-run user-key value (from `setdefault` / assignment while the widget was unregistered) on the Python side, but only sets `value_changed=True` for same-run writes or `persist_state` remounts. The frontend therefore mounts at the widget default, and the next rerun overwrites the stored value.

## Affected components

- **API:** `st.number_input` (and any keyed widget) in `lib/streamlit/elements/widgets/`
- **Runtime:** `lib/streamlit/runtime/state/session_state.py` (`SessionState.register_widget`)
- **Frontend:** mounts from `element.default` when proto `set_value` is unset (e.g. `frontend/lib/src/components/widgets/NumberInput/`)
- **Proto:** `set_value` on widget protos (e.g. `NumberInputProto`)

## Root cause

On run 1 the script stores `st.session_state.setdefault("foo", 100.0)` while the keyed widget is hidden. Cleanup only deletes widget element IDs, so `"foo"` remains ordinary user state in `_old_state`.

On run 2 (toggle on) `register_widget` looks up `"foo"` via `_getitem` and returns `100.0`. `widget_value_changed` is True only when:

- `is_new_state_value(user_key)` (same-run assignment), or
- `restored_bound_value`, or
- `restored_persisted_value` (requires `metadata.persist_state is not None`), or
- `dropped_page_scoped_value` / `disabled_value_discarded`

For `persist_state=None`, the previous-run user key is not a same-run write, so `value_changed` stays False. `st.number_input` therefore omits `NumberInputProto.set_value`. The frontend initializes from `element.default` (`0` when `value="min"` and no `min_value`). The next BackMsg submits `0.00` and compacting overwrites session state.

This is the `persist_state=None` cousin of #15660, which added the remount `value_changed` signal only for persisted widgets. That is why `persist_state="page"` works as a workaround.

Expected unmount for a widget that *was* registered then hidden (`persist_state=None`) is different: compact stores the value under the widget id, cleanup drops that id, and no independent user-key entry remains, so both sides reset to the widget default.

## Evidence

- **Code path:** `st.number_input` → `register_widget` (`session_state.py`) → `widget_state.value_changed` → `number_input_proto.set_value` → frontend `NumberInput` default
- **Git history:** remount `value_changed` for persist_state was added in PR #15660; the `persist_state is not None` gate left this path uncovered
- **Triage comment accuracy:** Confirmed — matches `register_widget` and the 1.64.0 Playwright repro
- **Related:** #9082 is the same `setdefault` + conditional-widget pattern

## Confidence

**Level:** High
**What would increase confidence:** Re-running the isolated repro against the worktree after the fix (Phase 6)
