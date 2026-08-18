# Spec verification — `st.columns(resizable=True)`

Spec: `work-tmp/resizable-columns-product-spec.md` (from PR #14687)

## Requirement coverage

| Spec requirement | Status | Where |
|---|---|---|
| `resizable: bool = False`, keyword-only on `st.columns` | Met | `lib/streamlit/elements/layouts.py` |
| Drag the border between adjacent columns; client-side, no rerun | Met | `ColumnResizeHandle.tsx`, no `BackMsg` involved |
| Hover indicator fades in over 150 ms | Met | `StyledColumnResizeHandle` |
| Cursor changes to `col-resize` | Met | `StyledColumnResizeHandle` + body cursor during drag |
| Drag adjusts only the two adjacent columns; pair total preserved | Met | `resizeColumnFractions`; asserted in E2E |
| Double-click resets to `spec` proportions | **Diverges — see D3** | `onDoubleClick` → `resetColumns` |
| Minimum column width 64 px | Met | `MIN_COLUMN_WIDTH_PX`; verified 63.9–64.05 px at every gap size |
| Keyboard: Arrow Left/Right in 10 px steps | Met | `ARROW_KEY_DIRECTIONS` |
| `role="separator"`, `aria-orientation="vertical"` | Met | `ColumnResizeHandle.tsx` |
| `aria-valuenow` / `aria-valuemin` / `aria-valuemax` | Met | left column's share of the pair, 0–100 |
| Visible focus indicator (WCAG 2.1) | Met | `:focus-visible` → `theme.shadows.focusRing` |
| Handles hidden while columns are stacked | **Refined — see D1** | `ResizableColumnsProvider` |
| Widths persist within a session | Met | provider state |
| Widths reset on page refresh | Met | component remount |
| Widths reset when the column config changes | Met | reset key derived from the weights |
| Widths reset on stack/unstack | **Diverges — see D2** | |
| Single column → no handle | Met | last column never gets a handle |
| Nested columns keep independent state | Met | node-identity index map |
| `gap=None` → handle sits at the boundary | Met | `right: calc((0px + 8px) / -2)` |
| Touch devices | Met | pointer events + `setPointerCapture` + `touch-action: none` |
| Rapid dragging is throttled | Met | one update per animation frame |

## Divergences

### D1 — "Hidden on narrow viewports" is implemented as "hidden while stacked"

The spec predates the `wrap` parameter. `wrap=False` columns never stack — they shrink and the row
scrolls horizontally — so they stay resizable at any viewport width. Handles are hidden only when
`wrap=True` and the viewport is at or below `theme.breakpoints.columns`, which is exactly when the
columns are actually stacked and there is no vertical boundary to drag.

### D2 — Widths are preserved across a stack/unstack round trip

The spec resets widths when the viewport crosses the stacking breakpoint. That requirement existed
because the original design stored absolute pixel widths, which go stale. This implementation
stores fractions of the row, so there is nothing to invalidate. The spec PR's own review flagged the
reset as user-hostile ("a user who briefly resizes their browser past the 640px threshold and back
would lose all width customizations"), so widths now survive the round trip. Config changes and page
refreshes still reset.

### D3 — Resetting restores the whole row, not just the adjacent pair

The spec says double-clicking a handle "resets the adjacent columns to their original `spec`
proportions". Resetting drops the dragged fractions entirely, so every column in the row returns to
its `spec` proportion. The two behave identically until a user has dragged more than one boundary,
and at that point "put this row back the way it was" is the more useful reading of the gesture than
un-dragging one boundary while leaving the others moved.

## Addition beyond the spec

`Enter` on a focused handle resets the columns, mirroring double-click. Without it, reset-to-original
is mouse-only and the feature is not keyboard-complete.

## Known limitations (documented, not fixed)

- With `wrap=False`, resizing has no effect once the columns have shrunk to their `min-width` floor
  and the column group has started scrolling. Every column is already at its minimum, so there is no
  width to redistribute. Documented in the docstring.
- With `vertical_alignment="center"` or `"bottom"`, a column is sized to its content rather than
  stretched, so its handle spans only that column's height instead of the row's. Fixing this would
  mean positioning handles against the row instead of the column, which reintroduces the brittle
  cumulative-offset math the design deliberately avoids.
- Dragged widths are lost if a rerun moves the column group to a different position in the element
  tree (for example, when an element is added above it), because the row remounts. Documented in the
  docstring.
- Handles render but cannot move when the row is too narrow to fit two 64 px columns.
