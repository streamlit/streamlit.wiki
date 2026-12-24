# Bug #18568: `height="stretch"` overflows in a wrapping horizontal container

Status: implemented. Measurements were taken on develop `a0900bc828` and on a build with the fix.

## Added after QA: hide a Vega chart that has no height

The layout fix lets a stretch chart shrink to 0px in a wrapping stretch row whose other lines use up a fixed-height parent. Vega's last drawing stays in the DOM then, and it covered the sibling metrics on a normal page load at 375px. `ArrowVegaLiteChart` now hides its drawing and toolbar while it measures 0px in a definite-height parent, the same way `EChartsChart` does. The bug already existed on develop for a chart in a plain vertical fixed-height card. A minimum height for these charts belongs to #18482.

## Reproduction

`repro_app.py`, 1280x900 viewport. Same numbers in Chromium, Firefox, and WebKit. Values are top-bottom (height) in px.

| | Row | Metric 1 | Metric 2 | Metric 3 | "Content below" top |
|---|---|---|---|---|---|
| Before | 148-585 (437) | 148-585 (437) | 601-1038 (437) | 1054-1491 (437) | 617 |
| With the fix | 148-585 (437) | 148-283 (135) | 299-434 (135) | 450-585 (135) | 617 |

Screenshots: `before-chromium.png` and `after-chromium.png`.

## Root cause

`useLayoutStyles.ts` gives every stretch-height child of a horizontal container `align-self: stretch` plus `min-height: 100%` and `max-height: 100%`. A percentage resolves against the **whole flex container**, not the child's own flex line. With three lines, each child is forced to the height of all three lines plus gaps (3 x 135 + 2 x 16 = 437).

Toggling one property at a time in the live page (same result in all three browsers):

| Change | Metric heights |
|---|---|
| None | 437, 437, 437 |
| Items `min-height: auto` | **135, 135, 135** |
| Items `max-height: none` | 437 (not the cause) |
| Row `flex: none` or `flex: 1 1 auto` | 437 (not the cause) |
| Row `flex-wrap: nowrap` | 135 |
| Column `align-self: start` | 135 |
| Column's vertical block `height: auto` | 135 |
| Row wrapper `display: block` | 135 |

**Why a content-height row has a definite height:** the row of columns stretches each column, so the column's height is definite. The column's `height: 100%` block passes that down through its flex items to the row. The same code in a plain `st.container(width=300)` at the root does not show the bug, because nothing above it is definite. A tall neighbor is not needed; any `st.columns` column or `st.grid` cell is enough.

**Correction to the triage comment:** `flex: "1"` on `FlexBoxContainer` in `Block.tsx` is not the cause. Changing it has no effect. `Block.tsx` needs no change.

## Recommended fix (candidate F)

Keep `min-height: 100%` only for a single-line row (`wrap=False`) or a row with its own pixel/rem height. Drop it in every other wrapping row, where `align-self: stretch` already sizes each item to its line. Keep `max-height: 100%`: it is never smaller than a line in a content row, and it caps tall `st.code`, tabs, and similar elements in pixel rows.

### Files to change

1. `frontend/lib/src/components/core/Layout/FlexContext.tsx`
   - Add `hasFixedHeight?: boolean` to `IFlexContext` with JSDoc: this container has its own pixel or rem height, so it scrolls instead of growing. Not inherited, unlike `hasDefiniteHeight`.
   - Return `hasFixedHeight` in the provider value. The prop and the `useMemo` dependency already exist.
2. `frontend/lib/src/components/core/Layout/useLayoutStyles.ts`, STRETCH + HORIZONTAL branch (~line 367)
   ```ts
   height = "auto"
   alignSelf = "stretch"
   // Percentages resolve against the whole row, not the element's own line.
   // In a row that wraps, a 100% min-height would make every line as tall as
   // all lines together and overflow the row. A fixed-height row scrolls, so
   // its elements can each fill it.
   if (flexContext?.wrap === false || flexContext?.hasFixedHeight === true) {
     minHeight = "100%"
   }
   maxHeight = "100%"
   ```
   The current comment there says percentages "resolve only when the row has a definite height (pixel or stretched)". Replace it, since content-height rows in columns resolve them too.
3. `.claude/skills/understanding-streamlit-architecture/references/layout.md` line 346: `minHeight: "100%"` now applies only to `wrap=False` or fixed-height rows.

No Python, proto, AppTest, or docstring change. The `st.metric` docstring already describes the intended behavior.

## Alternatives measured

61 cases in `matrix.py`, each in three browsers. Browsers agree within 4px in every case.

| Candidate: keep `min-height: 100%` in a wrapping row when... | Cases changed | Cases that still paint over content below | Elements that shrink to 0px |
|---|---|---|---|
| Develop (always) | - | 19 | 0 |
| B: never | 25 | 0 | 2 |
| C: `hasDefiniteHeight` | 11 | 8 | 0 |
| **F: the row's own height is fixed** | 18 | 0 | 1 |

- **C** needs no new context field, but leaves the same bug in `height="stretch"` rows inside a fixed-height card, tab panel, or fixed-height grid cell.
- **B** also resizes elements in pixel-height rows, which don't overflow today because they scroll. A chart there goes from 368px to 0px when a tall card fills the other line.

## Before and after (Chromium)

Format: row height; child heights. "Spill" is how far the last child extends past the row. Rows with `overflow: auto` scroll instead.

| Case (`?case=`) | Before | With F |
|---|---|---|
| `issue_card`, `issue_no_card`, `content_no_neighbor` | 437; 437 x3; spill 906 | 437; 135 x3; spill 0 |
| `content_two_plus_one` (2 lines) | 286; 286 x3; spill 302 | 286; 135 x3; spill 0 |
| `content_chart_lines` (chart, metric, dataframe) | 917; 917 x3; spill 1866 | 917; 350 / 135 / 400; spill 0 |
| `content_nested_stretch_card` | 350; 350 x3; spill 366 | 350; 167 x3; spill 0 |
| `grid_content` | 437; 437 x3; spill 906 | 437; 135 x3; spill 0 |
| `grid_fixed`, stretch row in a 600px cell | 600; 600 x3; spill 1232 | 600; 189 x3; spill 0 |
| `stretch_in_content_columns`, 700px neighbor | 700; 700 x3; spill 1432 | 700; 223 x3; spill 0 |
| `fixed_card_stretch_row_wrapped`, 600px card | 485; 485 x3; spill 1002 | 485; 151 x3; spill 0 |
| `fixed_card_stretch_row_two_charts` | 485; 485 x2; spill 501 | 485; 234 x2; spill 0 |
| `fixed_card_stretch_row_metrics_and_chart` | 485; 485 x3; spill 1002 | 485; 196 / 196 / chart 61; spill 0 |
| `fixed_card_stretch_row_tall_card_and_chart` | 531; 515 / chart 531; spill 531 | 531; 515 / **chart 0**; spill 0 |
| `fixed_wrapped_metrics`, `height=400` row | 400, scrolls; 368 x3 | unchanged |
| `fixed_wrapped_two_charts`, `height=400` row | 400, scrolls; 368 x2 | unchanged |
| `content_unequal_line`, 3 elements on one line | 349; 349 x3 | unchanged |
| `content_nowrap` (`wrap=False`) | 355; 349 x4 | unchanged |
| `stretch_single_line_beside_taller`, 500px neighbor | 500; 500 x3 | unchanged |
| `fixed_card_stretch_row_single` | 485; 485 x2 | unchanged |

**Single line in a `height=400` row** (`el_fixed_single_*`): metric, Vega, Plotly, ECharts, dataframe, text area, code, iframe, stretch card, tabs, graphviz, map, and skeleton are all 368px and unchanged. A stretch card with 20 lines grows to 848px and the row scrolls, also unchanged. Candidate B gives the same numbers, so `min-height` is not needed to fill a single line: the default `align-content` stretches it.

**Inner `height: 100%`:** it resolves when only `align-self: stretch` provides the height. The metric matches its wrapper in every case and browser.

**Multiple lines in a definite-height row:** `align-content` shares spare height between the lines. When the lines don't fit, each keeps its content height.

## Known limits

1. **A stretch chart can end up tiny or 0px** in a wrapping `height="stretch"` row inside a fixed-height parent, when the other lines use up the height. Charts have no content height there by design (#17410). Today that chart is full size but covers the content below. This is the #18482 failure mode, and a floor for stretch elements belongs there. If it is not acceptable, use candidate C and leave stretch rows in fixed-height parents broken.
2. **Pixel-height rows keep today's behavior:** three wrapped metrics in a `height=400` row are 368px each and scroll. Nothing overlaps, but they don't match their own line, which the issue text would suggest. Changing this before #18482 is fixed makes charts disappear (candidate B).

Both are worth a sentence in the PR description. Do not fold in #18482 or #18569.

## Test strategy

**Unit** (with the fix, exactly two existing tests in these files fail, as expected):
- `useLayoutStyles.test.tsx`, "stretches along the cross axis for stretch height in horizontal direction" (line 780). Make it an `it.each`: default wrap gives `minHeight` undefined; `wrap={false}` and `hasFixedHeight` give `"100%"`; `hasStretchHeight` inside a fixed-height parent gives undefined. All keep `alignSelf: stretch` and `maxHeight: 100%`. `withFlexContextProvider` needs a way to pass these props.
- `Block.test.tsx`, "stretches a stretch-height container to the row in a horizontal parent" (line 507). The row wraps, so assert there is no `min-height: 100%`, and add a `wrap: false` variant that has it.
- `FlexContext.test.tsx`: `hasFixedHeight` is exposed and is not inherited by a nested provider.

**E2E:** append to the **end** of `e2e_playwright/st_layouts_container_alignment.py` (adding cases mid-script shifts later snapshots). Assert on bounding boxes, no snapshot:
- A narrow column with a horizontal container and three stretch metrics: metrics have equal height, don't overlap, and the last one ends inside the row.
- The same with `height="stretch"` inside a `height=600` container.
- `test_stretch_height_in_horizontal_container` already covers the unwrapped case, and `test_stretch_charts_fit_containers_with_definite_height` the fixed-height row.

**Already checked with F (Chromium):** 129 tests pass in `st_layouts_container_alignment`, `print_layout`, `st_grid`, `st_card`, `st_metric`, `st_layouts_container_various_elements`, `st_layouts_container_min_width`, and `st_tabs`, with no snapshot differences against local develop baselines. No linux snapshot updates are expected.

**Print:** no print rule depends on `min-height`. The issue's metrics already print at 135px on develop, with or without it.

## Not verified

- Firefox and WebKit E2E runs; only the measurement matrix ran there.
- `components.v1/v2` elements with stretch height, `st.pdf`, and touch devices.
- Actual printed PDFs of the issue app (only emulated print media).
