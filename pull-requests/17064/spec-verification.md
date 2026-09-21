# Spec verification: `on_change="ignore"` for `st.date_input`

Spec: `specs/2026-04-14-on-change-modes/product-spec.md`

This PR implements the spec for **`st.date_input` only** (one-widget-per-PR rollout).

| Requirement | Status |
|---|---|
| `on_change="rerun"` (default) triggers a rerun | Met — `ignore_rerun` stays false |
| `on_change=None` aliases `"rerun"` | Met — `validate_on_change_mode` returns None |
| `on_change="ignore"` suppresses rerun, UI still updates | Met — proto `ignore_rerun` + frontend `triggerRerun: false` |
| Callable still reruns and runs the callback | Met — unchanged |
| Python sees previous value until another rerun | Met — e2e `test_date_input_on_change_ignore` |
| `bind="query-params"` updates URL on commit | Met — e2e + WSM `maybeSyncValueToUrl` |
| Unbound ignore commits live in browser memory | Met — existing WSM buffering |
| Inside `st.form`, ignore has no extra effect | Met — WSM ignores `triggerRerun` in forms; Python allows ignore in forms |
| Default change `None` → `"rerun"` is type-only | Met — no runtime change |

## Divergences

- Remaining spec widgets (`time_input`, `datetime_input`, `file_uploader`, `color_picker`, `camera_input`, `audio_input`, `data_editor`, `feedback`) are follow-ups. Do not close #5827.
