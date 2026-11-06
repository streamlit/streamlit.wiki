# Fix: named `{@column}` tooltip placeholders are empty for pie/funnel series

## Bug summary

`st.echarts_chart` expands `{@dimension}` / `{@[index]}` in tooltip `formatter`
strings (`tooltipFormatters.ts`). For pie and funnel series reading a dataset,
named placeholders render empty while index placeholders work.

## Reproduction

Dumped real ECharts 6.1.0 params (`seriesModel.getDataParams`) in Node with a
dataset shaped like a hydrated dataframe (`dimensions` + `sourceHeader: false`):

| series      | `params.dimensionNames`        | label `{@mrr}` |
| ----------- | ------------------------------ | -------------- |
| bar/scatter | `["industry", "mrr", ...]`     | 40.1           |
| pie         | `[]`                           | 40.1           |
| funnel      | `[]`                           | 40.1           |
| gauge       | `[]`                           | 40.1           |
| radar       | `[]`                           | 40.1           |
| boxplot     | `[]`                           | 40.1           |
| candlestick | `[]`                           | 40.1           |

## Root cause

ECharts fills `params.dimensionNames` from `data.userOutput`, whose full
dimension names come from a `SeriesDataSchema`. Series built through
`createSeriesDataSimply` (pie, funnel, gauge, radar, boxplot, candlestick, ...)
pass a plain dimension array, so the list is empty. ECharts' label code looks
the name up in the data store instead, so labels work. `readDimensionValue`
then calls `indexOf` on the empty list and reads `value[-1]`.

## Fix

When `params.dimensionNames` is empty, fall back to the dimension names the
option declares for the item's series:

- `series.dimensions` if set.
- Otherwise, if the series has no own `data`, its dataset (`datasetId`, else
  `datasetIndex`, default 0; index wins as in ECharts). Follow `filter` /
  `sort` transform datasets to their upstream (`fromDatasetIndex` /
  `fromDatasetId`, default 0) until one declares `dimensions`. Other
  transforms (e.g. `echarts:boxplot`) rename dimensions, so they give no names.
- Datasets come from the option variant, falling back to the chart option
  (`baseOption` or root) for timeline ticks and media overrides.

Hydrated dataframe datasets always declare `dimensions`, so every dataframe
case is covered. Not covered (documented, out of scope): inline header-row
datasets without `dimensions`, `seriesLayoutBy: "row"`.

For the top-level tooltip, the series is `option.series[params.seriesIndex]`.
For a series tooltip, it's that series.

## Files

- `frontend/lib/src/components/elements/EChartsChart/tooltipFormatters.ts`
- `frontend/lib/src/components/elements/EChartsChart/arrowDataset.ts` (export
  `getDimensionName`)
- `frontend/lib/src/components/elements/EChartsChart/tooltipFormatters.test.ts`
- `e2e_playwright/st_echarts_chart*.py` (pie tooltip with `{@name}`)

## Tests

- Unit: pie- and funnel-shaped params (empty `dimensionNames`) with
  top-level and series tooltips; `series.dimensions`; transform dataset;
  series with inline `data` does not use the dataset; non-empty
  `dimensionNames` stays authoritative.
- Unit: mount a real ECharts pie and funnel (SSR, Node) and feed
  `getDataParams` to the converted formatter.
- E2E: hover a pie slice and assert the tooltip text.

## QA

User-visible tooltip text, but a localized formatter change fully covered by
unit + E2E tests. QA subagent not needed beyond the E2E hover check.
