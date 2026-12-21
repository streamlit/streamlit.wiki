# Selectable ECharts heatmaps highlight a whole column — research and plan

Phase 1 output. Develop at `d69b1e3454`, ECharts 6.1.0 (`frontend/node_modules/echarts`), production
frontend build in `lib/streamlit/static`.

## Decision

**Early exit from an automatic code fix.** Recommend a short docs note instead (optional, small
docs PR). If the team wants Streamlit to fix it automatically, treat that as a product decision
(see "Product option" below): every automatic fix changes visible text (tooltips, `{b}`, `{c}`,
ARIA). Adding a dataset dimension can also blank the chart or recolor it.

Why:

1. The handoff's root cause is incomplete. Items aren't named after the x category only for
   dataset sources. ECharts does it for **every** cartesian series on a category axis that has no
   `encode.itemName`, inline `series.data` and explicit `encode` included
   (`injectOrdinalMeta`, `chart/helper/createSeriesData.js:78-100`). A dataset-only fix leaves
   inline-data heatmaps, which ECharts' own examples use, broken.
2. Upstream ECharts treats same-name grouping as intended: "Data/series with the same name are
   expected to be focused/blurred at the same time" (Ovilia on
   [apache/echarts#18835](https://github.com/apache/echarts/pull/18835)). The `getId || getName`
   PR has been open since 2023, and a reviewer called checking id before name "not correct". The
   bug report [apache/echarts#14230](https://github.com/apache/echarts/issues/14230) (open since
   2021, `bug`/`pending`) got the maintainer answer: "assign a unique name for each cell data item."
3. Every candidate fix has visible side effects (table below). The handoff's unique-row-id
   proposal also recolors the heatmap and changes the tooltip value unless more workarounds are
   stacked on top. That fails "Keep fixes proportionate".
4. The author-side workaround is short and fully under the author's control (measured below).

The bug is **worse than cosmetic**, though. That matters for how loudly to document it:

- After one click, every cell in the column renders as selected. ECharts' click handler
  dispatches `unselect` when the clicked element is already drawn selected
  (`core/echarts.js:1652-1667`). So clicking a second cell in the same column **clears** the
  selection, and `data_indices` becomes `[]`.
- With `selectedMode: "multiple"`, two cells in the same column can never be selected together.
- The same happens for scatter points on a category axis (strip/dot plots) and for line/bar
  series with repeated categories.

## Reproduction (real Streamlit app, light theme)

- App: `work-tmp/research-heatmap-select/repro_app.py`. It uses a pandas DataFrame in
  `dataset.source` (columns `day`, `slot`, `visits`; 4 days × 3 slots), x/y category axes,
  `visualMap`, `selectedMode` single/multiple, `on_select="rerun"` and `renderer="svg"`, and
  prints `event["selection"]["selected"]` under each chart.
- Driver: `work-tmp/research-heatmap-select/drive_repro.py 8951 today`. It runs real mouse clicks
  on Tue/Noon, then Tue/Morning (same column), then Wed/Morning. It hovers Tue/Noon for the
  tooltip, reads ARIA, and counts cells drawn with the select border (`rgb(47,45,43)` stroke minus
  the 2 axis lines). Raw output: `today_results.json`.
- Server: `uv run streamlit run work-tmp/research-heatmap-select/repro_app.py --server.port 8951
  --server.headless true --global.developmentMode=false`. Log `server_8951.log` shows
  `Local URL: http://localhost:8951`.

| Chart (selectedMode) | Click Tue/Noon | Click Tue/Morning | Click Wed/Morning |
| --- | --- | --- | --- |
| 0 today (single) | 3 cells outlined, `[4]` | 0 outlined, `[]` | 3 outlined, `[6]` |
| 1 today (multiple) | 3, `[4]` | 0, `[]` | 3, `[6]` |
| 10 inline `series.data`, no dataset (single) | 3, `[4]` | 0, `[]` | 3, `[6]` |
| 12 strip plot: scatter, category x, DataFrame (multiple); clicks A/3, A/5, B/2 | 3 points, `[0]` | 0, `[]` | 2, `[3]` |

Screenshots (all paths are under `work-tmp/research-heatmap-select/`):

- `today_today_single_1.png`: whole Tue column outlined after one click.
- `today_today_multiple_2.png`: nothing selected after the second click in the same column.
- `today_inline_1.png`: inline data, same bug.
- `today_strip_1.png`: all three "A" points outlined.

Pure-ECharts confirmation: `probe_echarts.py` loads `frontend/node_modules/echarts/dist/echarts.js`
in `probe.html` and writes `probe_results.json`. It shows the same results for
`dataset_noencode`, `dataset_encode` and `inline`, in single and multiple mode. A scatter on value
axes (no category) and bars with unique categories are unaffected.

## Root cause (ECharts 6.1.0 source)

- Selection key: `getSelectionKey` returns `data.getName(i) || data.getId(i)`
  (`lib/model/Series.js:57-59`). `_innerSelect`, `unselect` and `isSelected` key `selectedMap` and
  `_selectedDataIndicesMap` by it (`Series.js:395-412, 435-441, 458-486`).
  `getSelectedDataIndices` (`Series.js:420-434`) returns the clicked raw index per key, which is
  why `data_indices` is right after the first click.
- Item naming: `injectOrdinalMeta` (`chart/helper/createSeriesData.js:78-100`) sets
  `otherDims.itemName = 0` on the first category-axis dimension whenever no dimension has an
  `itemName` encode. This runs for dataset and inline data alike, and regardless of a user
  `encode`. The handoff's `makeSeriesEncodeForAxisCoordSys` (`data/helper/sourceHelper.js:76-148`)
  is only the encode *defaulter*. It is skipped as soon as the series sets `encode`
  (`data/helper/createDimensions.js:86-89`), yet the bug persists with `encode`.
  `SeriesData.getName` then reads the category (`data/SeriesData.js:472-482`).
- `encode.itemId` doesn't help: the name wins over the id. Measured with the `item_id` variant:
  ids `0..8` are unique, and the column is still highlighted.
- Click path: `core/echarts.js:1652-1667` dispatches `select` or `unselect` based on
  `dispatcher.selected`, the element's *drawn* state. A column-mate that is drawn selected
  therefore turns the click into `unselect`.
- Streamlit adds nothing here. `normalizeNativeSelection` (`selectionModel.ts:318`) passes
  ECharts' `selected` snapshot through for non-graph series. `buildSelectedGroups`
  (`selectionModel.ts:448`) sorts it into `data_indices`. `dispatchPointSelection`
  (`useEChartsSelections.ts:240-258`) re-applies selections by `dataIndex`, which ECharts again
  keys by name.

## Side effects of candidate fixes (measured)

Previewed without code changes by editing the DataFrame/spec in the repro app. Hover target is
Tue/Noon (visits = 7).

| What | Today | A: unique row id as `encode.itemName` (handoff), appended last | A + `visualMap.dimension` pinned | B: composite `"Tue, Noon"`, appended last | B + `visualMap.dimension` pinned | B, column placed before `visits` | C: inline `{name, value}` items (upstream workaround) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cells outlined per click | whole column | 1 | 1 | **chart blank** | 1 | 1 | 1 |
| Clicks Tue/Noon, Tue/Morning, Wed/Morning (multiple) | `[4]`, `[]`, `[6]` | (single) `[4]`, `[3]`, `[6]` | (single) same | nothing clickable | `[4]`, `[3,4]`, `[3,4,6]` | same | (single) `[4]`, `[3]`, `[6]` |
| Cell colors | by `visits` | **by row id** (`today_unique_row_0.png`) | by `visits` | **none drawn** (`today_composite_last_0.png`) | by `visits` | by `visits` | by value |
| Default tooltip | `Tue │ 7` | **`4 │ 4`** (name and value both the id) | **`4 │ 4`** | — | `Tue, Noon │ 7` | `Tue, Noon │ 7` | `Tue, Noon │ 7` |
| `{b}` label | `Tue` | `4` | `4` | — | `Tue, Noon` | `Tue, Noon` | `Tue, Noon` |
| `"{b}: {c}"` tooltip (Streamlit template expansion) | `Tue: Tue,Noon,7` | `4: Tue,Noon,7,4` | same | — | `Tue, Noon: Tue,Noon,7,Tue, Noon` | — | — |
| ARIA item text | `the data for Tue is 1, 1, 7` | `the data for 4 is 1, 1, 7, 4` | same | — | `… for Tue, Noon is 1, 1, 7, Tue, Noon` | `… for Tue, Noon is 1, 1, Tue, Noon, 7` | `… for Tue, Noon is 1, 1, 7` |
| `click` event `params.name` (pure probe) | `b` | `4` | `4` | — | `b, r2` | `b, r2` | — |
| Future `names` payload ([streamlit#17836](https://github.com/streamlit/streamlit/issues/17836) proposes `getName`) | x category | synthetic id | synthetic id | — | `x, y` | `x, y` | `x, y` |
| Show data / agent API | DataFrame | unaffected if added after Arrow conversion (see below) | same | same | same | same | n/a |

Why A and B misbehave when a dimension is appended:

- `visualMap` without `dimension` reads the **last** non-calculation dimension
  (`component/visualMap/VisualMapModel.js:262-276`). An appended numeric-string id recolors cells
  by row. An appended string name maps to nothing, so no cell is drawn.
- A heatmap creates its data with `generateCoord: 'value'` (`chart/heatmap/HeatmapSeries.js:56-60`),
  so the first unencoded dimension becomes a non-extra `value0` coordinate
  (`data/helper/createDimensions.js:213-238`). A numeric id is then "label friendly" and becomes
  the defaulted label/tooltip dimension (`data/helper/dimensionHelper.js:93-142`). That is why the
  tooltip shows `4 │ 4` even with the visualMap pinned. String names are ordinal and don't
  displace `visits`.
- `{c}` and ARIA print the whole dataset row, so any appended dimension shows up in them.
- A dataset is shared by every series that reads it. Adding a dimension for one heatmap changes
  the dimension count, `visualMap` default and `generateCoord` result for the others too. Avoiding
  that would mean cloning the dataset per series.

Other ideas checked:

- **Select by something other than name.** Not available. `dispatchAction({type: "select",
  dataIndex})` still marks 3 of 9 cells (probe P8 and `probe_echarts.py`), and `encode.itemId`
  doesn't change the key. ECharts has no option that changes `getSelectionKey`.
- **A name unique per cell that still displays like today.** Two ways:
  - Invisible suffixes (zero-width characters): a hack, and they would still leak into `{b}`,
    ARIA, copy/paste and #17836.
  - An empty-valued `itemName` dimension: the name is `''`, so the key falls back to the unique
    id. The tooltip then loses its name (`Tue │ 7` becomes `7`), and the dimension side effects
    above still apply.
- **Patching `SeriesModel.prototype.isSelected/_innerSelect`** through `echarts.SeriesModel`:
  global monkey-patching of library internals. Rejected.
- **Only while `selectedMode` is set.** This limits the blast radius, but turning on selection
  would then change tooltips and labels. It still needs every mitigation above.
- **Composite "x, y" name (B).** Reads *better* than today in the default tooltip (today's
  tooltip never names the row) and in ARIA. It is still a visible change of `{b}` meaning and of
  `params.name`. It needs either a per-series dataset clone plus `visualMap.dimension` pinning,
  or inserting the column before the last dimension, which shifts index-based `encode`,
  `visualMap.dimension` and `{@[n]}`. Inline data would need separate handling: wrap items as
  `{name, value}` and resolve category labels from axis data or indices.

## Scope

The cause is generic to category-axis series without a unique item name, not heatmap-specific:

- Heatmap (dataset or inline), any selectedMode: affected.
- Scatter on a category axis (strip/dot plot), dataset or inline: affected (`today_strip_*.png`,
  probe `scatter_category_*`).
- Line/bar with repeated categories in one series: affected (probe `*_dup_category_dataset`).
  Overlapping bars are degenerate anyway.
- Bars/lines with unique categories, value-axis scatter, and long-format data split per series by
  transform: unaffected.

So an automatic fix would have to be generic, which multiplies the side effects above. This is
another reason to document rather than rewrite names.

## Data flow (for any future fix)

- Hydration: `hydrateArrowDatasetSources` (`EChartsChart/arrowDataset.ts:506-581`) replaces each
  `{"name": hash}` placeholder with rows from `getRows`, after `JSON.parse` in
  `EChartsChart.tsx:353-384`. It also sets `dimensions` and `sourceHeader: false`. This is where
  an extra dimension could be appended.
- Show data: `dataViewData` is the parsed `Quiver` (`arrowDataset.ts:580`), not the hydrated rows.
  A dimension appended to rows never reaches Show data.
- Agent API: built on the backend from the Arrow datasets
  (`lib/streamlit/runtime/agent/protocol.py`, `spec` describes `dataset.source` as a placeholder).
  Frontend row changes cannot leak there.
- `data_indices`: ECharts' raw indices from `getSelectedDataIndices`, via `selectchanged`
  (`useEChartsSelections.ts:940`), `normalizeNativeSelection`, and `buildSelectionState`
  (`selectionModel.ts:511`). They are unaffected by extra dimensions.

## Recommended follow-up (docs only, optional)

This is the proportionate fix. It's small and needs no tests beyond `make check` (ruff formats
Python blocks in Markdown).

1. `lib/streamlit/elements/echarts_chart.py`, the `on_select` parameter docstring, after the
   `selectedMode` sentence. Proposed text: "ECharts selects items by name, and items on a category
   axis are named after their category. In heatmaps and category-axis scatter plots, many items
   share a name, so they're selected together. Give each item a unique name by adding a column
   and setting `encode.itemName`. Set `visualMap.dimension` to your value column, because a
   `visualMap` reads the last column by default."
2. `lib/streamlit/.agents/skills/developing-with-streamlit/references/charts.md`, selections
   section. Add a short heatmap example:
   `df["cell"] = df["day"] + ", " + df["slot"]`, `encode.itemName: "cell"`,
   `visualMap.dimension: "visits"`.

Before publishing, check both against the measured behavior: chart 5 (`today_composite_pinned_*`)
and chart 6 (`today_composite_before_value_*`) are the verified workaround. Optionally, reply on
apache/echarts#14230 or #18835 with the generic-scope finding.

## Product option (only if the team wants an automatic fix)

This is a product decision because it changes `{b}`, `params.name`, the default tooltip and ARIA
for affected charts. Minimum viable shape: heatmaps only, both axes category, `selectedMode` set,
no `encode.itemName`, and `on_select` active.

- **Frontend, new helper module** `EChartsChart/uniqueItemNames.ts`, called from
  `EChartsChart.tsx` after `hydrateArrowDatasetSources`. Keep it out of shared code.
  - For each qualifying series on a hydrated dataset:
    - Clone the dataset entry into a new `dataset[]` slot and point the series' `datasetIndex` at
      it.
    - Append an ordinal `{name: "__st_item_name", type: "ordinal"}` dimension whose values are
      `"<x>, <y>"`.
    - Set `encode.itemName`.
    - If any `visualMap` targeting the series has no `dimension`, pin it to the previous last
      dimension.
  - Inline data: wrap array items as `{name, value}` using the axis `data` labels.
  - Bail out on transforms, `seriesLayoutBy: "row"`, timeline/media variants, and author
    `dimensions` with types.
- Unit tests (`uniqueItemNames.test.ts`): the qualifying and non-qualifying matrix, shared-dataset
  isolation, visualMap pinning, inline wrapping, `{@[n]}` indices unchanged, and Show data
  `Quiver` unchanged.
- E2E: append at the END of `e2e_playwright/st_echarts_chart.py` a selectable dataset heatmap.
  In `st_echarts_chart_test.py`, click two cells in one column and assert `data_indices == [3, 4]`
  in multiple mode, plus one themed snapshot.
- QA: warranted. The change touches tooltips, labels, ARIA and visualMap in many spec shapes.

This is several hundred lines with many bail-outs for a behavior upstream considers intended,
which is why the recommendation is the docs note.

## Files in this work dir

- `repro_app.py`, `drive_repro.py`, `today_results.json`, `today_*.png`: Streamlit repro and
  previews.
- `probe.html`, `probe_echarts.py`, `probe_results.json`: pure ECharts 6.1.0 matrix (heatmap
  variants, scope series, single and multiple).
- `probe_composite_empty.py`: shows that pure ECharts draws the composite variant when the last
  dimension is numeric, which isolates the visualMap-last-dimension cause.
- `debug_console.py`: console and error capture (no errors were logged).
