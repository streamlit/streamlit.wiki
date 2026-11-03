# PR #17846: lazy-load the chart "Show data" grid, implementation notes

> Agent-generated, not human-reviewed.

## Problem

`EChartsChart.tsx` and `ArrowVegaLiteChart.tsx` imported `ReadOnlyGrid` statically. Rolldown placed
`ReadOnlyGrid` and small shared helpers into the shared `downloadDataUrl.*.js` chunk, which then
imports `DataFrame.*.js`. So every chart page eagerly loaded the DataFrame chunk and its
dependencies (glide-data-grid, the vega chunk for ECharts, moment-timezone formatting, react-json-view)
for a view that opens only after a "Show data" click.

## Root cause

The static import makes `DataFrame.*.js` part of each chart chunk's static-import closure.

## Change

- `widgets/DataFrame/LazyReadOnlyGrid.tsx` (new): `React.lazy` around `ReadOnlyGrid` (same named-export
  pattern as `MermaidChart` in `StreamlitMarkdown.tsx`), its own `Suspense` boundary with a
  `SquareSkeleton data-testid="stSkeleton"` fallback sized to the grid's `height` prop, and
  `preloadReadOnlyGrid()`.
  - The boundary has to be local: otherwise the suspend bubbles to `ElementContainer`'s Suspense and
    swaps the whole chart for a 2.5rem skeleton (Vega would also re-run its view creation).
  - An `ErrorBoundary` around it (added after review) keeps a failed chunk load (stale deploy, network) in
    the data-view slot. Without it the element-level boundary replaces the chart and, in fullscreen,
    unmounts the fullscreen wrapper while `body` stays `overflow: hidden`.
- `ToolbarAction` gets an optional `onPreload`, wired to `onPointerEnter`/`onFocus` on its wrapper div.
  Both charts pass `preloadReadOnlyGrid` on "Show data".
- `ReadOnlyGridProps` is exported for the wrapper's type.

## Verification

- Bundle (production build, [`verification/bundle_closure.py`](verification/bundle_closure.py)), JS loaded eagerly beyond the app entry:
  - ECharts: 3.70 MB → 2.21 MB; Vega/Altair/native charts: 2.56 MB → 1.06 MB.
  - Neither chart chunk (nor `downloadDataUrl.*.js`) statically imports `DataFrame.*.js` anymore;
    `ReadOnlyGrid.*.js` (1 kB) exists and statically imports `DataFrame.*.js`.
- Browser check ([`verification/lazy_grid_check.py`](verification/lazy_grid_check.py) with [`lazy_grid_app.py`](verification/lazy_grid_app.py), cold cache, grid chunk delayed 1.5 s):
  - No grid chunk requested on page load; hover or focus on "Show data" requests it before the click.
  - Skeleton box height == grid box height (350 px default, 420 px stretch); "Show chart" restores the chart.
- Unit tests: Toolbar `onPreload` (hover/focus), `LazyReadOnlyGrid` (skeleton height while loading, grid
  after, preload), chart tests assert the grid is absent before the click.
- E2E: `st_echarts_chart_test.py`, `st_altair_chart_test.py`, `st_line_chart_test.py`,
  `config/dataframe_disable_export_test.py` pass locally (snapshots only "missing" on darwin; CI compares linux).

## Test notes

- With a `vi.mock(..., async importOriginal => ...)` on `ReadOnlyGrid`, the `React.lazy` import got the
  real module when the hover preload's import ran first. The ECharts test now mocks the statically
  imported `LazyReadOnlyGrid` wrapper to record grid props instead.

## Related candidates (not changed)

- `DataFrame/menus/StatisticsMenu` → `StatisticsChart` statically imports vega-embed (~790 kB); only used from
  the column menu's Statistics submenu. It's why DataFrame pages load the vega chunk.
- `shared/BaseColorPicker` statically imports `react-color` (~110 kB chunk), shown only in an open popover.
- `DataFrame/columns/cells/JsonViewer` → react-json-view (~111 kB), only in the JSON cell overlay.
- `elements/Metric` imports vega-embed eagerly, but only uses it when `chart_data` is set (conditional, not click-only).

## QA

User-visible but narrow; covered by the targeted browser check above instead of a full QA run.
