# Plan: tree-structured ECharts selections report shifted `data_indices` (#18513)

## Repro

`repro_app.py`, driven by a Playwright script with real clicks. ECharts' own
tooltip gives the true name of each clicked node.

| Clicked | Chart | Reported | Correct |
| --- | --- | --- | --- |
| Alpha / Beta / Gamma | treemap, sunburst (flat) | 1 / 2 / 3 | 0 / 1 / 2 |
| Alpha / Beta / Gamma | pie | 0 / 1 / 2 | 0 / 1 / 2 |
| Only | tree (one item) | 1 | 0 |
| A, A1, A2, B, B1, B2 | nested treemap (leaves only), sunburst | 1..6 | 0..5 |
| Root, A, A1, A2, B, B1, B2 | nested tree | 1..7 | 0..6 |
| any | treemap, `selectedMode: "series"`, 3 items | 0, 1, 2, 3 | 0, 1, 2 |

## Root cause

`TreeSeries`, `TreemapSeries`, and `SunburstSeries` wrap `series.data` in a virtual root
and pass it to `Tree.createTree`, which numbers nodes depth-first, parent before
children. The root takes index 0, so every real item is one higher.
`buildSelectedGroups` in `selectionModel.ts` publishes those indices unchanged. These
are the only three series types that call `createTree`. Not a regression: it has worked
this way since `on_select` was added in #16786 (released in 1.67.0).

## Fix

- `frontend/lib/src/components/elements/EChartsChart/selectionModel.ts`: in
  `buildSelectedGroups`, when the series type is `tree`, `treemap`, or `sunburst`,
  subtract 1 from each index and drop the root. Filter before the empty-group check, so
  a group holding only the root is not reported.
- Keep raw indices in `latestNativeSelection` and the persisted `selectedPoints`.
  `dispatchPointSelection` sends them back to ECharts, so restore and clear need no change.
- Nested items keep depth-first numbering. For flat data that equals the `series.data`
  position. Names or paths in the selection belong to #17836.
- Docs: `EChartsSelectionState` docstring in `lib/streamlit/elements/echarts_chart.py`,
  and the `data_indices` bullet in
  `lib/streamlit/.agents/skills/developing-with-streamlit/references/charts.md`.

`resolveSelectionOption` already returns the active media/timeline variant, so the series
type is the one ECharts used.

## Tests

- `selectionModel.test.ts`: flat and nested for all three types, `"series"` mode (root
  dropped), root-only selection gives no group, and pie unchanged in a mixed chart.
- `EChartsSelectionIndices.test.ts`: pin the upstream contract (virtual root at 0,
  depth-first order) with real ECharts for all three types.
- `useEChartsSelections.test.ts`: public value is shifted while the persisted and
  restored indices stay raw.
- E2E: append a treemap with `on_select` at the end of `st_echarts_chart.py`. Click an
  item, check the index, rerun, and check that it stays selected and toggles off.

## QA

Warranted: the change is user-visible. Rerun the click script on the fix and compare.

## Risk

Apps on 1.67+ that already subtract 1 will be off by one the other way and must drop the
workaround. Call this out in the PR description.
