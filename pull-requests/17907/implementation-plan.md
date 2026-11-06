# Fix: Streamlit ECharts theme recolors every visualMap

## Bug summary
With `theme="streamlit"`, `st.echarts_chart` sets `visualMap.inRange.color` in
the ECharts theme. ECharts deep-merges component theme options into each
visualMap, so:
- a visualMap that maps only `symbolSize` (or opacity, symbol, ...) also gets a
  color mapping, collapsing categorical series colors into one gradient;
- legacy `visualMap.color` is ignored, because `completeVisualOption` only uses
  it when `inRange` is absent, and the theme always supplies `inRange`.

Repro app: `work-tmp/debug/echarts_visualmap_repro.py`.

## Root cause
`CustomTheme.ts` `visualMap: { inRange: { color: chartSequentialColors } }`.

ECharts 6.1.0 `VisualMapModel.completeVisualOption` (completeSingle):
1. if `visualMap.color` is an array and no `inRange` → `inRange.color = color.reversed`
2. otherwise `inRange ||= { color: ecModel.get("gradientColor") }`

## Fix
Drop `inRange` from the theme's `visualMap` block and set the root theme key
`gradientColor: [...chartSequentialColors]`.

Verified in ECharts source:
- `GlobalModel.resetOption` → `mergeTheme(baseOption, theme)` copies non-component
  root keys (gradientColor is not a component) into the option before
  `globalDefault` (which only fills missing keys), so `ecModel.get("gradientColor")`
  returns the theme value.
- `gradientColor` is read only in `VisualMapModel.completeVisualOption` (grep of
  `node_modules/echarts/lib`), so no other chart is affected.
- `PiecewiseModel.completeVisualOption` only fills visual types already present,
  then calls the base `completeVisualOption`, so piecewise maps without per-piece
  colors also fall back to gradientColor.

A spec's own root `gradientColor` is index-merged with the theme's by ECharts'
`merge` (tail filled from the theme), so `withSpecGradientColor` copies it onto
each visualMap that would fall back to it (no `inRange`, no `color`). Keeping
Streamlit's palette on the theme keeps the in-place light/dark `setTheme`
retint working.

## Follow-up: vertical visualMap margins
Reported during review: `buildDefaultGrid` tightens `grid.left` to
`spacing.sm`, so ECharts' default bottom-left vertical visualMap overlapped the
y-axis labels and the plot. Options considered: leave the margin to ECharts
(15%, too narrow for piece labels), move the map to the right, measure after
render (second layout pass), or estimate. Chosen: estimate.

`verticalVisualMapRoom` widens grid.left/right for vertical visualMaps that are
unpositioned or offset in pixels from an edge, by padding + bar/piece symbol +
labels (piece labels with ECharts' auto precision, calculable handle values
using the 120% handle geometry, end `text`, which also hides piece labels) at
~0.55em per character. Spec `grid.left/right` wins.

## Files
- `frontend/lib/src/components/elements/EChartsChart/CustomTheme.ts`
- `frontend/lib/src/components/elements/EChartsChart/CustomTheme.test.ts`
- `e2e_playwright/st_echarts_chart.py`, `e2e_playwright/st_echarts_chart_test.py`

## Tests
- Unit: update theme-shape test (gradientColor instead of inRange.color).
- Unit (real ECharts instance via existing `renderThemed` harness), resolved
  visualMap `option.inRange` / `target.inRange`:
  - no inRange/color → sequential palette (continuous + piecewise, light + dark)
  - inRange with only symbolSize → no color in inRange
  - legacy `color` → author colors (reversed, per ECharts)
  - explicit `inRange.color` → author colors
- E2E: add size-only multi-series scatter to `st_echarts_chart.py`, snapshot in
  `test_themed_snapshots` (light + dark), bump `_EXPECTED_CHART_COUNT`.

## QA
User-visible chart coloring change → light QA: re-run repro, compare screenshots.
