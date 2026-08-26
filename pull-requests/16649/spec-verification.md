# Spec verification: `on_change="ignore"` for `st.number_input`

Against [specs/2026-04-14-on-change-modes/product-spec.md](../specs/2026-04-14-on-change-modes/product-spec.md), scoped to `st.number_input` only (incremental widget rollout, same as slider #14828 and text_input #16605).

## Requirements met

| Spec requirement | Status |
| --- | --- |
| `on_change: WidgetCallback \| Literal["rerun", "ignore"] \| None = "rerun"` | Met. `OnChangeMode` + callback; default `"rerun"`. |
| `None` alias for `"rerun"` | Met. `validate_on_change_mode` accepts it; proto flag stays false. |
| `"ignore"`: no rerun, no callback, UI updates | Met. Frontend `triggerRerun: false` on INT/FLOAT commits. |
| Value buffered until next rerun | Met. WidgetStateManager already buffers; e2e covers Apply button. |
| `bind="query-params"` updates URL on interaction/commit | Met. URL updates on Enter/blur/stepper, not while typing. |
| Python still sees previous value until another widget reruns | Met. E2E asserts stale markdown until Apply. |
| Unbound values lost on refresh; bound survive via URL | Met for bound (reload e2e). Unbound not e2e-tested (same as text_input/slider). |
| Callable still reruns + callback | Unchanged. |
| Trigger widgets excluded | N/A (number_input is stateful). |

## Intentional scope (not divergences)

- Other widgets in the spec (`slider`/`text_input` already done; rest later) are unchanged.
- Docs site and bundled agent skills are not updated yet (text_input PR deferred skill docs until all widgets support ignore).
- Number-input commits are Enter, blur, `+/-`, and arrow-key stepper (not each keystroke). Spec says “user interacts”; that is the existing number_input commit model.

## Divergences

None within number_input scope.
