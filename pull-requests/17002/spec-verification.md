# Spec verification: `on_change="ignore"` for `st.text_area`

Spec: `specs/2026-04-14-on-change-modes/product-spec.md`

This PR implements **one widget** in the incremental rollout (`st.text_area`). Other remaining widgets are out of scope.

## Requirements vs implementation

| Spec requirement | Met? | Notes |
| --- | --- | --- |
| `on_change: WidgetCallback \| Literal["rerun", "ignore"] \| None = "rerun"` | Yes | Both overloads, implementation, `_text_area` |
| `"rerun"` triggers rerun, no callback | Yes | `ignore_rerun` false; frontend omits `triggerRerun` |
| `None` alias for `"rerun"` | Yes | Same proto/runtime as `"rerun"` |
| `"ignore"` no rerun, no callback | Yes | proto `ignore_rerun=True`; `triggerRerun: false` |
| callable reruns and executes callback | Yes | `validate_on_change_mode` returns the callable |
| Frontend UI updates immediately | Yes | Local `uiValue` still updates on keystroke |
| Value buffered in frontend until next rerun | Yes | WSM stores string with `triggerRerun: false` |
| Python sees previous value until another rerun | Yes | Covered by e2e `Runs:` counter + markdown |
| `bind="query-params"` updates URL immediately on interaction | Yes | On **commit** (blur / Ctrl+Enter), same as text_input. Typing without commit does not update URL (text_area has no live commit). |
| Inside form, ignore has no extra effect | Yes | WSM ignores `triggerRerun` in forms; proto flag still set |
| Trigger widgets excluded | N/A | text_area is stateful |
| Unbound ignore values lost on refresh | Yes | Documented; bound values persist via URL (e2e reload) |

## Divergences

None for this widget. Commit timing is blur / Ctrl+Enter / Cmd+Enter rather than every keystroke, because `st.text_area` has no `live` parameter. That matches `st.text_input` without `live=True`.
