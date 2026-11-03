# `st.selectbox(icon=...)` — spec verification ([#17840](https://github.com/streamlit/streamlit/issues/17840))

Checks the implementation in PR [#17850](https://github.com/streamlit/streamlit/pull/17850) against the
requirements in issue #17840, which serves as the spec.

| Spec requirement | Status | Where |
| --- | --- | --- |
| `icon: str \| None = None` keyword param | Done | `selectbox.py`, all 7 overloads + impl + `_selectbox` |
| Emoji, `:material/...:`, `"spinner"` via `validate_icon_or_emoji` | Done | `selectbox.py` proto fill; unit tests for all three + invalid values |
| Same docstring as the other inputs | Done | Copied from `st.number_input` (the generic version; `st.text_input`'s mentions `type` defaults) |
| Icon at the start of the field, before value/placeholder | Done | `shared/Dropdown/Selectbox.tsx`, `StyledStartEnhancer` overlay |
| Stays visible while filtering, with `accept_new_options=True`, when disabled | Done | Vitest + e2e `test_selectbox_icon_interactions`, themed disabled snapshot |
| Size/spacing/color match text_input / number_input | Done | e2e asserts icon x/width and text start within 1px; alignment snapshot |
| `icon` in widget ID only without `key` | Done | Not in `key_as_main_identity`; unit tests for keyed/unkeyed |

## Divergences

None from the spec.

Additions beyond the spec:
- Clicking the icon opens the dropdown (the overlay ignores pointer events), so the icon isn't a dead zone like the start icon of `st.text_input`.
- `icon` is reported in the agent API description (`icon=selectbox_proto.icon or None`), matching every other widget with an icon.

## Not changed on purpose

- Selectboxes without an icon keep their existing 8px text inset (text_input uses 12px). Only icon-bearing selectboxes match the input geometry; changing the no-icon case would churn every selectbox snapshot.
- No AppTest code change: `at.selectbox[0].icon` already resolves through the proto (test added).
