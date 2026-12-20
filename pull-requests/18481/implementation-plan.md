# Bug fix plan: `st.echarts_chart(height="stretch")` never shrinks below 350px

Bug id: `echarts-stretch-floor` (no GitHub issue). Found in dashboard testing on
nightly 1.68.1.dev20261219; reproduced on `develop` at `b88eb88d5d`.

## Summary

`StyledEChartsChartRoot` always sets `minHeight: theme.sizes.defaultChartHeight`
(21.875rem = 350px) for stretch charts. Vega, Plotly, and dataframes only use
their default height when the parent has no definite height
(`hasStretchHeightFallback(FlexContext)`). ECharts predates that flag
(#16785, 2026-09-05; the flag came in #17410, 2026-10-12) and was never moved to it.
The fix is to gate the floor on the same helper. Fixable in this repo; no
product decision needed, because the `st.grid` docstring already promises that
stretch charts fill pixel-height cells.

## Repro

- App: `work-tmp/bug-echarts-stretch-floor/repro.py`. Every case renders
  `st.echarts_chart(spec, height="stretch")` (`ec_<case>`) and
  `st.line_chart(df, height="stretch")` (`vg_<case>`) in the same layout.
- Measure: `STREAMLIT_APP_URL=http://localhost:<port> PYTHONPATH=. uv run python work-tmp/bug-echarts-stretch-floor/measure.py before`.
  It writes `before-measurements.{md,json}` and per-case screenshots
  (`before-ec_b1.png`, `before-vg_b1.png`, ...). `SIMULATE_FIX=1` drops the
  root min-height in the bounded cases in the browser. `SIMULATE_FIX=all` drops
  it everywhere. `BROWSER=firefox|webkit` switches the browser.
- `print_check.py [none|simulate|simulate-print-floor]` measures the same
  cases under emulated print. `fullscreen_check.py` checks fullscreen sizing
  with the floor dropped.

### Before (Chromium; Firefox and WebKit match)

| case | layout | ECharts chart / canvas | Vega | result |
|---|---|---|---|---|
| B1 | `st.card` in 2x2 cell of `st.grid(3, row_height=150)` (card 316px) | 350 / 350 | 227 | ECharts paints 107px past the card, over the next row's metric |
| B2 | chart in 2x2 `grid.cell()` (cell 316px) | 350 | 316 | 34px over the next row |
| B3 | direct grid child, `row_height=200` | 350 | 200 | 150px over the next row |
| B4 | `st.container(height=300)` | 350 | 268 | ECharts container scrolls (365/298) |
| B5 | `st.container(height=300)` + caption | 350 | 230 | scrolls (403/298) |
| B6 | `st.card(height=300)` | 350 | 232 | card body scrolls (353/238) |
| B7 | `st.tabs(height=300)` | 350 | 244 | tab panel scrolls (366/260) |
| B8 | `st.container(height=300, horizontal=True)` + metric | 350 | 268 | scrolls (365/298) |
| B9 | `st.container(height=300)` + 220px text area | 350 | 138 | scrolls (495/298) |
| C1-C11 | top level, content grid cell, card in content grid, columns, horizontal (short sibling), tabs, expander, top-level card, `height="stretch"` container, form | 350 | 350 | identical |
| C6 | horizontal row with a 500px text area | 500 | 500 | identical |

Screenshots: `work-tmp/bug-echarts-stretch-floor/before-ec_b1.png` (reporter
case, chart over the "C (next row)" metric) next to `before-vg_b1.png`;
`before-ec_b4.png` (clipped, scrolling).

### With the floor dropped only in bounded parents (in-browser simulation)

`simulated-fix-measurements.md` (Chromium), and the `firefox-` and `webkit-` versions:
ECharts matches Vega in every case on screen (B1 227, B2 316, B3 200, B4 268,
B5 230, B6 232, B7 244, B8 268, B9 138; no overlap, no scroll), and the
canvas follows. C1-C11 are unchanged (350, C6 500). Fullscreen from B1 fills
the screen (1256x842) and goes back to 227px on close.

### What the floor protects

`simulated-no-floor-anywhere-measurements.md`: without any floor, content-height
parents collapse the chart box (C1, C7-C11 to 0px, leaving a stale 350px canvas
over the following content; C2, C4, C5 to the 108px metric neighbor; C3 to 40px).
The root's fill is absolutely positioned, so the root has no in-flow content
height. The floor must stay wherever `hasDefiniteHeight` is not true.

## Root cause

- `frontend/lib/src/components/elements/EChartsChart/styled-components.ts:31-40`:
  `StyledEChartsChartRoot` is `position: relative; height: 100%`, plus
  `minHeight: theme.sizes.defaultChartHeight` whenever `isStretchHeight` (line 38).
  `StyledEChartsChartFill` (lines 46-58) is `position: absolute; inset: 0` for
  stretch, so only the root's own height and min-height size the chart.
- In a definite-height parent, `useLayoutStyles` gives the element container
  `height: 100%` (and `flex: 1 1 0%` / `minHeight: 0` in a pixel grid cell,
  `useLayoutStyles.ts:405-415`), and `StyledElementContainerLayoutWrapper.tsx:96-104`
  adds `contain: size`. The root's `height: 100%` resolves to, for example, 227px,
  but `min-height: 350px` wins. `CHART_CONFIG` uses overflow-visible
  (`ElementNodeRenderer.tsx:222`, `:1127-1147`), so the chart paints over the
  next grid row. A fixed-height container scrolls instead.
- `frontend/lib/src/components/elements/EChartsChart/EChartsChart.tsx:249` derives
  `isStretchHeight` from `heightConfig` only. The component never reads `FlexContext`.
- The pattern the other elements use is
  `hasStretchHeightFallback(useContext(FlexContext))` (`FlexContext.tsx:94-98`,
  true unless `hasDefiniteHeight === true`):
  - `ArrowVegaLiteChart.tsx:282`: `containIntrinsicHeight: hasFallbackHeight ? defaultChartHeight : "none"` (`ArrowVegaLiteChart/styled-components.ts:385-389`).
  - `PlotlyChart.tsx:166`, `:568-569`, and `PlotlyChart/styled-components.ts:43-45`.
  - `DataFrame.tsx:827`, then `useTableSizer`.
  - `references/layout.md:81` in the architecture skill documents this for Vega and Plotly.

### History

- `3da944ca96` (#16785, 2026-09-05, "Add st.echarts_chart"): added the floor with the
  comment "Stretch height uses the content-size floor so `height: 100%` does
  not collapse to 0 outside a sized parent." It was meant for parents without a
  height. The PR's QA only checked a 500px parent (taller than the floor):
  "F5d `height="stretch"` inside sized parent: height=468px in 500px bordered container".
- `7dddf53d54` (#17410, 2026-10-12) added `FlexContext.hasDefiniteHeight` and
  `hasStretchHeightFallback()` for Vega and Plotly. Its PR text says: "No default
  height inside a container with a definite height... so a title plus a stretch
  chart doesn't make a fixed-height card scroll." ECharts was not migrated.
- `79198f5308` (#17662) moved dataframes to the same helper. `9213d6b041`
  (#17800, `st.grid`) and `56840d246a` (#17891) made pixel grid cells definite.
- `8176539668` (#17727, print layouts) and `5c1e402eca` (#17708, data view)
  touched the root without changing the floor.

So the floor is not a regression. ECharts never adopted the definite-height
rule that came after it. The floor is still needed in content-height parents.

## Proposed fix

Follow the Vega and Plotly pattern and keep the change inside the ECharts folder.

1. `EChartsChart.tsx`: read the flex context once and derive the flag:
   ```ts
   const flexContext = useContext(FlexContext)
   const hasFallbackHeight = hasStretchHeightFallback(flexContext)
   ```
   Pass `hasFallbackHeight` and
   `isInHorizontalLayout={flexContext?.isInHorizontalLayout === true}` to
   `StyledEChartsChartRoot` (render at lines 865-868). `useContext` is already
   imported. Add the `FlexContext` / `hasStretchHeightFallback` import from
   `~lib/components/core/Layout/FlexContext`.
2. `styled-components.ts` `StyledEChartsChartRoot`:
   - Screen: `minHeight: defaultChartHeight` only when
     `isStretchHeight && hasFallbackHeight`.
   - Print: when `isStretchHeight && !hasFallbackHeight && isInHorizontalLayout`,
     add `"@media print": { minHeight: theme.sizes.defaultChartHeight }`.
     When a fixed-height or definite horizontal container holds a chart, it
     stacks in print and releases its height (`PRINT_STACK_HORIZONTAL_CONTAINER`
     in `Block/styled-components.ts:93`). The root's `height: 100%` then
     resolves to auto, which is 0px. Measured under emulated print with only
     the screen change (`print_check.py simulate`), B8 printed a 0px chart box
     with its 268px canvas painted 128px past the container over the next
     element. On `develop` it prints at 350px with no overlap. Vega and Plotly
     handle the same case with `contain: inline-size` in print, and
     `print_layout.py` (`horizontal_stretch_chart`) tests it for them. With the
     print-only floor (`print_check.py simulate-print-floor`), B8 prints at
     350px with no overlap, and B1/B4 print at their fitted size (227px, 268px).
     Vertical definite parents keep their height in print, so they need no
     print floor.
   - Update the JSDoc on the root (and the `StyledEChartsChartFill` comment) to
     say the floor applies only when the parent has no definite height.
   - Prop default: `hasFallbackHeight = true`, so a missing prop keeps the floor
     (the safe side).
3. Leave `StyledEChartsChartFill`, resize, data-view, and fullscreen logic
   unchanged. Fullscreen resolves `height: 100%` against the fixed frame. The
   data table reads `inlineHeightRef`, so it gets the fitted height. Both were
   verified in the simulation.

The change adds about 10 lines of production code.

### Rejected alternatives

- Vega-style `contain: size` + `containIntrinsicHeight` on the root: same
  screen result, more change. The fill is already out of flow, so there is no
  feedback loop to contain.
- Making the fill static in print so the canvas sizes the root: under emulated
  print the ResizeObserver feedback collapsed charts to 0
  (`print_check.py simulate-print-flow`).
- Keeping a print floor for every bounded chart: B1-B7 would keep today's overflow
  on the printed page.

## Files to change

- `frontend/lib/src/components/elements/EChartsChart/EChartsChart.tsx`: context
  read and props.
- `frontend/lib/src/components/elements/EChartsChart/styled-components.ts`:
  gated floor, print floor, and JSDoc.
- `frontend/lib/src/components/elements/EChartsChart/EChartsChart.test.tsx`:
  unit tests.
- `e2e_playwright/st_echarts_chart.py` and `st_echarts_chart_test.py`: E2E case.
- `e2e_playwright/print_layout.py` and `print_layout_test.py`: print bbox check
  (append only).
- `lib/streamlit/elements/echarts_chart.py`: `height` docstring (around
  lines 1348-1363) and the module comment at lines 84-88.
- `.claude/skills/understanding-streamlit-architecture/references/layout.md:81`:
  add ECharts to the list of elements that use `hasStretchHeightFallback()`
  (and dataframes, which are missing from that line).

## Test strategy

### Frontend unit tests (`EChartsChart.test.tsx`)

Add a `describe("stretch height floor")` block that follows the Vega test at
`ArrowVegaLiteChart.test.tsx:252-291`, with a `definiteHeightContext: IFlexContext`
(`hasDefiniteHeight: true`).

- With a stretch `heightConfig` and the default test `FlexContext` (no definite
  height), the root has `min-height: 21.875rem`.
- Inside `<FlexContext.Provider value={definiteHeightContext}>`, the root does
  not have `min-height: 21.875rem`. Also assert that the chart container still
  renders, as the positive check.
- With a pixel `heightConfig`, there is no floor, so this guards against a
  regression the other way.
- The root has no test id. `EChartsChart` returns `[table?, root]`, so with the
  table closed the root is `container.firstElementChild` from `render()`. You
  can instead add `data-testid="stEChartsChartRoot"` if that reads better.
  Either works; pick one.
- Do not unit-test the `@media print` rule. JSDOM does not evaluate media
  queries, and the GraphViz-style CSS-text check is brittle. Print is covered
  by E2E.

Run: `cd frontend && yarn test lib/src/components/elements/EChartsChart/EChartsChart.test.tsx`.

### E2E: `st_echarts_chart` (bbox, no new snapshots)

- Append at the end of `e2e_playwright/st_echarts_chart.py`, so existing
  snapshots do not shift:
  ```python
  # Stretch height in a bounded parent: a card in a two-row pixel grid cell.
  # The chart fills the card body instead of keeping its 350px default.
  with st.container(key="c_stretch_bounded"):
      bounded_grid = st.grid(3, row_height=150)
      with bounded_grid.cell(column_span=2, row_span=2):
          with st.card("Bounded card", key="stretch_bounded_card"):
              st.echarts_chart({...bar spec..., **_NO_ANIM}, height="stretch")
      bounded_grid.metric("A", "1", border=True, height="stretch")
      bounded_grid.metric("B", "2", border=True, height="stretch")
  ```
- Bump `_EXPECTED_CHART_COUNT` from 42 to 43 (`st_echarts_chart_test.py:34`).
- In `test_echarts_charts_render_without_errors`, which already checks the
  content-height floor (`c_stretch_height` >= 300px), add the bounded check on
  the same page load. Use `wait_until` to confirm that the chart's bottom is at
  or above the card's bottom (+1px) and its height is below 300px. That second
  condition is the must-NOT-happen check: no 350px floor in a bounded parent.
  Also check that the canvas is visible.
- Run: `make run-e2e-test st_echarts_chart_test.py`.

### E2E: print (bbox)

- Append at the end of `e2e_playwright/print_layout.py`:
  `st.container(horizontal=True, height=180, key="horizontal_stretch_echarts")`
  with a stretch `st.echarts_chart` and a short sibling, followed by
  `st.markdown("After the horizontal stretch ECharts chart")`.
- In `test_print_fits_metrics_and_stacks_chart_containers` (next to
  `horizontal_stretch_chart`, `print_layout_test.py:553-577`), assert that the
  ECharts chart is taller than 100px and ends above the following text.
- Appending is safe: every `to_have_count` in `print_layout_test.py` is
  scoped to a keyed container, and the only snapshot is an element snapshot of
  `chart_row_group`.
- Run: `make run-e2e-test print_layout_test.py`.

### Other checks

- `make check` before committing.
- `make frontend-knip` is not needed (no dependency changes).
- No Python behavior changes, so no Python unit tests.

## Docs

- `lib/streamlit/elements/echarts_chart.py` docstring for `height="stretch"`:
  it currently reads "matches the height of its content or the height of the
  parent container, whichever is larger". After the fix that is wrong in
  fixed-height parents. Align it with the `vega_charts.py:1068-1077` wording,
  for example: "expands to fill the available vertical space in its parent
  container... In a fixed-height container, or a stretch container that fills
  one, the chart keeps no minimum height and can shrink to zero when the other
  elements fill the container. Use an integer height to keep the chart visible
  there. Otherwise, the chart uses its default height (350 pixels at the default
  font size) and still grows to match a taller sibling."
- The module comment at `echarts_chart.py:84-88` says "``height="stretch"``
  uses the rem-based token as its CSS floor". Qualify it: "as its CSS floor in a
  parent without a definite height".
- The `st.grid` docstring (`layouts.py:1168-1179`) already describes the fixed
  behavior. Leave it unchanged.
- Bundled skill (`lib/streamlit/.agents/skills/developing-with-streamlit/references/layouts.md`):
  the bento recipe (lines 298-307) and the side-by-side guidance (line 293)
  already tell users to use `height="stretch"` in pixel rows, and nothing
  documents an ECharts workaround. No change is required.
- Optional follow-up, not in this PR: the bento example uses `st.line_chart`,
  while `SKILL.md:47` says to use ECharts for every dashboard chart. Once this
  fix ships, the example could switch to `st.echarts_chart`.

## QA

Recommended, because this is a user-facing layout change. Check in Chromium,
Firefox, and WebKit with `repro.py`:

- Bounded cases B1-B9: the chart fills the parent, does not overlap, and does
  not scroll.
- Content cases C1-C11: still 350px, and 500px next to a taller sibling.
- Fullscreen from a bounded card, and back.
- "Show data" table height inside a bounded card. It should now be the fitted
  height, not 350px.
- Runtime theme switch and window resize, including a narrow viewport where
  `st.grid` wraps columns.
- `st.skeleton(height="stretch")` in a pixel grid cell with a stretch ECharts
  chart.
- Print preview of a dashboard with a pixel-row grid and a fixed-height
  horizontal container.
- A dialog and the sidebar (content-height parents) keep the floor.

## Risks and open questions

- **Behavior change wording.** Existing apps with ECharts stretch charts in
  short fixed-height parents get shorter charts (fitted instead of 350px plus
  overflow or scroll). That is the documented `st.grid` contract and matches
  Vega, Plotly, and dataframes. Treat it as a `[fix]`, `change:bugfix`, and cite
  #17410 / #17662 as precedent. The AI reviewer has blocked visible behavior
  changes without a spec before. The PR description should point to the
  existing `st.grid` docstring promise, and the docstring update only aligns
  ECharts wording with Vega and Plotly.
- **Shrink to zero.** In a definite parent where siblings use all the height
  (Vega documents this as "can shrink to zero"), the ECharts box can reach 0px.
  The resize effect skips 0px sizes (`EChartsChart.tsx:689`), so a chart that
  was larger keeps its last canvas size, and that canvas paints outside the 0px
  box. It is rare, and Vega behaves the same apart from the stale canvas. Do
  not add handling unless QA shows it in a realistic layout.
- **Print floor precision.** The print floor uses `isInHorizontalLayout` as a
  proxy for "this row stacks in print". A horizontal row inside a fixed-height
  vertical container does not stack in print (`PRINT_STACKING_ROW` excludes
  it), so there a stretch ECharts chart prints with the 350px floor, as on
  `develop` today. Vega prints its rendered height (`contain: inline-size`).
  ECharts prints 350px instead, which is acceptable.
- **Nested definite stretch container.** A vertical stretch container inside a
  horizontal row that stacks in print would not get the print floor. That is
  an edge of an edge case; leave it.
