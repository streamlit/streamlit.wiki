# Spec verification: `on_change="ignore"` for `st.camera_input`

Spec: `specs/2026-04-14-on-change-modes/product-spec.md`

This PR implements **only** `st.camera_input`. Remaining widgets (audio_input, data_editor, feedback) are out of scope, matching the one-widget-per-PR rollout.

## Requirements vs implementation

| Spec requirement | Status |
| --- | --- |
| `on_change: WidgetCallback \| Literal["rerun", "ignore"] \| None = "rerun"` | Met |
| `"ignore"` updates UI, no rerun, value on next rerun | Met (frontend `triggerRerun: false`; E2E) |
| `"rerun"` / `None` / callable unchanged | Met |
| Photo/file upload still immediate; only rerun deferred | Met (same as file_uploader) |
| Inside a form, ignore has no extra effect | Met (WSM ignores `triggerRerun` in forms; unit + frontend tests) |
| Unbound ignored values lost on refresh | Met (no bind on camera_input) |
| Query-param bind updates URL immediately | N/A — camera_input has no `bind` |
| Docstring for affected widget | Met |

## Divergences

None for camera_input. Bind-related spec language does not apply because this widget does not support `bind="query-params"`.
