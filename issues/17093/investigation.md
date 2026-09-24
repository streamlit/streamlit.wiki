# gh-17093: session-state default vs keyed widget mismatch

## Summary

A default stored in `st.session_state` on a run where the keyed widget is not
rendered is returned correctly by the backend on a later run, but the frontend
mounts at the widget's element default. A follow-up rerun then writes that
frontend default back into session state.

## Finding

**Bug confirmed** on Streamlit **1.64.0** (Playwright against a released wheel).
The reporter's snippet reproduces as described.

| Step | Frontend `number_input` | Backend return / `session_state.foo` |
| ---- | ----------------------- | ------------------------------------ |
| Toggle Show on | `0.00` | `100.0` |
| Press `r` to rerun | `0.00` | `0.0` (default lost) |

## Reproduction

- **Version:** 1.64.0 released wheel (`/tmp/st-1.64.0`)
- **App:** `repro_gh_17093.py` (reporter snippet, plus a session-state readout)
- **Method:** Playwright: load page → click Show → screenshot → click header and
  press `r` → screenshot
- **Observed:** After Show, the input is `0.00` while markdown prints
  `You entered: 100.0` and `session_state.foo: 100.0`. After rerun both sides
  show `0.0`.

The same `register_widget` gate (`persist_state is not None`) is still present
on `chore/reproduce-issue-command`, so this is not limited to an old release.

## Root Cause

`SessionState.register_widget` resolves the return value from the existing user
key (`foo` → `100.0`) but only sets `value_changed=True` (which makes
`number_input` set `NumberInputProto.set_value`) when:

- the key was written **this run** (`is_new_state_value`), or
- a query-param bound value was restored, or
- a **`persist_state` widget** is remounting with a non-default value carried
  from old state (`restored_persisted_value`), or
- a page-scoped persisted value was dropped.

`setdefault("foo", 100.0)` on run 1 writes `foo` into session state while the
widget is not registered. On run 2 (toggle on) the key is already in old state,
so `is_new_state_value("foo")` is false and `persist_state is None`, so
`value_changed` stays false. The proto therefore omits `set_value`. The
frontend `NumberInput` initializes from `element.default` (`0` when
`value="min"` and no `min_value`), while the Python return is `100.0`.

The next BackMsg then submits the frontend's `0.00`, compacting over the stored
default.

This is the `persist_state=None` cousin of [#15660](https://github.com/streamlit/streamlit/issues/15660),
which added the remount `value_changed` signal only for `persist_state` widgets.
That is why `persist_state="page"` works as a workaround.

**Fix direction:** When a keyed `persist_state=None` widget first registers and
resolves to a non-default value already in old state (user key or widget id)
that did not come from the frontend this run, set `value_changed=True` — the
same signal `restored_persisted_value` already sends for persisted widgets.

## Classification

- **Type:** Bug
- **Status:** Confirmed on 1.64.0
- **Areas:** backend, `SessionState.register_widget`; frontend then mounts at
  the widget default because `set_value` is unset
- **Priority:** P2 — Session-state init at the top of a script plus a later
  conditional keyed widget is a common pattern; the broken behavior is a
  visible frontend/backend split and a silent value clobber. A workaround
  exists (`persist_state`, or set the key on the same run the widget first
  renders), so this is not P1.
- **Fix complexity:** Small — extend the remount/`value_changed` path in
  `register_widget` beyond `persist_state is not None`, with tests that assert
  the rendered widget UI value (not only the Python return) after hide → show.
