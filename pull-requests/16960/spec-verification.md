# Spec verification: `on_change="ignore"` for checkbox / toggle

Spec: `specs/2026-04-14-on-change-modes/product-spec.md`

This PR covers only `st.checkbox` and `st.toggle`. Other listed widgets remain follow-up work.

| Spec requirement | Status |
| --- | --- |
| `on_change` type is `WidgetCallback \| Literal["rerun", "ignore"] \| None` | Met. Uses existing `OnChangeMode`. |
| Default `"rerun"`; `None` remains an alias | Met. |
| `"ignore"`: no rerun, no callback, UI updates, value buffered in frontend | Met via proto `ignore_rerun` + `triggerRerun: false`. |
| Python sees previous value until a later rerun | Covered by E2E. |
| Next rerun (e.g. Apply button) sends buffered value | Covered by E2E. |
| `bind="query-params"`: URL updates immediately; Python still stale | Covered by E2E. |
| Unbound ignore values lost on refresh; bound values survive via URL | Covered by E2E reload with bind. |
| Inside `st.form`, ignore is accepted and is a no-op vs form batching | Python unit + frontend unit. |
| Trigger widgets excluded | N/A (checkbox/toggle are stateful). |
| `ignore_rerun` not part of element identity | Not passed to `compute_and_register_element_id`. |

No spec divergences. Interaction wording uses "clicks the checkbox/toggle" instead of radio's option/arrow-key phrasing.
