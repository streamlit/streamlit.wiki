# Bug #18018 implementation plan

`st.dataframe` with a pixel height draws over the elements below it after
resizing with the drag handle.

## Repro

App: `repro.py` (uploaded alongside this plan) (root, bordered card, `st.data_editor`
with `num_rows="dynamic"`, fixed-height container, height larger than content,
and a column). Measurement script: `work-tmp/bug-18018/measure.py` drags each
grid's bottom-right handle by +300px (measures mid-drag and after release),
then by -400px. Run against `make debug work-tmp/bug-18018/repro.py`:

```
STREAMLIT_APP_URL=http://localhost:3001 PYTHONPATH=. uv run python work-tmp/bug-18018/measure.py before
```

Results on develop (4ef28755af), Chromium, 1280x900. Raw data:
`work-tmp/bug-18018/before-measurements.json`. Screenshot:
`before-resized.png` (uploaded alongside this plan).

| Case | Grid after +300 drag | Element container | Grid bottom vs. next element top |
| --- | --- | --- | --- |
| root | 595px | 300px | overlaps by 279px |
| bordered card | 595px | 300px | overlaps by 279px, card content overflows by 247px |
| data_editor | 595px | 300px | overlaps by 279px |
| fixed-height container | 595px | 300px | overlaps by 279px |
| column | 595px | 300px | overlaps by 279px |

Dragging shorter has the reverse symptom: the grid shrinks to 195px, the
container stays 300px, and a 105px gap remains below the table. With
`height` larger than the content (3 rows, `height=300`), dragging shorter
leaves a 228px gap.

The bug reproduces in every vertical context. In horizontal layouts the drag
handle is disabled (`DataFrame.tsx:951`), so they are not affected.

## Root cause

Since #11930 (1.49, Aug 2025) an integer `height` reaches the frontend as
`element.heightConfig.pixelHeight`, and the generic layout styles size the
element container to it:

- `frontend/lib/src/components/core/Layout/useLayoutStyles.ts:387-390` sets
  `height: <px>` (and `overflow: auto`) for `DimensionType.PIXEL`.
- `useLayoutStyles.ts:242-243` (`getFlex`) also sets `flex: 0 0 <px>` in a
  vertical layout, which pins the flex item to the configured height.
- `ElementNodeRenderer.tsx:705-723` gives dataframes
  `ElementContainerConfig.LARGE_OVERFLOW_VISIBLE`, which overrides the overflow
  to `visible`. The toolbar and overlays need that.

The grid itself is meant to be resizable past the configured height:
`useTableSizer.ts:197-202` sets `initialHeight` to the configured height and
`maxHeight` to the content height. re-resizable grows the `stDataFrameResizable`
box, but its `stDataFrame` parent (`height: 100%`,
`DataFrame/styled-components.ts:49`) and the element container stay at the
configured height. The grid overflows a container that never grows and paints
over its siblings.

`height="auto"`/`"content"` do not send a pixel height
(`arrow.py:1304`, `data_editor.py:1591`), so their container is `height: auto`
and follows the drag. `height="stretch"` was fixed in #17879 by handling the
drag in `useTableSizer`/`DataFrame.tsx`. The integer case was left as a
follow-up.

## Prototype

I injected CSS onto the element container to check which properties need to
change (`measure.py` takes an optional CSS argument):

- `height: auto` alone: the container grows with the drag, but
  `flex: 0 0 300px` keeps it at least 300px, so dragging shorter still leaves a
  gap. Not enough on its own.
- `height: auto; flex: 0 0 auto`: the container follows the grid in every
  case. +300 gives 595/595 and -400 gives 195/195, with no overlap and no gap.
  The bordered card grows with the table, and a fixed-height parent scrolls,
  the same as a default-height dataframe. Before any drag the container is
  still exactly 300px. The short table drags down to 72/72. Fullscreen opens
  at 842px and collapses back to 300px. Data:
  `work-tmp/bug-18018/prototype-measurements.json`, screenshots
  `prototype-resized.png` and `prototype-fullscreen.png`.

## Chosen fix

In the `dataframe` case of `ElementNodeRenderer.tsx`, when the element has a
pixel height and is not in a horizontal layout, add
`{ height: "auto", flex: "" }` to the container style overrides. The grid
already renders at the configured height before any drag
(`useTableSizer.ts:200`), so an auto-height container keeps its current
size, and a drag in either direction now resizes the container with the grid.

This follows the existing pixel-height `chatInput` pattern
(`ElementNodeRenderer.tsx`, `chatInputConfig`:
`{ height: "auto", overflow: "visible", ...(isInHorizontalLayout ? {} : { flex: "" }) }`)
and the `textArea` content-height override. The change is container wiring
through `ElementContainerConfig.styleOverrides`, which `frontend/AGENTS.md`
names as the place for it. It does not change shared layout code.

Sketch:

```tsx
case "dataframe": {
  ...
  const needsFullWidth =
    node.element.widthConfig?.useContent === true && isInRoot
  // The grid renders at its pixel height and can be dragged taller or
  // shorter. An auto-height container follows the grid instead of keeping the
  // configured height, which would let the grid paint over the elements
  // below it. Horizontal layouts disable the drag and keep the pixel size.
  const followsGridHeight =
    !!node.element.heightConfig?.pixelHeight && !isInHorizontalLayout
  const config = new ElementContainerConfig({ ... }) / LARGE_OVERFLOW_VISIBLE.with({
    printLayout: PrintLayout.FIXED_WIDTH,
    ...(followsGridHeight && { styleOverrides: { height: "auto", flex: "" } }),
  })
```

Build it so the existing `LARGE_OVERFLOW_VISIBLE.with({ printLayout })` result
stays unchanged when the condition is false (the
`renders dataframe with its print layout` test uses `toStrictEqual`). Merge the
overrides into the `needsFullWidth` branch too (`width: "100%"` plus
`height: "auto"`, `flex: ""`). `.with()` merges `styleOverrides` over
`{ overflow: "visible" }`.

Why `flex: ""` and not `"0 0 auto"`: an empty value drops the inline
declaration and falls back to the CSS default (`0 1 auto`). The flex item's
automatic minimum height is its content height (overflow is visible), so it
does not shrink below the grid in a fixed-height parent. `chatInput` and
`textArea` use the same override.

### Edge cases

- Columns, bordered cards, tabs, expanders: vertical contexts. The fix applies,
  and the parent grows with the drag (checked for columns and cards).
- Fixed-height parent (`st.container(height=...)`): the container grows and the
  parent scrolls, the same as `height="auto"` dataframes do today. Capping the
  drag at the parent, as #17879 does for `height="stretch"`, is a different
  contract. It is out of scope.
- Horizontal layouts: no change. The drag is disabled there, and an
  auto-height container could stretch to a taller row's height under
  `align-items: stretch`.
- `height` smaller than one row (e.g. `height=20`): `useTableSizer` clamps the
  grid to a 1-row minimum (about 72px). Today that grid already overflows a
  20px container. With the fix the container is about 72px, a small layout
  change but correct. No e2e app uses such a height.
- `height` larger than the content: the grid renders at the configured
  height, so the container is unchanged before a drag.
- `data_editor` with `num_rows="dynamic"`: adding rows resets the grid to the
  configured height (`useTableSizer` reset effect), and the container follows.
- Fullscreen: checked. The container collapses back to 300px.
- Print: the dataframe print rules already drop the container's reserved
  height (`DataFrame/styled-components.ts:63-80`). No change.
- Layout-first loading skeletons and stale/retained elements: they render
  inside the same container, and the grid reserves its own height. No
  dependency on the container pixel height.

### Rejected alternatives

- Cap `maxHeight` at the configured height in `useTableSizer`. This removes
  drag-to-grow for integer heights, and auto and content heights keep it, so
  the behavior would be inconsistent. It also leaves the gap when dragging
  shorter.
- Change `useLayoutStyles` for all PIXEL heights. Most pixel-height elements
  (charts, iframes, maps) rely on the container having that height
  (`height: 100%` children). This is dataframe-specific, so it belongs in the
  dataframe container config.
- Override `height: auto` without `flex`: the prototype shows the gap when
  dragging shorter.
- `min-height: <px>` on the container: it keeps the gap when dragging shorter,
  and `flex-basis` still needs clearing.
- Style the element container from the dataframe via `:has(...)` (the
  reporter's workaround): `frontend/AGENTS.md` discourages class selectors
  into shared containers when `ElementContainerConfig` can do it.

## Files to change

- `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx`: the
  dataframe case config, a few lines plus a comment.
- `frontend/lib/src/components/core/Block/ElementNodeRenderer.test.tsx`:
  unit tests.
- `e2e_playwright/st_dataframe_dimensions.py` and
  `e2e_playwright/st_dataframe_dimensions_test.py`: e2e coverage.

No backend or proto changes.

## Test strategy

### Frontend unit tests (`ElementNodeRenderer.test.tsx`)

Use the `renderAndGetContainerConfig` helper next to the existing
`gives content-width dataframes full width in the root layout` and
`allows pixel-height chatInput containers to expand` tests:

1. A pixel-height dataframe (`{ heightConfig: { pixelHeight: 300 } }`, default
   vertical context) gets `styleOverrides` equal to
   `{ overflow: "visible", height: "auto", flex: "" }`, plus the LARGE min
   width and the FIXED_WIDTH print layout. Fails without the fix.
2. The same with `widthConfig: { useContent: true }` in `rootFlexContext`
   gives `{ overflow: "visible", width: "100%", height: "auto", flex: "" }`.
   Fails without the fix.
3. Negative case: a pixel-height dataframe in `horizontalFlexContext` keeps
   `{ overflow: "visible" }` with no height or flex override.
4. The existing `renders dataframe with its print layout` (no heightConfig)
   and content-width tests still pass unchanged. They cover the default,
   auto, and stretch paths.

Optionally, a `useTableSizer` test is not needed: the hook already behaves as
intended (initial = configured, max = content).

### E2E (`st_dataframe_dimensions`)

Append at the END of `st_dataframe_dimensions.py`, after the last
`content_height_dataframe`, so no earlier snapshot shifts. Use deterministic
data that does not draw from the seeded RNG:

```python
st.dataframe(
    pd.DataFrame({"job_id": range(60)}),
    height=300,
    key="fixed_height_resizable_dataframe",
)
st.write("Text below the fixed-height dataframe")
```

In `st_dataframe_dimensions_test.py`:

- `test_data_frame_with_different_sizes`: bump the count to 23 and append
  `{"width": "704px", "height": "300px"}` to `expected`.
- New `test_fixed_height_dataframe_resize_moves_content_below` (bbox
  assertions, no snapshot). Get the dataframe by key and its element container
  via `app.get_by_test_id("stElementContainer").filter(has=dataframe)`. Get the
  text below via `get_by_text(..., exact=True)`.
  - Drag the `stDataFrameResizable` bottom-right corner +200px without
    releasing (same approach as `_start_dragging_dataframe` in
    `st_layouts_container_alignment_test.py`; copy the small helper, or move it
    to `e2e_playwright/shared/dataframe_utils.py` and use it from both files).
  - Mid-drag and after `mouse.up()`, `wait_until`: the grid is more than 100px
    taller than 300, the element container height is within 1px of the grid
    height, and the text's top is at or below the grid's bottom (no overlap).
    Fails on develop: the container stays 300 and overlap is about 179px.
  - Must not happen: drag -150px. The container shrinks with the grid (no gap
    left at the old 300px height).

Run: `make run-e2e-test st_dataframe_dimensions_test.py` (after
`make frontend-fast`). Then run `st_dataframe_interactions_test.py`
(`test_fixed_height_dataframe_expands_in_fullscreen`) and
`st_layouts_container_alignment_test.py` as regression checks. Snapshot
churn is not expected: before a drag the container height is unchanged (the
prototype measured 300px in all cases). The only exception is a sub-one-row
`height`, which no e2e app uses.

## QA

A full QA pass is not warranted: the change is a small, container-only style
override, and the e2e bbox test covers the scenario. Before opening the PR,
rerun `work-tmp/bug-18018/measure.py after` against the fixed build. It should
match `prototype-measurements.json`: no overlap, and no gap after dragging
shorter.

## Open questions

- Fixed-height parents: the dataframe grows and the parent scrolls, matching
  `height="auto"`. Should the drag be capped at the parent instead, as for
  `height="stretch"`? I'd say no for this fix.
- Is a sub-one-row `height` growing its container to the 1-row minimum an
  acceptable change? It is correct, and the old layout overlapped already.
