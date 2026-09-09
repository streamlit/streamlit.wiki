# Spec verification: `on_change="ignore"` for `st.multiselect`

Spec: `specs/2026-04-14-on-change-modes/product-spec.md`

This PR implements **only `st.multiselect`**, continuing the one-widget-per-PR rollout (slider, text_input, number_input, select_slider, selectbox already shipped). Remaining spec widgets are intentionally out of scope.

## Requirements met for `st.multiselect`

| Spec requirement | Status |
| --- | --- |
| `on_change: WidgetCallback \| Literal["rerun", "ignore"] \| None = "rerun"` | Met |
| `"rerun"` / `None` trigger a rerun | Met (proto `ignore_rerun` false) |
| `"ignore"`: no rerun, UI updates, value buffered until next rerun | Met (frontend `triggerRerun: false`) |
| callable: rerun + callback | Unchanged |
| `bind="query-params"` updates URL immediately on commit | Met (WSM URL sync independent of triggerRerun) |
| `"ignore"` allowed inside `st.form` | Met (callback not passed to policies) |
| Filter/typing is not a commit | Met |
| Docstring updated | Met |

## Divergences

- **Scope:** Spec lists all stateful widgets. This PR follows the established incremental rollout and only adds `st.multiselect`. Do not close #5827.
- **E2E display:** The Playwright app writes `str(ignore_multi)` so assertions can use markdown `[]` / `['beta']` instead of `st.json` list rendering. Product API is unchanged.
