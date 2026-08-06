# Spec verification: wrap for pills + segmented_control

Scope: only `st.pills` and `st.segmented_control` (user-narrowed from full product spec).

| Requirement | Status | Notes |
|-------------|--------|-------|
| Keyword-only `wrap: bool \| None = None` on both commands | ✅ | Shared ButtonGroup API |
| `None` auto: False in horizontal container, True otherwise | ✅ | Reuses `useResolvedWrap` + FlexContext |
| `True`: options wrap to rows | ✅ | Existing flexWrap wrap |
| `False`: single row + local horizontal scroll | ✅ | nowrap + overflowX auto on toggle group |
| Option min height / single-line labels retained | ✅ | Existing button styles |
| `width=content` natural widths | ✅ | Unchanged |
| `width=stretch` distribute when fit; else min + scroll | ✅ | Existing `flex: 1 1 fit-content` + nowrap overflow |
| Selected option scrolled into view when !wrap | ✅ | scrollIntoView effect |
| Keyboard focus scrolls into view | ✅ | Native browser behavior (not separately e2e-asserted) |
| Selection/callbacks unchanged | ✅ | |
| Changing wrap does not reset state | ✅ | wrap omitted from element ID |
| Overflow local (not page scrollbar) | ✅ | Group constrained to parent width |
| No DOM pruning | ✅ | |
| Proto absent = auto | ✅ | optional bool wrap = 17 |
| Unit + typing + e2e coverage | ✅ | |

## Intentional scope divergences from full product spec
- Not implementing: container, columns, multiselect, buttons, checkbox, toggle (buttons already shipped separately; rest deferred).
