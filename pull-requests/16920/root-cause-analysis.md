# Root cause: Issue #16909

**Issue:** https://github.com/streamlit/streamlit/issues/16909

## Summary

Glide Data Grid's numeric overlay stores each edit back into the cell as a
JavaScript number. A decimal separator typed before any digit has no numeric
`floatValue`, so the controlled editor rerenders without the separator before
the next keystroke arrives.

## Affected components

- **API:** `st.data_editor` with editable `NumberColumn` cells
- **Frontend:** `frontend/lib/src/components/widgets/DataFrame/columns/NumberColumn.ts`
- **Dependency patch:** `frontend/.yarn/patches/@glideapps-glide-data-grid-npm-6.0.4-alpha24-9c1a40557b.patch`

## Root cause

`NumberColumn` creates a Glide `GridCellKind.Number` cell. Because
`useCustomEditors` does not provide an editor for numeric cells, Glide's
built-in `numberCellRenderer` opens `NumberOverlayEditor`.

The overlay controls `react-number-format`'s `NumericFormat` with the cell's
numeric `data`. On each keystroke, `NumericFormat` reports both its raw string
and parsed `floatValue`, but `numberCellRenderer` stores only `floatValue`.
For a lone `.`, `floatValue` is `undefined`; Glide rerenders the controlled
input with an empty value. The following `0` and `7` therefore become the
integer `7`. Paste succeeds because Glide parses the complete `.07` string in
one operation.

## Evidence

- **Code path:** `NumberColumn.getCell` → Glide `numberCellRenderer.provideEditor`
  → Glide `NumberOverlayEditor` → controlled `NumericFormat`
- **Parser behavior:** `NumberColumn.getCell(".1312314")` already has unit
  coverage and returns `0.1312314`.
- **Current-develop reproduction:** Sequential `.`, `0`, `7` keystrokes left
  the input showing `7` and committed `7.0000`.
- **Triage comment accuracy:** Confirmed. The referenced overlay and
  `floatValue` behavior match the installed dependency and the observed
  keystroke sequence.

**Confidence:** High
