# Divergences from the Arrow transport tech spec (PR #16834)

1. **Proto field number.** `repeated ArrowNamedDataSet datasets = 8` (`Next ID: 9`). The spec
   says 7, but `optional string alt = 7` landed on `develop` after the spec was written.
2. **Error type.** A failed conversion raises `StreamlitDataframeConversionError` with
   `error_id="echarts-dataset-not-arrow-serializable"` (the spec uses a bare
   `StreamlitAPIException`). `lib/streamlit/AGENTS.md` prefers the specific subclass.
3. **Malformed pandas metadata on a `pyarrow.Table`.** Only the `pandas` schema key is dropped.
   The spec's `table.to_pandas()` fallback raises the same `JSONDecodeError`. Index fields are
   removed with `table.select` by position (not `drop_columns`, which needs pyarrow >= 14; the
   minimum supported is 10.0.1). Selecting by position keeps duplicate data field names so the
   duplicate-label check still reports them.
4. **Duplicate labels are checked twice.** `str(column)` before conversion (pyarrow raises a bare
   `ValueError` for exact duplicates) and Arrow field names after (`[1, "1"]`).
5. **Per-column converters.** `getCellConverter(type)` resolves the type classification once
   per column instead of a per-cell `cellToEChartsValue`. Same mapping table and branch order.
6. **ISO strings via `Date.prototype.toISOString`** instead of `moment.utc(...).format(...)`.
   Identical output for years 0000-9999, much cheaper per cell. Out-of-range values become
   `null`.
7. **Categorical value field keeps the parent field metadata**, so `pandas.interval` extension
   tags survive. `isIntervalType` now also accepts the `pandas.interval` extension name (it only
   matched `interval`), which fixes `pd.cut` labels (`"(0, 1]"` instead of a JSON object).
   `isPeriodType` has the same gap for categoricals of periods (follow-up, out of scope).
8. **Corrupt bytes detection.** Arrow JS reads bytes without a schema message as an empty table
   instead of throwing, so hydration checks for a schema before building the `Quiver`.
9. **Hydrate failures** use the existing spec-error alert (`stEChartsChartError`) instead of the
   overlay drawn over a live chart. They are detected in the same memo as JSON parse errors, and
   no ECharts instance or `setOption` happens with a placeholder.
10. **`Quiver.getDataColumnReader`.** The frontend perf gate in the spec triggered: per-cell
    `getCell` made hydration ~66 ms for 100k x 5 vs ~20 ms `JSON.parse` of the old records.
    A per-column reader brings it to ~21 ms.
11. **Shared LazyFrame helper.** `dataframe_util.collect_polars_lazyframe` is extracted from
    `convert_anything_to_arrow_bytes`. Its pandas fallback now reuses the collected frame, so a
    LazyFrame is no longer collected (and captioned) twice when the Polars fast path fails.
12. **Time of day as text.** Time columns become the `HH:mm:ss[.SSS]` text `st.dataframe` shows
    (close to the old `to_json` output `"08:30:00"`), not `convertTimeToDate(...).valueOf()`.
    Epoch milliseconds on 1970-01-01 would be shifted into the browser timezone on a time axis
    (the same problem the spec avoids for datetimes) and unreadable on a category axis.
13. **Data viewer dataset.** "Show data" shows the first dataset the option uses in the order
    option, `baseOption`, timeline `options[i]`, then `media[*].option` overrides, rather than the
    first proto entry (Python's walk lists a top-level `media` override before `baseOption`).
    A timeline chart shows the first tick's frame even when another tick is selected (follow-up:
    track `timelinechanged`).
14. **Added beyond the spec.** A "Show data" toolbar action (first Arrow dataset in
    `ReadOnlyGrid`, "Show chart" to return). Unlike Vega, the ECharts instance stays mounted and
    is hidden with `display: none`, so zoom/legend/timeline state survives and the entry
    animation does not replay.
