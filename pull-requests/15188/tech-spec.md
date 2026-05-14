---
author: lukasmasuch
created: 2026-05-14
---

# Grid Layout Technical Design

## Summary

Implement `st.grid` as a new block type rendered with native CSS Grid. The backend validates
the public API and sends grid layout metadata in `Block.proto`; the frontend renders direct
children as grid items and uses CSS to compute responsive column counts from the actual
container width.

The MVP intentionally avoids a third-party dashboard layout dependency and avoids Python-side
browser-width state.

## Problem

`st.columns` is implemented as a horizontal flex container plus child column blocks. That model
works for a known row, but repeated dashboard cards require a single parent layout that can
reflow all items together. Repeating `st.columns` creates independent rows, so the frontend
cannot collapse a 4-column card wall into a coherent 3-column or 2-column grid.

`st.container(horizontal=True)` wraps flex items, but it does not create equal grid tracks,
cap the number of columns, or provide cell/card height behavior. `st.grid` needs a distinct
frontend layout block.

## Technical Feasibility Analysis

The proposed API is technically feasible as a native Streamlit block. The implementation can
reuse the same high-level pattern as `st.container` and `st.columns`: the backend creates a
block delta, the protobuf carries layout metadata, and the frontend renders child nodes with
layout-specific CSS. No new frontend dependency and no Python-side browser-width state are
needed for the core auto-placement behavior.

The main feasibility distinction is between the core auto-placement grid, the included
cursor-based span helper, and later explicit-placement APIs. The core grid can be implemented
with CSS Grid and existing block child rendering. Equal-height rows and cursor spans are
feasible with CSS Grid, but they should get browser coverage because row sizing and dense
packing can be counterintuitive.

| API area | Feasibility | Notes |
| --- | --- | --- |
| `st.grid(...) -> GridContainer` | High | Mirrors existing `LayoutsMixin.container` and `st.columns` block creation, but returns a thin `GridContainer` subclass so `span(...)` can be typed and discoverable. |
| Direct children as grid cells | High | The frontend already collects direct block children in render order via `RenderNodeVisitor.collectReactElements`. A grid renderer can wrap each direct child in a `StyledGridCell` before rendering it. |
| `columns="auto"` | High | Maps cleanly to CSS Grid `repeat(auto-fit, minmax(..., 1fr))` using the actual container width. |
| `columns=N` with `min_column_width` | High, needs browser tests | CSS can cap the grid at `N` columns while wrapping earlier by using an `auto-fit` template whose minimum track size is the max of `min_column_width` and the computed `N`-column track width. The exact `calc()` expression should be covered by frontend unit tests and Playwright screenshots. |
| `columns=N`, `min_column_width=None` | High | Maps to `repeat(N, minmax(0, 1fr))`, matching a fixed equal-track grid. This may create very narrow cells on small screens, but that is the meaning of disabling the min-width rule. |
| Tuple `gap` | High | Backend can parse one existing gap value or `(row_gap, column_gap)` into two `GapConfig` fields. Frontend can reuse the existing gap-to-theme-size mapping. |
| `vertical_alignment` | High | Cell wrappers can use `display: flex; flex-direction: column` and map top/center/bottom to `justify-content`. |
| `border=True` | High | Applying border/padding on the cell wrapper is more reliable than trying to style arbitrary child element wrappers. |
| `cell_height="content"` | High | CSS Grid row auto-sizing already makes each row as tall as its tallest item; stretched cell wrappers can make borders align within that row. |
| `cell_height=<int>` | Medium-high | Fixed implicit row height is straightforward with `grid-auto-rows`, but charts, dataframes, and nested scroll containers need visual testing to make overflow behavior acceptable. |
| `cell_height="equal"` | Medium | Prototype testing indicates `grid-auto-rows: 1fr` works for the intended equal-row mode, but it still needs explicit browser and visual regression coverage. |
| `width` | High | Reuses existing `width_config` and `StyledLayoutWrapper` behavior. |
| `key` extension | High | Same mechanism as keyed containers; not required for stable block identity or MVP layout. |
| `grid.cell()` extension | High | A semantic alias for `grid.container()` on the returned `GridContainer`. |
| Cursor spans | Medium-high | CSS Grid supports `grid-column: span N` and `grid-row: span N`; large spans on narrow grids and dense packing need documentation and tests. |
| Slice-addressed cells | Medium | Feasible on top of the same grid block, but requires explicit placement metadata, overlap validation, and clear rules for mixing with auto-placement. |

### Current Code Fit

- Backend layout APIs already live in `lib/streamlit/elements/layouts.py`, where `container`
  and `columns` validate parameters and call `_block(...)`.
- `Block.proto` has room for a new `grid_container` oneof field. The current next field ID is
  17, so adding `GridContainer grid_container = 17` is straightforward.
- Frontend block rendering is centralized in
  `frontend/lib/src/components/core/Block/Block.tsx`. A `GridContainer` branch can follow the
  `FlexBoxContainer` shape while using a grid-specific styled wrapper.
- Direct element children already render inside `ElementContainer` wrappers, and direct block
  children already render through `BlockNodeRenderer`. Wrapping the collected React children in
  grid cell wrappers gives consistent border, padding, height, and alignment behavior across
  both cases.
- The grid renderer should provide a vertical `FlexContextProvider` around its children. This
  preserves the current default width/stretch behavior for elements inside each grid cell and
  avoids treating the grid like a horizontal flex container.
- Existing `width_config` and `height_config` handling can be reused for the grid block itself;
  `cell_height` should remain separate because it controls individual grid cells, not the
  outer grid container.

### Implementation Learnings

These are the main codebase-specific learnings that should guide implementation:

- Implement grid as a new frontend `Block` rendered with CSS Grid, not as repeated
  `st.columns` calls or a Python-side cell generator. Repeated columns can mimic rows, but
  cannot reflow all items together across responsive breakpoints and preserves the
  independent-row and empty-cell problems this API is intended to solve.
- Treat row-equal card chrome as different from true equal height across all rows. CSS Grid
  naturally stretches cell wrappers within a row so borders and backgrounds align, but
  `cell_height="equal"` across an auto-sized multi-row grid may require browser validation or
  measured frontend implementation.
- Wrap collected direct children in grid-cell wrappers rather than styling arbitrary child
  wrappers directly. Direct element children and direct block children have different existing
  wrapper shapes, so a dedicated `StyledGridCell` is the cleanest place to apply border,
  padding, fixed height, overflow, and vertical alignment consistently.
- Provide a vertical `FlexContextProvider` from the grid renderer. Grid cells are not a
  horizontal flex layout; child elements should keep the same default stretch behavior they
  have in normal vertical containers. This is especially important for widgets and charts that
  read layout context through `useLayoutStyles`.

#### Prototype Implementation Learnings

The following learnings emerged from the prototype implementation:

**Return type and typing:**
- Return `GridContainer` (extends `DeltaGenerator`) instead of plain `DeltaGenerator`.
- Override `__enter__` to return `Self` for proper context manager typing.
- This enables the `span()` method with correct IDE autocomplete and type checking.

**CSS Grid formula for responsive columns:**
- Auto mode: `repeat(auto-fit, minmax(min(100%, ${minColumnWidthPx}px), 1fr))`
- Fixed columns with min-width: `repeat(auto-fit, minmax(min(100%, max(${minColumnWidthPx}px, calc((100% - ${maxColumns - 1} * ${columnGapPx}) / ${maxColumns}))), 1fr))`
- The `min(100%, ...)` wrapper is critical for allowing single-column collapse on narrow screens.
- Without this wrapper, fixed-column grids overflow instead of collapsing.

**Dense packing mode:**
- `dense=True` should be the default, mapping to `grid-auto-flow: dense`.
- This automatically fills gaps left by spanning cells, providing better visual layouts.
- Users who need strict DOM order can set `dense=False`.

**Vertical alignment with safe keywords:**
- Use CSS `safe center` and `safe flex-end` instead of plain `center`/`flex-end`.
- Safe alignment falls back to `flex-start` when content is larger than the container.
- This prevents content from overflowing the top of cells with center/bottom alignment.

**Overflow handling for fixed-height cells:**
- Use `overflowY: auto` combined with `overflowX: clip` (not `hidden`).
- `clip` allows absolutely-positioned elements (like chart toolbars) to remain visible.
- `hidden` would clip toolbars and tooltips that extend beyond cell boundaries.

**gridAutoColumns pitfall:**
- Do NOT set `gridAutoColumns: 0` to prevent span overflow.
- This causes implicit columns to have 0 width, breaking the grid when CSS Grid
  creates implicit columns for any reason.
- Let CSS Grid handle implicit columns naturally with default `auto` sizing.

**min_column_width considerations:**
- Default of 200px works better than 220px for typical layouts.
- CSS Grid doesn't auto-detect content overflow; it creates columns based purely on min_column_width.
- When `border=True`, cell padding (~16px each side, ~32px total) reduces effective content width.
- For metrics with borders, recommend 250px+ min_column_width.
- Document that users should set min_column_width based on their content needs.

### Implementation Shape

The implementation can be staged without affecting existing layout primitives:

1. Add `GridContainer` to `Block.proto` and regenerate Python/TypeScript protobuf outputs.
2. Add `LayoutsMixin.grid` with validation and proto marshalling.
3. Add frontend grid rendering in `Block.tsx` plus `StyledGridContainerBlock` and
   `StyledGridCell` in `styled-components.ts`.
4. Reuse existing layout style handling for the outer grid wrapper and apply cell-specific
   height, border, and alignment in the grid cell wrapper.
5. Add backend unit tests, frontend unit tests, and one responsive Playwright app covering
   wrapping, incomplete last rows, borders, and fixed cell heights.

### Main Technical Risks

`cell_height="equal"` should still get explicit browser coverage. The prototype indicates
that `grid-auto-rows: 1fr` works for the intended equal-row mode, but this behavior should be
covered by frontend unit tests and Playwright screenshots because CSS Grid row sizing can be
counterintuitive in auto-height containers.

Responsive spans are the riskiest included behavior. For a requested
`grid.span(rows=2, columns=3)`, CSS Grid may create implicit columns if the requested span is
larger than the available explicit columns. The prototype found that forcing
`gridAutoColumns: 0` breaks legitimate implicit-column behavior, so the MVP should rely on
CSS Grid's natural handling and document that very large spans can affect narrow layouts.
Dense packing also creates an accessibility tradeoff because visual order may differ from DOM
and focus order; `dense=False` must remain available for strict-order layouts.

## Proposal

### Backend API

Add `grid` to `LayoutsMixin` in `lib/streamlit/elements/layouts.py`:

```python
@gather_metrics("grid")
def grid(
    self,
    columns: Literal["auto"] | int = "auto",
    *,
    min_column_width: int | None = 200,
    gap: Gap | tuple[Gap | None, Gap | None] = "small",
    vertical_alignment: Literal["top", "center", "bottom"] = "top",
    border: bool = False,
    cell_height: Literal["content", "equal"] | int = "content",
    width: WidthWithoutContent = "stretch",
    dense: bool = True,
) -> GridContainer:
    ...
```

Validation:

- `columns` must be `"auto"` or a positive integer.
- `columns="auto"` requires `min_column_width` to be a positive integer.
- `min_column_width` must be `None` or a positive integer.
- `gap` accepts the existing gap values or a 2-tuple `(row_gap, column_gap)`.
- `vertical_alignment` accepts `"top"`, `"center"`, or `"bottom"`.
- `cell_height` accepts `"content"`, `"equal"`, or a positive integer.
- `width` follows `st.columns`: `"stretch"` or positive integer.

Return a `GridContainer`, which is `DeltaGenerator`-compatible and adds `span(...)`. Every
direct child of the returned block becomes a grid item on the frontend. Multi-element cells
are represented by direct child containers:

```python
grid = st.grid(4)

with grid.container():
    st.metric(...)
    st.caption(...)
```

This avoids custom Python insertion behavior. The block itself defines the layout; normal
Streamlit delta paths define the children.

### Proto

Extend `proto/streamlit/proto/Block.proto`:

```proto
message Block {
  oneof type {
    ...
    GridContainer grid_container = 17;
  }

  message GridContainer {
    enum VerticalAlignment {
      TOP = 0;
      CENTER = 1;
      BOTTOM = 2;
    }

    // 0 means auto, otherwise max number of equal-width columns.
    int32 max_columns = 1;

    // 0 means no min-width rule. Backend disallows 0 when max_columns is 0.
    uint32 min_column_width_px = 2;

    streamlit.GapConfig row_gap_config = 3;
    streamlit.GapConfig column_gap_config = 4;

    VerticalAlignment vertical_alignment = 5;
    bool show_cell_border = 6;

    enum CellHeightMode {
      CONTENT = 0;
      EQUAL = 1;
      FIXED = 2;
    }
    CellHeightMode cell_height_mode = 7;

    // Only populated when cell_height_mode is FIXED.
    optional streamlit.HeightConfig cell_height_config = 8;

    // Whether to use dense packing mode (grid-auto-flow: dense).
    // When true, the grid fills gaps by reordering items.
    bool dense = 9;
  }

  // Grid cell configuration for blocks that are direct children of a GridContainer.
  // When set, the block spans the specified number of columns and rows.
  optional GridCell grid_cell = 18;

  message GridCell {
    // Number of columns this cell spans.
    uint32 column_span = 1;

    // Number of rows this cell spans.
    uint32 row_span = 2;
  }

  // Next ID: 19
}
```

Use separate row/column gap configs even though the public API starts with a single `gap`
parameter plus tuple support. This keeps the proto ready for future `row_gap` and
`column_gap` parameters without another migration.

### Frontend Rendering

Add a `GridContainer` branch in `frontend/lib/src/components/core/Block/Block.tsx`, similar
to `FlexBoxContainer`.

Create a styled grid wrapper in `frontend/lib/src/components/core/Block/styled-components.ts`:

```ts
display: grid;
width: 100%;
max-width: 100%;
gap: `${rowGap} ${columnGap}`;
align-items: stretch;
grid-auto-rows: computedCellHeight;
grid-template-columns: computedTemplate;
```

Column template logic (implemented in `computeGridTemplateColumns`):

- `columns="auto"` (maxColumns=0):

  ```css
  repeat(auto-fit, minmax(min(100%, ${minColumnWidthPx}px), 1fr))
  ```

  The `min(100%, ...)` wrapper is critical for allowing single-column collapse on narrow
  screens.

- `columns=N` with `min_column_width` (minColumnWidthPx > 0):

  ```css
  repeat(
    auto-fit,
    minmax(
      min(
        100%,
        max(
          ${minColumnWidthPx}px,
          calc((100% - ${maxColumns - 1} * ${columnGapPx}) / ${maxColumns})
        )
      ),
      1fr
    )
  )
  ```

  This caps the grid at `N` columns on wide containers while allowing it to wrap earlier when
  cells would fall below the configured minimum width. The `min(100%, ...)` wrapper allows
  responsive collapse to single column on narrow screens.

- `columns=N` with `min_column_width=None` (minColumnWidthPx = 0):

  ```css
  repeat(N, minmax(0, 1fr))
  ```

  This behaves like a fixed equal-width grid, subject only to normal element min-width and
  existing small-screen constraints. No responsive wrapping occurs.

Dense packing:

- When `dense=True` (default), add `grid-auto-flow: dense` to enable automatic gap filling.
- When `dense=False`, use default `grid-auto-flow: row` for strict DOM order placement.

Cell styling:

- Style every direct child wrapper as a grid item using `StyledGridCell`.
- Direct grid items should stretch to the row height and use `display: flex;
  flex-direction: column` so cell borders/backgrounds remain equal-height within a row.
- If `show_cell_border` is true, apply border, radius, and padding to each direct grid item,
  using the same token choices as `StyledColumn`/`StyledFlexContainerBlock`.
- If `cell_height` is `"content"`, use content-sized rows (`grid-auto-rows: auto`).
- If `cell_height` is `"equal"`, use equal implicit rows (`grid-auto-rows: 1fr`).
- If `cell_height` is fixed, use `grid-auto-rows: <px>` and cells get overflow handling.
- Map `vertical_alignment` to content placement within the stretched grid item using
  **safe alignment keywords** to prevent content overflow:
  - `"top"`: `justify-content: flex-start`
  - `"center"`: `justify-content: safe center` (falls back to flex-start if content overflows)
  - `"bottom"`: `justify-content: safe flex-end` (falls back to flex-start if content overflows)
- For fixed-height cells, use `overflowY: auto` with `overflowX: clip` (not `hidden`) to allow
  scrolling while keeping absolutely-positioned toolbars/tooltips visible.
- Provide a vertical `FlexContextProvider` around grid cell contents to maintain proper
  width/stretch behavior for child elements.

The exact selector should use existing block/element wrapper classes rather than data-testid
strings where possible. This avoids making tests and user CSS depend on unstable internals.

### Width And Height Interaction

Grid sizing needs to fit into three existing Streamlit sizing layers:

1. The outer grid block, which participates in its parent layout.
2. The grid cell wrapper, which owns CSS Grid track sizing, border, padding, and cell height.
3. The child element or child block inside each cell, which keeps its own `width_config` and
   `height_config`.

These layers should remain separate. The grid should not rewrite child element sizes, and
child element sizes should not change the requested grid track model except through normal
CSS intrinsic sizing.

#### Outer Grid Block

The MVP should use `WidthWithoutContent`, matching `st.columns`:

- `width="stretch"`: the grid fills the parent container width. This is the dashboard default
  and the best fit for responsive column calculation.
- `width=<int>`: the grid requests a fixed pixel width, bounded by the parent via existing
  `StyledLayoutWrapper`/`useLayoutStyles` behavior. Responsive column calculation then uses
  that actual rendered grid width.

`width="content"` is technically possible through existing `WidthConfig`, but it should not be
in the MVP without browser validation. CSS Grid `auto-fit` and intrinsic width calculation can
produce unintuitive results because the grid's content width and column count depend on each
other. If added later, document it as a shrink-wrapped grid mode and test it separately for
`columns="auto"` and `columns=N`.

The grid block should call `useLayoutStyles` like other blocks. When a grid is itself placed
inside `st.container(horizontal=True)`, it should behave like another flex item:

- `width="stretch"` maps through existing flex behavior and takes available horizontal space.
- `width=<int>` maps to a fixed flex basis.
- A non-empty `grid_container` should get the same minimum stretch behavior as other non-empty
  layout blocks, likely `8rem`, so it does not collapse too aggressively in horizontal flex
  parents.

The MVP should not add an outer `height` parameter. `cell_height` is about grid cells; outer
`height` would make the whole grid a scrolling container, which is a different feature with
different mobile and accessibility tradeoffs. If added later, it should use existing
`HeightConfig` semantics:

- `height="content"`: the grid height follows all rows.
- `height="stretch"`: the grid stretches only when its parent provides a meaningful height.
- `height=<int>`: the whole grid gets a fixed height and scrolls.

#### Grid Cell Wrapper

Each collected direct child should be wrapped in a dedicated `StyledGridCell`. This wrapper is
where grid-specific sizing lives:

- `grid-column` / `grid-row` placement for future spans.
- `height` / `grid-auto-rows` behavior from `cell_height`.
- `border`, radius, and padding from `border=True`.
- `justify-content` from `vertical_alignment`.
- `min-width: 0`, `min-height: 0`, and `max-width: 100%` so wide children can shrink or scroll
  instead of forcing the grid wider than its container.

The cell wrapper should use `display: flex; flex-direction: column; align-items: stretch`.
This makes a direct child with `width="stretch"` fill the cell, while preserving
`width="content"` and fixed-width behavior for elements that request those modes.

#### Child Element And Child Block Sizing

Child elements inside a grid cell should keep the same sizing semantics they have in normal
containers:

- `width="stretch"` fills the cell width.
- `width="content"` shrink-wraps the element's content within the cell.
- `width=<int>` requests that pixel width but remains bounded by `max-width: 100%`.
- `height="content"` uses natural element height and contributes to row height when
  `cell_height="content"`.
- `height=<int>` requests a fixed-height element; if it overflows a fixed-height grid cell,
  overflow behavior should come from the element/cell wrappers rather than from rewriting the
  child config.
- `height="stretch"` is only fully meaningful when the grid cell has a definite height, such
  as `cell_height=<int>` or a future measured equal-height mode. In `cell_height="content"`,
  there may be no definite height to stretch to, so behavior may look like content height.

Compatibility contract:

| Child config | Expected behavior inside grid cell |
| --- | --- |
| `width="stretch"` | Fill the available cell content width. This should be the most common and best-supported mode. |
| `width="content"` | Shrink to the child's intrinsic/content width and remain positioned within the cell. The grid cell still occupies the full grid track. |
| `width=<int>` | Request a pixel width, bounded by the cell via existing `max-width: 100%` behavior. |
| `height="content"` | Use natural height and contribute to row height when `cell_height="content"`. |
| `height="stretch"` | Fill the cell height when the cell has a definite height. This is reliable with fixed `cell_height`; it is not a substitute for `cell_height="equal"`. |
| `height=<int>` | Request a pixel-height element inside the cell. If the element is taller than a fixed-height cell, overflow should be handled by the element or cell wrappers. |

This means `cell_height` and child `height` intentionally compose:

```python
grid = st.grid(3, cell_height=220, border=True)

with grid.container():
    st.line_chart(df, height="stretch")

with grid.container():
    st.dataframe(df, height=180)
```

The first chart asks to fill the fixed-height card. The second dataframe asks for its own
180px viewport inside the card. The grid should not silently change either element's
`height_config`.

#### Flex Containers Inside Grid Cells

Nested flex layout should work without special cases. A direct child `grid.container()` is one
grid cell. If that container is `horizontal=True`, it owns flex wrapping and alignment inside
the cell:

```python
grid = st.grid(2, min_column_width=360)

with grid.container(horizontal=True, vertical_alignment="bottom"):
    st.selectbox("Region", regions)
    st.button("Apply", width="content")
```

The outer grid controls placement of the cell. The nested container controls its internal
flex direction, alignment, gap, width, height, and border. Grid gaps and nested container gaps
should remain independent.

### Empty And Stale Elements

The grid can use the same block child lifecycle as other containers:

- Direct children are laid out in render order.
- Removing items from a dynamic list removes their cells on the next rerun.
- Existing widget key rules continue to apply.

There is no separate cell identity layer in the MVP.

### Accessibility

Use normal `div` layout semantics. `st.grid` should not imply tabular data semantics because
cells may contain arbitrary widgets and charts. Focus order follows DOM/render order. With
`dense=True`, visual order can differ from DOM/focus order when spanning cells leave gaps that
later cells fill. Docs should call this out and recommend `dense=False` for forms or layouts
where keyboard order must closely match visual order.

### Testing

Backend unit tests:

- Valid default proto.
- `columns="auto"` and `columns=int`.
- Invalid `columns`, `min_column_width`, `gap`, `vertical_alignment`, `cell_height`, and
  `width`.
- Tuple gaps marshal row and column gap separately.
- `border=True` and fixed `cell_height` marshal expected proto fields.
- `cell_height="equal"` marshals the equal-height mode.

Frontend unit tests:

- Renders a grid block and direct children.
- Applies row/column gaps from proto.
- Computes expected CSS template for auto mode, max-column mode, and fixed mode.
- Applies cell border styling.
- Applies content, equal, and fixed cell-height behavior.
- Verifies child element `width="stretch"`, `width="content"`, `width=<int>`,
  `height="stretch"`, `height="content"`, and `height=<int>` behavior inside grid cells.
- Preserves render order/focus order.

E2E tests:

- A grid of metric cards wraps from 4 to 2 to 1 columns across viewport widths.
- Last incomplete row does not reserve empty cells.
- `cell_height=...` gives visually equal-height cards.
- Nested `st.container(horizontal=True)` inside a grid cell still wraps/alignment correctly.

Use `make run-e2e-test <filename>` for Playwright E2E tests.

## Extensions And Alternatives

This section distinguishes included grid-object helpers, compatible extensions to the same
`st.grid`/`GridContainer` design, and alternative APIs or implementation strategies.

### Compatible Extension: Semantic Cell Helpers

The returned `GridContainer` could later add semantic helpers:

```python
with grid.cell():
    st.metric(...)

for cell in grid.cells(6):
    with cell:
        st.write(...)
```

Implementation-wise, `grid.cell()` is an alias for `grid.container()` and `grid.cells(n)`
returns `n` direct child containers. This is not needed for the MVP because normal
`grid.container()` already expresses the same layout.

### Compatible Extension: `key` For CSS Targeting

Add `key: Key | None = None` later if we want parity with `st.container(key=...)`. If `key`
is provided, compute a block ID using the same pattern as `st.container` so the frontend can
apply the corresponding `st-key-...` class. The grid should not be a widget and should not
participate in widget state.

### Alternative API: Reuse `st.container(horizontal=True)`

Could add `min_child_width` and `max_columns` to horizontal containers. This would reuse the
flex implementation, but it would blur the mental model: flex is for natural-width flow,
while grid is for equal tracks. CSS Grid is also a better native match for rows, gaps, and
future named areas.

### Alternative Implementation: Build Grid From Repeated `st.columns`

This is how `streamlit-extras` approximates grid today. It can be implemented almost entirely
on the backend, but it cannot reflow existing row groups as one responsive grid. It also
preserves the empty-cell and independent-row problems that users are trying to escape.

### Alternative API: Add `wrap` / `min_width` To `st.columns`

This helps issue #6592 but does not solve dynamic repeated cards. It is still worth
considering separately for users who need a fixed row to wrap earlier.

### Alternative API: Add A Separate `st.auto_grid`

A separate command could expose only auto-responsive behavior:

```python
st.auto_grid(min_width=250, max_columns=4)
```

This is mostly equivalent to:

```python
st.grid(columns=4, min_column_width=250)
```

Avoid this in the first release. A second top-level command would split docs and future helper
methods (`cell`, `cells`, `span`) across two containers. Keep auto-responsive behavior as a
mode of one `st.grid` container.

### Compatible Extension: Weighted Tracks

`columns=[2, 1, 1]` would mirror `st.columns` and map to CSS grid template columns like
`2fr 1fr 1fr`. This is technically straightforward for fixed grids, but it conflicts with
container-width responsive wrapping because the weighted sequence has no obvious collapsed
form. Defer weighted tracks until an explicit-placement or mosaic API exists.

### Alternative Implementation: Use React Grid Layout

`react-grid-layout` supports draggable, resizable, persisted, breakpoint-specific dashboards.
Those are valuable for BI-builder experiences, but they are beyond this MVP. Pulling in the
dependency would add bundle size and interaction semantics for a layout feature that can be
implemented with native CSS Grid.

### Alternative API: Ship Mosaic First

A `subplot_mosaic`-style API is attractive for complex dashboards, but it is not the common
dynamic gallery/card workflow and requires more validation and responsive design decisions.
It should build on the same frontend grid block later.

### Included Grid-Object Helper: Cursor-Based Spans

The returned grid object supports a `span(...)` method:

```python
grid = st.grid(4, min_column_width=260, cell_height=180)

with grid.span(columns=2):
    st.line_chart(df)

with grid.span(rows=2, columns=2):
    st.dataframe(df)
```

This is implemented with the auto-placement MVP. `grid.span(rows=2, columns=3)` returns a
container for the next grid item and attaches placement metadata:

- `column_span` (proto field)
- `row_span` (proto field)

The frontend applies `grid-row: span <row_span>` and `grid-column: span <column_span>` to the
direct grid item.

**Implementation details:**

- Returns `GridContainer` which extends `DeltaGenerator` with the `span()` method.
- The `span()` method creates a block with `vertical` container and `grid_cell` metadata.
- `dense=True` by default uses `grid-auto-flow: dense` to fill gaps automatically.
- Setting `dense=False` preserves strict DOM order but may leave visible gaps.

**Span validation:**

- `columns` and `rows` must be positive integers (default 1).
- Spans are applied via CSS `grid-column: span N` and `grid-row: span N`.
- The implementation does NOT explicitly clamp spans to available columns; CSS Grid handles
  overflow naturally. Attempting to use `gridAutoColumns: 0` to prevent overflow was found to
  cause bugs (columns becoming 0-width).

Row spans are only predictable when row tracks have a stable height, such as `cell_height=180`.
With content-sized rows, CSS Grid can technically span rows, but the visual meaning of "two
rows tall" becomes weak because row heights are content-driven.

### Compatible Extension: Slice-Based Cell Addressing

The returned grid object could support Python slicing:

```python
grid = st.grid(12, rows=4, min_column_width=None)

with grid[0, :]:
    st.title("Header")

with grid[1:3, :8]:
    st.line_chart(df)
```

This would require adding `__getitem__` support to `GridContainer` so it can return a cell
container with placement metadata:

- `row_start`
- `row_span`
- `column_start`
- `column_span`

The backend would need to validate that indexed targets are rectangular, in bounds, and
non-overlapping. It should probably disallow mixing explicit indexed placement with automatic
grid insertion in the same grid instance, otherwise the auto-placement cursor must skip occupied
regions and behavior becomes hard to explain.

This is technically compatible with the CSS Grid frontend block because each direct child can
receive `grid-row` and `grid-column` placement metadata. It is less aligned with the MVP than
cursor-based spans because it optimizes for manually designed dashboards rather than dynamic
repeated-card layouts.

## Open Questions

**Resolved during implementation:**

- Default `min_column_width`: **200px** works better than 220px for typical layouts. 220px was
  too restrictive for narrow viewports with sidebars.
- Whether cursor-based spanning should be `grid.span(rows=..., columns=...)`: **Yes**, implemented
  as `grid.span(columns=1, rows=1)` returning a cell `DeltaGenerator`.
- Whether `cell_height="equal"` can be CSS-only: **Yes**, `grid-auto-rows: 1fr` works reliably
  for the equal-height mode.
- Dense packing: **`dense=True` is the default** because it provides better visual layouts by
  automatically filling gaps from spanning cells.

**Remaining questions:**

- Parameter name: `cell_height` is explicit but new. Alternatives are `row_height` or
  `height`, but `height` would conflict with the grid container's own height.
- Whether Python slice addressing should be the primary advanced spanning API instead of
  `column_span`/`row_span` parameters or a named mosaic command.
- Whether named breakpoint maps are needed after `min_column_width` ships. The MVP should
  gather feedback before adding breakpoint vocabulary.
