# Implementation plan: Arrow transport for `st.echarts_chart` datasets + "Show data" viewer

Branch: `feature/echarts-arrow-datasets` (worktree `distributed-enchanting-fiddle`).
Inputs: tech spec `work-tmp/echarts-arrow/tech-spec.md` (spec PR #16834), product spec
`specs/2026-07-06-echarts-chart/product-spec.md`.

## 1. Requirements summary

1. **Wire format.** Dataframe-like `dataset.source` values (top-level option, `baseOption`,
   timeline `options[i]`, and `media[*].option` of each, single dataset or list/tuple of
   datasets) ship as Arrow IPC on a new `EChartsChart.datasets` field
   (`repeated ArrowNamedDataSet datasets = 8`, `has_name = true`, `data.styler` unset).
   The spec keeps `{"name": "<calc_hash(data_bytes)>"}` in place of the frame. Identical
   frames share one entry. Non-dataframe sources (records, 2D arrays, keyed columns) and
   JSON-string / pyecharts inputs stay inline. No Vega-style top-level `data` field.
2. **Python conversion.** No pandas index on the wire or in `dimensions` (named index,
   unnamed non-range index, MultiIndex rows, and a `pyarrow.Table` from
   `pa.Table.from_pandas`). `dimensions` (when the user omitted it) = Arrow **data field
   names**. Duplicate labels still raise `echarts-dataset-duplicate-columns`. A failed
   conversion raises with a new dataset error id (replaces
   `echarts-dataset-not-json-serializable`). `series.data` dataframes still raise
   `echarts-spec-not-json-serializable` and mention `dataset.source`.
3. **Frontend hydration.** In the `element.spec`-keyed parse memo (not `preparedOption`),
   replace `source` iff it is exactly `{name: <string>}` and the string matches a proto
   dataset name. Matched name with missing/corrupt bytes → in-chart error, never
   `setOption` with the placeholder. Unmatched `{name: "Matcha"}` stays inline with no
   error. Unrelated reruns (same spec, new `datasets` proto object) must keep skipping
   `setOption`.
4. **Cell mapping** (tech spec `cellToEChartsValue` table): floats finite→number else
   `null`; ints/bigints→`Number`; decimal→`Number(format(...))`; bool; string;
   categorical → reclassify by dictionary value type; naive datetime → ISO
   `YYYY-MM-DDTHH:mm:ss.SSS` (no `Z`); tz-aware → same + `Z`; date → `YYYY-MM-DD`;
   time → `convertTimeToDate(...).valueOf()`; duration → milliseconds via new
   `convertDurationToMilliseconds`; period/interval/struct/map/bytes/other → `format()`;
   list → plain JS array via `vector.get(i)`. Data columns only (skip index columns).
   Row keys = `contentType.arrowField.name`.
5. **"Show data" toolbar action** (TableChart icon), shown only when the element has an
   Arrow dataset that parsed. Shows the **first** proto dataset in `ReadOnlyGrid` with a
   "Show chart" (InsertChart) action, `labelContext` / `alt` handled like Vega.
6. **Docs/specs.** Docstring wording, product-spec paragraph (Arrow transport + dtype
   mapping) and Toolbar actions table row.
7. **Perf check** (required on the PR): 100k rows × 5 numeric columns, backend payload
   build time + transferred size before/after; browser hydration time.

## 2. Relevant existing code (file:line)

### Python
- `lib/streamlit/elements/echarts_chart.py`
  - `_dataframe_to_records` 204-239 (to be deleted; owns the old error id at 237).
  - `_convert_single_dataset` 242-260 (dup-label check + `dimensions` default).
  - `_iter_sequence_entries` 263, `_iter_media_options` 276, `_iter_option_variants`
    285-301 (walk order: option, its media, `baseOption`, its media, `options[i]`, their
    media).
  - `_convert_datasets_in_variant` 401-409, `_convert_dataset_sources` 412-422.
  - `_copy_option_for_normalization` 425-446 (keeps dataframe `source` by reference —
    unchanged).
  - `_normalize_spec` 449-482 (calls `_validate_supported_features` then
    `_convert_dataset_sources`), `_serialize_option` 485-503.
  - Docstring: `spec` param text 646-649, Example 2 lead-in 765-766.
  - Proto fill 882-893, `agent_spec.element(...)` 923-927 (reports only key/alt).
- `lib/streamlit/elements/vega_charts.py`
  - `from streamlit.util import ReadOnlyAttributeDictionary, calc_hash` 78.
  - `_marshall_chart_data` 434-497: `dataset = proto.datasets.add(); dataset.name = name;
    dataset.has_name = True; dataset.data.data = ...` 456-471.
  - `_to_arrow_dataset` 2863-2882 (`calc_hash(str(data_bytes))` — do **not** copy).
  - `named_datasets=[dataset.name for dataset in vega_lite_proto.datasets]` 2768 (future
    `on_select` identity).
- `lib/streamlit/components/v2/bidi_component/serialization.py:68-73` — hashes Arrow bytes
  directly with `calc_hash(arrow_bytes)` (the pattern to follow).
- `lib/streamlit/util.py:87` `calc_hash(s: bytes | str) -> str` (FIPS-sanctioned).
- `lib/streamlit/dataframe_util.py` (actual names verified)
  - `_MAX_UNEVALUATED_DF_ROWS = 10000` (68) — private; also read cross-module by
    `dataframe/lazy_df_source.py:52`.
  - `is_dataframe_like(obj)` 315 (includes POLARS_LAZYFRAME/SERIES, PYARROW_TABLE/ARRAY,
    PANDAS_STYLER, COLUMN_SERIES_MAPPING, NUMPY_*, Snowpark, …; **not** list of records,
    2D lists, dict of lists — verified).
  - `is_polars_dataframe` 437, `is_polars_series` 452, `is_polars_lazyframe` 457.
  - `convert_anything_to_pandas_df(data, max_unevaluated_rows=..., ensure_copy=False)` 567;
    its LazyFrame branch 620-628 (uses `limit(max)` + `==` check) and the other
    unevaluated branches (Dask/Modin/PySpark/Snowpark/DuckDB/cursor) already truncate and
    caption internally.
  - `convert_arrow_table_to_arrow_bytes(table)` 900 (only downcasts `large_list`).
  - `get_arrow_conversion_errors()` 917 (`ArrowTypeError, ArrowInvalid,
    ArrowNotImplementedError, OverflowError`).
  - `convert_pandas_df_to_arrow_table(df, *, preserve_index=None)` 933 (auto-fix retry via
    `fix_arrow_incompatible_column_types`; raises `StreamlitDataframeConversionError`).
  - `convert_pandas_df_to_arrow_bytes(df, *, downcast_large_types=False)` 981 (always
    `preserve_index=None` — do not use).
  - `convert_arrow_bytes_to_pandas_df(source)` 1013 (handy in tests).
  - `_show_data_information(msg)` 1036 (private caption helper).
  - `_convert_polars_to_arrow_bytes(data)` 1045.
  - `convert_anything_to_arrow_bytes(data, max_unevaluated_rows=...)` 1054; LazyFrame
    block 1108-1123 (`limit(max+1)`, accurate truncation detection + caption, then
    fall-through to pandas on failure — note the fall-through re-collects the original
    LazyFrame).
  - `fix_arrow_incompatible_column_types` 1295.
- `lib/streamlit/errors.py:104` `StreamlitDataframeConversionError(StreamlitAPIException)`
  (accepts `error_id=`); telemetry label `"<Type>:<error_id>"` in
  `runtime/metrics_util.py:560-609`.
- `lib/tests/streamlit/errors_test.py:156-185` — only enforces kebab-case and that bare
  `StreamlitAPIException(...)` passes `error_id`; there is **no** id inventory to update.
- `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py:127-131` — `spec` is
  `_CONTENT` (omitted). No change.
- AppTest: no `echarts_chart` node; it is an `UnknownElement`
  (`testing/v1/element_tree.py:493-515`). No change needed.

### Frontend
- `frontend/lib/src/components/elements/EChartsChart/EChartsChart.tsx`
  - parse memo 224-244 (`[element.spec]`), `preparedOption` 269-294,
    `hasBeenSized` latch 311-316, create/dispose effect 325-356 (deps
    `[containerRef, rendererStr, hasValidSpec, hasBeenSized, setOpError]`),
    setOption effect with identity skip 381-418, resize effect (skips ≤0 dims) 422-455,
    `useInsideDataZoomWheelGuard(containerRef, option)` 457, toolbar 506-522,
    `labelContext` 495-496, render tree 498-555.
- `insideDataZoomWheel.ts:204-253` — wheel-guard effect deps `[containerRef, capturesWheel]`
  (would **not** re-attach if the container node were remounted).
- `styled-components.ts:22-30` `StyledEChartsChartRoot` (outermost; stretch `minHeight`).
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.tsx`
  - `wrapDatasets` 210-219; `showData` state 249-250;
    `useCalculatedDimensions([showData])` 265-273; `enableShowData` effect 600-608;
    `ReadOnlyGrid` branch 613-637 (`height = fullScreenHeight ?? measured`,
    `alt={labelContext}`, "Show chart" `customToolbarActions`); "Show data" action
    662-671 (first in toolbar).
- `frontend/lib/src/components/widgets/DataFrame/ReadOnlyGrid.tsx:50-88`
  (`data: Quiver`, `height?: number`, `width?`, `customToolbarActions`, `alt`).
- `frontend/lib/src/dataframes/Quiver.ts` — ctor 147 (`new Quiver(arrowData.$Properties)`
  → `parseArrowIpcBytes`), `columnTypes` 185 (index types first), `dimensions` 197
  (`numIndexColumns`, `numDataRows`, `numDataColumns`), `getCell(row, col)` 243 →
  `{type, content, contentType, field}`; data read via `_data.getChildAt(col).get(row)`.
- `arrowParseUtils.ts:279` throws `Index field … not found in arrow schema` when
  `pandas.index_columns` names a missing field; `parseDataColumnTypes` 308 filters fields
  listed in `index_columns`.
- `arrowTypeUtils.ts` — `getPandasTypeName` 167, `getTimezone` 183, classifiers 198-420.
- `arrowFormatUtils.ts` — private `getArrowTimeUnit(field, fallback)` 98,
  private `convertTimestampToSeconds` 252, exported `convertTimeToDate(timestamp, field?)`
  293, private `formatDuration` 391, exported `format(x, type)` 640.
- `@streamlit/protobuf` exports `ArrowNamedDataSet` / `ArrowData` (Vega imports
  `import type { ArrowData, ArrowNamedDataSet } from "@streamlit/protobuf"`).
- `ElementFullscreenWrapper.tsx:38` — context `height` is `undefined` when not expanded.
- `frontend/typescript-config/base.tsconfig.json:23` — `"target": "es6"`: **no bigint
  literals** (`1_000_000n`); use `BigInt(1_000_000)`.
- Fixtures: `frontend/lib/src/mocks/arrow/types/*` (FLOAT64, INT64, UINT64, UNICODE,
  CATEGORICAL, CATEGORICAL_COLUMN, DICTIONARY, DATE/DATETIME/DATETIMETZ, DECIMAL,
  TIMEDELTA, PERIOD, INTERVAL_*, RANGE), `mocks/arrow/namedIndex.ts`, `multi.ts`.
  `arrowTypeUtils.test.ts` / `arrowFormatUtils.test.ts` build fields with
  `new Field("test", new Timestamp(unit))` and vectors with `makeVector`.

### E2E
- `e2e_playwright/st_echarts_chart.py` — chart #5 `dataset_df` 165-184 (unsnapshotted).
- `e2e_playwright/st_echarts_chart_test.py` — `_EXPECTED_CHART_COUNT = 18` (33),
  themed snapshots 265-286 (none use datasets → unchanged).
- Vega Show-data E2E pattern: `e2e_playwright/st_line_chart_test.py:98-122`.
- Timezone per test: `@pytest.mark.browser_context_args(timezone_id=...)`
  (`e2e_playwright/st_context_test.py:24`).

## 3. Verified facts from probes (pandas 3.1.0, pyarrow 23.0.1)

Scripts in `work-tmp/echarts-arrow/scripts/probe_arrow*.py`.

- `pa.Table.from_pandas(df, preserve_index=False)` → no index fields and
  `index_columns == []` for named, unnamed, and Range indexes. `preserve_index=None`
  materializes a named index (`['v', 'row']`) and stores a RangeIndex as metadata only.
- Exact duplicate pandas labels (`["a", "a"]`) make pyarrow raise **`ValueError`**
  (not in `get_arrow_conversion_errors()`); `[1, "1"]` succeeds with field names
  `['1', '1']`. ⇒ check `str(c)` labels before conversion **and** Arrow names after.
- Arrow field names ≠ `str(column)` for tuple-of-int MultiIndex:
  `"('1', '2')"` vs `"(1, 2)"`. ⇒ `dimensions` must come from Arrow names.
- `pa.Table.from_pandas(df).select(["v"])` keeps stale `index_columns=['row']` (Quiver
  would throw). `select`/drop keep schema metadata.
- Unparseable `b"pandas"` metadata makes `table.to_pandas()` raise `JSONDecodeError` too
  (so the tech spec's `to_pandas()` fallback cannot work for that case).
- `±inf` survives Arrow (`[1.0, inf, None]`); NaN becomes Arrow null. Frontend must map
  non-finite floats to `null`.
- pandas 3: timedelta → `duration[us]`, datetime → `timestamp[us]`, `datetime.date`
  objects → `date32[day]`, period → `extension<pandas.period>` with pandas metadata
  `numpy_type "period[M]"`, `pd.cut` → `dictionary<values=extension<pandas.interval>>`.
- Arrow IPC bytes for the same frame are byte-identical across serializations
  (hash stable → spec stable → frontend memo hit on unrelated reruns).
- `pa.Table.drop_columns` is pyarrow ≥14; min supported pyarrow is 10.0.1
  (`lib/pyproject.toml:87`) ⇒ use `table.select(keep)`.

## 4. Files to create / modify

| Area | File | Change |
|---|---|---|
| Proto | `proto/streamlit/proto/EChartsChart.proto` | import `ArrowNamedDataSet.proto`; add `repeated ArrowNamedDataSet datasets = 8;`; `// Next ID: 9` |
| Backend | `lib/streamlit/elements/echarts_chart.py` | Arrow extraction, proto marshalling, error id, docstrings |
| Backend | `lib/streamlit/dataframe_util.py` | extract `collect_polars_lazyframe(...)`; `convert_anything_to_arrow_bytes` uses it |
| Py tests | `lib/tests/streamlit/elements/echarts_chart_test.py` | rewrite dataset tests to assert placeholders + Arrow round trips |
| Py tests | `lib/tests/streamlit/dataframe_util_test.py` | tests for `collect_polars_lazyframe` (integration) |
| Frontend | `frontend/lib/src/dataframes/arrowFormatUtils.ts` (+ `.test.ts`) | `export function convertDurationToMilliseconds` |
| Frontend | `frontend/lib/src/components/elements/EChartsChart/arrowDataset.ts` (**new**) + `arrowDataset.test.ts` (**new**) | placeholder gate, variant walk, Quiver → rows, cell converters |
| Frontend | `frontend/lib/src/components/elements/EChartsChart/EChartsChart.tsx` (+ `.test.tsx`) | hydrate in parse memo; Show data / Show chart |
| Frontend | `frontend/lib/src/components/elements/EChartsChart/styled-components.ts` | `isHidden` prop on `StyledEChartsChartRoot` |
| E2E | `e2e_playwright/st_echarts_chart.py`, `st_echarts_chart_test.py` | new Arrow dataset chart + test; count 18→19 |
| Specs | `specs/2026-07-06-echarts-chart/product-spec.md` | "DataFrames in `dataset.source`" paragraph, Loading & error note, Toolbar table, Testing bullet |
| Skills | `lib/streamlit/.agents/skills/developing-with-streamlit/` | checked: no dataset wording (`references/data-display.md:100-115` only shows inline data). **No change.** |
| Agent API / AppTest | — | **No change** (spec omitted as `_CONTENT`; ECharts is an `UnknownElement`). |
| Typing tests | — | **No change** (public signature unchanged). |

## 5. Implementation steps (ordered)

### Step 0 — Environment (this worktree has no frontend `node_modules`, no generated protos)
- Python protos (already generated once during research via grpcio-tools, gitignored).
  After editing the proto, regenerate:
  `uv run --no-project --with grpcio-tools==1.78.0 python -m grpc_tools.protoc --proto_path=proto --python_out=lib --plugin=protoc-gen-mypy=<worktree>/.venv/bin/protoc-gen-mypy --mypy_out=lib proto/streamlit/proto/*.proto`
  (Homebrew protoc 35.1 gencode is rejected by the locked runtime).
- Frontend: put node 24 first on PATH (literal PATH incl. `~/.local/bin` and
  `<worktree>/.venv/bin`), run `make frontend-init`, then the JS half of
  `make protobuf` (Makefile:129-134):
  `cd frontend && yarn workspace @streamlit/protobuf run generate-protobuf`, so
  `EChartsChart.datasets` exists in the TS types. Running full `make protobuf` would
  regenerate Python gencode with Homebrew protoc; redo the grpcio-tools command after.

### Step 1 — Proto
```protobuf
import "streamlit/proto/ArrowNamedDataSet.proto";
...
  optional string alt = 7;

  // Arrow IPC for dataframe-like `dataset.source` values. The spec references
  // each one as `{"name": "<content hash>"}`; identical frames share one entry.
  repeated ArrowNamedDataSet datasets = 8;

  // Next ID: 9
```
Leave `reserved 4, 5`. Run `yarn buf lint ../proto` (Makefile:140) via `make check`.

### Step 2 — `dataframe_util.collect_polars_lazyframe`
```python
def collect_polars_lazyframe(
    data: Any, max_unevaluated_rows: int = _MAX_UNEVALUATED_DF_ROWS
) -> Any:
    """Collect at most ``max_unevaluated_rows`` rows of a Polars LazyFrame.

    Shows a caption when the frame had more rows than that.
    """
    # Collect one extra row to detect truncation accurately.
    collected = data.limit(max_unevaluated_rows + 1).collect()
    if collected.height > max_unevaluated_rows:
        collected = collected.head(max_unevaluated_rows)
        _show_data_information(
            f"⚠️ Showing only {string_util.simplify_number(max_unevaluated_rows)} "
            "rows. Call `collect()` on the dataframe to show more."
        )
    return collected
```
Replace the LazyFrame block in `convert_anything_to_arrow_bytes` (1108-1123) with
`collected = collect_polars_lazyframe(data, max_unevaluated_rows)` + the existing
try/fall-through. Optional, tiny: set `data = collected` before falling through so the
pandas fallback doesn't re-collect (and re-caption) the LazyFrame. Leave
`convert_anything_to_pandas_df`'s LazyFrame branch untouched (scope). Existing tests
(`dataframe_util_test.py:1527-1670`) must stay green.

### Step 3 — Python extraction (`echarts_chart.py`)
Imports: `from streamlit.errors import StreamlitDataframeConversionError`,
`from streamlit.util import calc_hash`; under `TYPE_CHECKING` add `import pyarrow as pa`
and drop `import pandas as pd` (only `_dataframe_to_records` used it).

Delete `_dataframe_to_records`. Add:

```python
def _ensure_unique_dataset_labels(labels: list[str]) -> None:
    if len(labels) != len(set(labels)):
        raise StreamlitAPIException(  # same message as today
            ..., error_id="echarts-dataset-duplicate-columns"
        )


def _drop_pandas_index_fields(table: pa.Table) -> pa.Table:
    """Remove pandas index fields so only data columns reach the chart.

    The pandas metadata is rewritten rather than dropped so the browser keeps
    pandas-only type tags (for example, period columns).
    """
    metadata = table.schema.metadata or {}
    raw_pandas = metadata.get(b"pandas")
    if raw_pandas is None:
        return table  # Polars / raw Arrow: serialize as-is.
    try:
        pandas_metadata = json.loads(raw_pandas)
        index_columns = pandas_metadata.get("index_columns") or []
        if not index_columns:
            return table
        index_fields = {c for c in index_columns if isinstance(c, str)}
        pandas_metadata["index_columns"] = []
        pandas_metadata["columns"] = [
            c for c in pandas_metadata.get("columns", [])
            if c.get("field_name") not in index_fields
        ]
    except (ValueError, TypeError, AttributeError):
        # Unparseable pandas metadata would also fail to parse in the browser.
        return table.replace_schema_metadata(
            {k: v for k, v in metadata.items() if k != b"pandas"}
        )
    table = table.select([n for n in table.column_names if n not in index_fields])
    return table.replace_schema_metadata(
        {**metadata, b"pandas": json.dumps(pandas_metadata).encode()}
    )
```
- Range-index dicts in `index_columns` have no physical field; clearing the list is
  enough. Stale names (after `table.select`) are simply removed from the metadata.

```python
def _dataset_source_to_arrow_table(source: Any) -> pa.Table:
    """Convert a dataframe-like ``dataset.source`` to an Arrow table without its index."""
    import pyarrow as pa

    if dataframe_util.is_polars_lazyframe(source):
        source = dataframe_util.collect_polars_lazyframe(source)
    if dataframe_util.is_polars_series(source):
        source = source.to_frame()
    if dataframe_util.is_polars_dataframe(source):
        try:
            return source.to_arrow()
        except Exception:
            _LOGGER.debug("Direct Polars→Arrow failed, falling back to pandas", exc_info=True)
    elif isinstance(source, pa.Table):
        return _drop_pandas_index_fields(source)

    df = dataframe_util.convert_anything_to_pandas_df(source)
    # pyarrow raises a bare ValueError for exact duplicates, so check first.
    _ensure_unique_dataset_labels([str(column) for column in df.columns])
    return dataframe_util.convert_pandas_df_to_arrow_table(df, preserve_index=False)
```
(Polars fallback mirrors `convert_anything_to_arrow_bytes`; Styler → `.data` via
`convert_anything_to_pandas_df`, so no styler CSS ships; other unevaluated frames
truncate/caption inside `convert_anything_to_pandas_df`.)

```python
def _convert_single_dataset(
    dataset: dict[str, Any], arrow_datasets: dict[str, bytes]
) -> None:
    source = dataset.get("source")
    if source is None or not dataframe_util.is_dataframe_like(source):
        return
    try:
        table = _dataset_source_to_arrow_table(source)
        data_bytes = dataframe_util.convert_arrow_table_to_arrow_bytes(table)
    except (
        StreamlitDataframeConversionError,
        *dataframe_util.get_arrow_conversion_errors(),
        TypeError,
        ValueError,
    ) as ex:
        raise StreamlitDataframeConversionError(
            "The provided ECharts `dataset.source` could not be converted for "
            "display. Convert or drop the columns that cannot be serialized "
            f"(for example, cast them to strings).\n\n{ex}",
            error_id="echarts-dataset-not-arrow-serializable",
        ) from ex
    labels = table.column_names
    _ensure_unique_dataset_labels(labels)  # covers [1, "1"] and pa.Table dup fields
    name = calc_hash(data_bytes)  # hash the bytes, not str(bytes)
    arrow_datasets.setdefault(name, data_bytes)
    dataset["source"] = {"name": name}
    if "dimensions" not in dataset:
        dataset["dimensions"] = labels
```
- The duplicate-label `StreamlitAPIException` is not a `StreamlitDataframeConversionError`
  / `ValueError`, so it is not re-wrapped (keep it outside or verify ordering in tests).
- Thread `arrow_datasets` through `_convert_datasets_in_variant(option, arrow_datasets)`
  and make `_convert_dataset_sources(option) -> dict[str, bytes]` (insertion order =
  `_iter_option_variants` walk order = proto order; first entry feeds "Show data").
- `_normalize_spec(spec) -> tuple[dict[str, Any], dict[str, bytes]]`; update its and
  `_convert_dataset_sources`'s docstrings ("replaced with named Arrow datasets").
- In `echarts_chart`:
  ```python
  normalized_option, arrow_datasets = _normalize_spec(spec)
  ...
  for name, data_bytes in arrow_datasets.items():
      dataset_proto = echarts_chart_proto.datasets.add()
      dataset_proto.name = name
      dataset_proto.has_name = True
      dataset_proto.data.data = data_bytes
  ```
  (`spec` stays `_serialize_option(normalized_option)`, unchanged and now tiny.)
- Docstring (user-facing; no transport talk):
  - `spec` param (646-649): "If your option object includes a ``dataset`` with a
    dataframe-like ``source`` (pandas, Polars, PyArrow, and others), Streamlit accepts
    it directly and preserves the column order through ``dataset.dimensions`` when you
    haven't set it. The dataframe index isn't included; to plot it, reset it into a
    column first (``df.reset_index()``)."
  - Example 2 (765-766): "Pass a dataframe as ``dataset.source``. Streamlit preserves
    its column order through ``dataset.dimensions``, so ECharts maps the first column
    to the category axis and each remaining column to a series."
  - Do not mention "Show data" (no other chart docstring documents the toolbar).
- Leave `id`/`compute_and_register_element_id` alone (display-only; future `on_select`
  adds `named_datasets` like Vega 2768).

### Step 4 — `convertDurationToMilliseconds` (`arrowFormatUtils.ts`, next to `convertTimeToDate`)
```ts
/**
 * Converts a duration (timedelta) value to milliseconds based on the unit
 * information in the field. Keeps sub-millisecond fractions while the raw
 * count is a safe integer; larger bigint counts use bigint division.
 */
export function convertDurationToMilliseconds(
  duration: number | bigint,
  field?: Field
): number {
  // The default is NANOSECOND, matching formatDuration (pandas' default unit).
  const unit = getArrowTimeUnit(field, TimeUnit.NANOSECOND)
  const isUnsafeBigint =
    typeof duration === "bigint" && !Number.isSafeInteger(Number(duration))
  if (unit === TimeUnit.NANOSECOND) {
    return isUnsafeBigint
      ? Number((duration as bigint) / BigInt(1_000_000))
      : Number(duration) / 1e6
  }
  if (unit === TimeUnit.MICROSECOND) {
    return isUnsafeBigint
      ? Number((duration as bigint) / BigInt(1_000))
      : Number(duration) / 1e3
  }
  if (unit === TimeUnit.MILLISECOND) {
    return Number(duration)
  }
  return Number(duration) * 1000 // seconds
}
```
Reuse private `getArrowTimeUnit` (98); same safe-integer test as
`convertTimestampToSeconds` (252). No bigint literals (target es6).

### Step 5 — New `EChartsChart/arrowDataset.ts`
Exports (JSDoc on each):
```ts
export type EChartsSourceValue = null | boolean | number | string | EChartsSourceValue[]
export type EChartsSourceRow = Record<string, EChartsSourceValue>

/** Per-column converter implementing the tech-spec cell table. */
export function getEChartsCellConverter(type: ArrowType): (content: DataType) => EChartsSourceValue

/** Data columns only, keys = arrowField.name, index columns skipped. */
export function quiverToEChartsRows(quiver: Quiver): EChartsSourceRow[]

/**
 * Replaces `{name}` dataset placeholders in a freshly parsed option (mutated in
 * place) with rows from the matching Arrow dataset. Throws when a matched name
 * has missing or unparseable bytes. Returns the Quiver of the first proto
 * dataset for the data viewer, or null.
 */
export function hydrateArrowDatasetSources(
  option: EChartsOptionObject,
  datasets: readonly ArrowNamedDataSet.$Properties[] | null | undefined
): Quiver | null
```
Details:
- Fast path: `if (!datasets?.length) return null` — non-dataset charts pay nothing.
- `byName = new Map(name → dataset)` for entries with a non-empty string `name`.
- Gate (`getPlaceholderName`): `isPlainObject(source)`, exactly one own key `"name"`,
  `typeof source.name === "string"`, `byName.has(source.name)`. Otherwise leave as-is.
- Matched: if `!dataset.data?.data?.length` → `throw new Error("The data for an ECharts
  dataset.source is missing.")`; `new Quiver(dataset.data)` inside try → rethrow with a
  dataset-specific message. Cache `Quiver` and rows per name so shared names reuse one
  rows array (frontend mirror of the backend dedup).
- Variant walk mirrors Python `_iter_option_variants`: option, `option.media[*].option`,
  `option.baseOption`, `baseOption.media[*].option`, `option.options[*]`,
  `options[*].media[*].option`; within each, `dataset` object or array of objects.
  Skip non-arrays silently (Python already validated). In-place mutation is safe: the
  input is the memo's own `JSON.parse` result.
- First-dataset Quiver for the viewer = cached Quiver for `datasets[0].name`
  (always referenced when produced by Python).
- `quiverToEChartsRows`: read `numIndexColumns`, `numDataRows`, `numDataColumns` once;
  build `columns = [{ key: type.arrowField.name, colPos: numIndexColumns + i, convert }]`
  once; then per row/col `convert(quiver.getCell(r, colPos).content)`. Do **not** assert
  `numIndexColumns === 0`. Guard a `"__proto__"` column key with
  `Object.defineProperty` (assignment would set the row's prototype; `JSON.parse` keeps
  it as an own key).
- `getEChartsCellConverter(type)` resolves classification **once per column** (same
  branch order as the tech-spec sketch) and wraps with a nullish check
  (`content == null → null`):
  1. `isEmptyType` → `() => null`.
  2. `isCategoricalType` → if `ArrowDataType.isDictionary(field.type)`: build
     `valueField = new Field(field.name, field.type.dictionary, field.nullable,
     field.metadata)` and recurse with `{...type, arrowField: valueField,
     pandasType: undefined}` (dropping `pandasType` avoids infinite recursion since
     `getPandasTypeName` would still say "categorical"; copying `field.metadata` keeps the
     `pandas.interval` extension tags). Else: bigint→Number, string/bool/finite number
     passthrough, otherwise `format`.
  3. `isFloatType` → finite number else `null` (fallback `format` for non-numbers).
  4. `isDecimalType` → `Number(format(content, type))`, non-finite → `null`.
  5. `isTimeType` → `convertTimeToDate(content, field).valueOf()` for number/bigint.
  6. `isDateType` → `toEpochMs(content)` then `new Date(ms).toISOString().slice(0, 10)`.
  7. `isDatetimeType` → `iso = new Date(ms).toISOString()`; tz-aware
     (`getTimezone(type)`) keeps `Z`, naive drops it (`iso.slice(0, -1)`).
     `toEpochMs`: `Date → valueOf()`, else `Number(content)`; return `null` unless
     finite and `|ms| ≤ 8.64e15` (valid `Date` range; avoids `RangeError`).
  8. `isDurationType` → `convertDurationToMilliseconds(content, field)` for number/bigint.
  9. `isListType` → if `content` has numeric `length` and function `get`: child type from
     `field.type.children[0]` (List / FixedSizeList, checked via `ArrowDataType`, not
     `instanceof`), child converter resolved once; `Array.from({length}, (_, i) =>
     child(vector.get(i)))`. Never `toArray()` / `toSafeArray`. Else `format`.
  10. `isPeriodType || isIntervalType || isObjectType || isBytesType` → `format`.
  11. Default: bigint→Number; number finite→number else null; string/bool passthrough;
      anything else → `format` (last-resort guard so no Arrow object leaks).
- No production JSON-likeness scan (tests assert it).

### Step 6 — `EChartsChart.tsx`
1. Parse memo (224-244) returns `{ option, parseError, dataViewData }`:
   ```ts
   const parsed: unknown = JSON.parse(element.spec)
   if (!isPlainObject(parsed)) { ... }
   const option = parsed as EChartsOptionObject
   const dataViewData = hydrateArrowDatasetSources(option, element.datasets)
   return { option, parseError: null, dataViewData }
   ```
   The existing `catch` turns a hydrate failure into `parseError` → the existing
   `stEChartsChartError` alert ("ECharts chart error: …"); `option` is `null`, so no
   instance/`setOption`. Deps stay `[element.spec]` with
   `// eslint-disable-next-line react-hooks/exhaustive-deps -- dataset names are content hashes, so an unchanged spec means unchanged data; element.datasets is a new proto object every rerun`.
2. `preparedOption` unchanged (it already depends on `option` only).
3. Data viewer state:
   ```ts
   const [isShowingData, setIsShowingData] = useState(false)
   const [dataViewHeight, setDataViewHeight] = useState<number | undefined>()
   const isDataViewOpen = isShowingData && dataViewData !== null
   const handleShowData = useCallback(() => {
     // The chart is hidden while the table shows, so its measured height drops to 0.
     setDataViewHeight(height > 0 ? height : undefined)
     setIsShowingData(true)
   }, [height])
   const handleShowChart = useCallback(() => setIsShowingData(false), [])
   ```
   `isDataViewOpen` (derived) prevents a blank element if a rerun drops the datasets
   while the table is open.
4. Toolbar: `{dataViewData !== null && <ToolbarAction label="Show data" icon={TableChart}
   onClick={handleShowData} labelContext={labelContext} />}` **before** the Download
   action (Vega order).
5. Render:
   ```tsx
   <>
     {isDataViewOpen && (
       <ReadOnlyGrid
         data={dataViewData}
         height={fullScreenHeight ?? dataViewHeight}
         alt={labelContext}
         customToolbarActions={[
           <ToolbarAction key="show-chart" label="Show chart" icon={InsertChart}
             onClick={handleShowChart} labelContext={labelContext} />,
         ]}
       />
     )}
     <StyledEChartsChartRoot isStretchHeight={isStretchHeight} isHidden={isDataViewOpen}>
       …unchanged…
     </StyledEChartsChartRoot>
   </>
   ```
   No `width` passed (`ReadOnlyGrid` defaults to stretch; the element container already
   carries the chart's width config). Icons from `@emotion-icons/material-outlined`.
6. `styled-components.ts`: `StyledEChartsChartRoot` gains `isHidden?: boolean` →
   `...(isHidden && { display: "none" })` (no inline style).

### Step 7 — Specs/docs
- Product spec "DataFrames in `dataset.source`" (156-163): replace "converts each to
  JSON-compatible rows" with: Streamlit sends each dataframe-like `source` as an Apache
  Arrow table next to the JSON option and the browser turns it into ECharts `source`
  rows (column order via `dataset.dimensions` unless set; index not included). Dtype
  mapping: numbers/booleans stay native; missing values and `±Infinity` → `null`;
  naive datetimes → ISO-8601 without a timezone suffix (`2020-01-01T00:00:00.000`, so
  ECharts shows the same wall-clock time); timezone-aware → ISO-8601 with `Z`; dates →
  `YYYY-MM-DD`; durations → milliseconds; periods, intervals, structs → the same text
  `st.dataframe` shows; lists → arrays. Keep the `series.data` rejection sentence.
- "Loading & error handling" (498-503): NaN/NaT note → "NaN/NaT/±Infinity … become
  `null`"; mention that a conversion failure names `dataset.source`.
- "Toolbar actions" table (508-518): add row
  `| Show data | Shown when `dataset.source` is a dataframe. Switches to a read-only table of the first such dataframe (the same data viewer the Vega-based charts use), with a **Show chart** action to switch back. The chart keeps its zoom, legend, and timeline state. |`
- Testing bullet (887): "… conversion via Arrow transport, including a dataset list and
  the Show data toggle."
- Do **not** add the tech spec to this branch (it lives in spec PR #16834); list the
  divergences (section 7) in the PR description / as a comment on #16834.

### Step 8 — Tests (see section 8), E2E, perf check, `make check`, `make frontend-knip`.

## 6. Key decisions & trade-offs

### 6.1 Data-viewer lifecycle: keep the ECharts instance mounted and hidden ✅
Vega unmounts its view when showing data. For ECharts, unmounting the container would
require:
- adding `showData` to the create/dispose effect deps (dispose + `echarts.init` +
  `setOption` again) → entry-animation replay and **loss of interaction state**
  (dataZoom window, legend selection, timeline index, magicType) on "Show chart";
- `useCalculatedDimensions([showData], 0)` so the ResizeObserver re-attaches;
- re-attaching `useInsideDataZoomWheelGuard` (its effect deps are
  `[containerRef, capturesWheel]`, so it would silently stay on the detached node).

Keeping it mounted with `display: none` on `StyledEChartsChartRoot` needs none of that,
and reuses paths the component already handles: the ResizeObserver reports 0×0; the
resize effect skips ≤0 dims (422-432); the one-way `hasBeenSized` latch (311-316)
keeps the instance alive (the same path that protects runtime theme switches and
collapsed expanders). On "Show chart" the observer reports the real size again and the
resize effect calls `resize()` once (no init, no animation replay; canvas/SVG content
persists). Reruns while the table is shown still `setOption` the hidden instance.
Fullscreen: the table takes `fullScreenHeight`; exiting fullscreen while the table is
open falls back to the captured height (same quirk as Vega's stale measurement).
Height config is unaffected because only the root's `display` changes. The only extra
state is `dataViewHeight`, captured in the click handler (the hidden chart measures 0).
Behavior visible to users matches Vega (toolbar swap, Show chart action, alt context).

### 6.2 Other decisions
- **Proto field 8** (`alt` took 7); `Next ID: 9`.
- **Error type:** `StreamlitDataframeConversionError(..., error_id=
  "echarts-dataset-not-arrow-serializable")` instead of a bare `StreamlitAPIException`
  (AGENTS.md: prefer the specific subclass; telemetry label becomes
  `StreamlitDataframeConversionError:echarts-dataset-not-arrow-serializable`; existing
  `pytest.raises(StreamlitAPIException)` still matches).
- **Two duplicate checks:** pandas `str(c)` labels before Arrow (pyarrow's bare
  `ValueError` for exact duplicates) and Arrow field names after (`[1, "1"]`,
  `pa.Table` with duplicate fields).
- **Hydrate failure display:** use the existing spec-error path (`parseError` →
  `StyledEChartsError`, `role="alert"`, `data-testid="stEChartsChartError"`), not the
  live-instance overlay. It is decided in the same memo as JSON parse errors, needs no
  extra state, and guarantees no instance/`setOption` with the placeholder.
- **Data viewer data:** the first dataset's `Quiver` comes from the hydrate memo (no
  second parse, same `[element.spec]` stability). "Show data" is gated on that Quiver
  existing.
- **Static `ReadOnlyGrid` import** like Vega. It pulls the shared DataFrame chunk into the
  lazy ECharts chunk's dependency graph (no total-bundle growth). A `React.lazy` import
  on first click is a possible follow-up if the bundle-size check flags chunk loading.

## 7. Divergences from the tech spec (record in PR description / on #16834)

1. `datasets = 8` / `Next ID: 9` (spec says 7/8; field 7 is now `alt`).
2. Conversion error raised as `StreamlitDataframeConversionError` with
   `error_id="echarts-dataset-not-arrow-serializable"` (spec: `StreamlitAPIException`).
3. Malformed (unparseable) pandas metadata on a `pyarrow.Table`: drop only the `pandas`
   metadata key instead of `to_pandas()` (probe: `to_pandas()` raises the same
   `JSONDecodeError`). Stale `index_columns` (after `select`) are handled by the normal
   rewrite path. `Table.select` instead of `drop_columns` (pyarrow ≥14 vs min 10.0.1).
4. Per-column converter factory (`getEChartsCellConverter(type)`) instead of a per-cell
   `cellToEChartsValue(content, type, field)`: same mapping table and branch order;
   classification is resolved once per column (hot path: 500k cells at 100k×5).
5. ISO strings via `Date.prototype.toISOString()` (slice for naive/date) instead of
   `moment.utc(n).format(...)`: identical output for years 0000–9999, far cheaper per
   cell; out-of-range values → `null` instead of moment's "Invalid date".
6. Categorical value field copies the parent `field.metadata` (spec sketch omitted it) so
   extension tags survive. Note: `isIntervalType` checks the extension name `"interval"`
   while pandas writes `"pandas.interval"`, so a `pd.cut` categorical may still format via
   `formatObject` (JSON-ish string) rather than `formatInterval` (`"(0, 1]"`). Verify with
   a real fixture; if so, accept the string (still a JSON-like category label) and log as
   follow-up rather than changing shared `arrowTypeUtils` in this PR.
7. Hydrate failure uses the parse-error alert rather than the live-chart overlay (6.2).
8. Added: "Show data" viewer (not in the tech spec) and the docstring index sentence.

## 8. Test strategy

### Python unit (`lib/tests/streamlit/elements/echarts_chart_test.py`)
Helpers: `el = self.get_delta_from_queue().new_element.echarts_chart`;
`spec = json.loads(el.spec)`; round-trip with
`dataframe_util.convert_arrow_bytes_to_pandas_df(el.datasets[0].data.data)` or
`pa.ipc.open_stream(bytes).read_all()` (note: reading pandas extension types with the
pandas-registered extension can fail — prefer schema/`to_pylist` checks on plain types).

Rewrite / replace:
- `test_dataset_source_dataframe` → spec `source == {"name": el.datasets[0].name}`,
  `len(el.datasets) == 1`, `has_name`, `not el.datasets[0].data.HasField("styler")`,
  dims `["product", "2015"]`, round-trip columns/values equal, and **negative**:
  `"43.3" not in el.spec`.
- list / `baseOption` / `options[i]` / `media[*].option` tests → placeholders + entries.
- `test_dataset_source_datetime_and_nan_normalized`, `…infinities_become_null`,
  `…nullable_numeric_dtypes`, `…nullable_float_infinities_become_null`,
  `…preserves_high_precision_floats` → one parametrized/aggregated
  "mixed dtypes round-trip through Arrow" test: datetime64, tz-aware, date, timedelta,
  nullable `Int64`/`Float64` (with nulls), bool, categorical, decimal, float with
  `inf`/`NaN` → spec contains only the placeholder (no ISO strings, no `Infinity`),
  Arrow schema types are as expected, nulls preserved, `inf` preserved for the frontend.
- `test_dataset_source_to_json_failure_is_targeted` → patch
  `echarts_chart_module.dataframe_util.convert_pandas_df_to_arrow_table` with
  `side_effect=StreamlitDataframeConversionError("boom")` → `error_id ==
  "echarts-dataset-not-arrow-serializable"`, `"dataset.source" in str(exc.value)`.
- `test_dataset_source_pyarrow_table`, `…polars_dataframe` (integration),
  `test_normalize_spec_*` (unpack the new tuple; `…cannot_be_deepcopied` still patches
  `convert_anything_to_pandas_df`).
New:
- Named (non-Range) pandas index and unnamed int index → not in Arrow fields, not in
  dims, `pandas_metadata["index_columns"] == []` (guards `preserve_index=None`).
- `pa.Table.from_pandas(df_with_named_index)` → index field dropped, `index_columns ==
  []`, `columns` has no index entry, and a period data column keeps `numpy_type
  "period[M]"` (metadata not wiped); stale-index `table.select([...])` case rewritten.
- `pa.table(...)` without pandas metadata → bytes equal
  `convert_arrow_table_to_arrow_bytes(table)`.
- Duplicate labels parametrized: `[1, "1"]`, `["a", "a"]` (pyarrow `ValueError` path),
  and a `pa.Table` with duplicate field names → `echarts-dataset-duplicate-columns`.
- MultiIndex (tuple-of-int) columns → dims equal Arrow names (`"('1', '2')"`), not
  `str(tuple)`.
- Two identical frames (dataset list) → one proto entry, both placeholders equal; two
  different frames → two entries in walk order (top-level first).
- Already-JSON `source` (records / 2D list / dict of lists) → `len(el.datasets) == 0`,
  source unchanged; JSON string and `_FakeEChart` inputs → no datasets.
- Mixed-object column (`[1, "a"]`) arrives as an Arrow string (via
  `fix_arrow_incompatible_column_types`).
- pandas `Styler` source → no styler on the dataset.
- Integration (`@pytest.mark.require_integration`, imports inside): Polars Series
  (named → dims `[name]`), Polars LazyFrame > 10k rows → truncated + caption (patch
  `dataframe_util._show_data_information`) through `collect_polars_lazyframe`.
- Keep `test_dataframe_outside_dataset_points_at_dataset_source`.
`lib/tests/streamlit/dataframe_util_test.py`: `collect_polars_lazyframe` truncates with
caption at `max+1`, no caption at exactly `max` (integration).

### Frontend unit
- `arrowFormatUtils.test.ts` — `it.each` for `convertDurationToMilliseconds`:
  ns `1_500_000` → `1.5` (number and `BigInt`), us/ms/s units, undefined field (ns
  default), bigint ns above `MAX_SAFE_INTEGER` → whole-ms result, negative values.
- `arrowDataset.test.ts` (new):
  - Fixture-driven `quiverToEChartsRows(new Quiver({ data: FIXTURE }))` for FLOAT64,
    INT64, UINT64, UNICODE, CATEGORICAL_COLUMN/DICTIONARY, DATETIME, DATE, DATETIMETZ,
    DECIMAL, TIMEDELTA, PERIOD, INTERVAL_* (read expected values from each fixture's
    header comment). Most fixtures carry a non-range index → assert index keys are
    absent; `NAMED_INDEX` and `RANGE` explicitly; `multi.ts` for MultiIndex column keys.
  - Constructed tables (`tableFromArrays` / `makeVector` / `tableToIPC(…, "stream")`)
    for: Time64, Bool, List<Float64>, List<Int64> with null children, nested list,
    FixedSizeBinary, Binary, Struct, Dictionary<Timestamp>, Timestamp with tz,
    Duration ns > `MAX_SAFE_INTEGER`, sub-ms duration, float NaN/±Inf → `null`.
  - Recursive `expectJsonLike(value)` helper: only `null`/boolean/number/string/plain
    arrays (`Array.isArray`) — never bigint, Date, typed arrays, Vector, StructRow.
  - `hydrateArrowDatasetSources`: replaces matched placeholders in top-level, dataset
    list, `baseOption`, `options[i]`, `media[*].option`, and nested media; leaves
    `{name: "Matcha"}` and `{name: "h", other: 1}` untouched; missing bytes and corrupt
    bytes (`new Uint8Array([1, 2, 3])`) for a matched name throw; shared name → same
    rows array; returns first-dataset Quiver; `null`/empty datasets → returns `null`
    without walking.
- `EChartsChart.test.tsx` (mocked echarts):
  - `setOption` receives `dataset.source` as an array of row objects, never `{name}`.
  - User-authored `{name: "Matcha"}` passes through; no `stEChartsChartError`.
  - Unrelated rerun (new `EChartsChartProto` with same spec + new datasets object) →
    `setOption` call count unchanged; spec change with a new hash → exactly one more.
  - Matched name with missing / corrupt bytes → `stEChartsChartError` alert visible,
    `mockInit` and `setOption` not called; unmatched name → no alert.
  - Show data: hidden without datasets; visible with datasets and placed before
    Download; click → `stDataFrame` visible + "Show chart" button; **no** `dispose`, no
    second `mockInit`, no extra `setOption`; "Show chart" → chart visible, grid gone.
    Alt context: names `Show data: <alt>` / `Show chart: <alt>`.
  - Rerun that drops datasets while the table is open → chart visible again (no blank).

### E2E (`st_echarts_chart.py` / `_test.py`)
- App: new chart after #5, wrapped in `st.container(key="c_dataset_arrow")`, SVG renderer,
  `animation: False`, `height=_HEIGHT`, frame with `day` (`datetime.date` → date32),
  `ts` (naive datetime), `sales` (int), `cost` (float with one `NaN`);
  `xAxis: {"type": "category"}`, series encode `{x: "day", y: "sales"}` (bar) and
  `{x: "day", y: "cost"}` (line). `_EXPECTED_CHART_COUNT = 19`.
- New test `test_arrow_dataset_chart_and_show_data` with
  `@pytest.mark.browser_context_args(timezone_id="America/New_York")`:
  1. chart `svg` visible, no `stEChartsChartError`; `svg text` "2020-01-01" visible and
     "2019-12-31" count 0 (no UTC/local shift, no epoch leak); snapshot
     `st_echarts_chart-arrow_dataset`.
  2. Capture `chart.element_handle()`; dispatch click on "Show data" → container's
     `stDataFrame` visible; dispatch "Show chart" → `svg` visible, `stDataFrame` count 0,
     and `chart.evaluate("(el, prev) => el === prev", handle)` is true (instance kept
     mounted).
- Existing snapshots unchanged (no snapshotted chart uses datasets; toolbar is not in
  the snapshots). Run `make run-e2e-test e2e_playwright/st_echarts_chart_test.py` after
  `make frontend-fast`; new snapshot via the `update-snapshots` label on the PR.

### Typing
No public signature change → no typing test changes.

### Perf check (required on the PR)
Backend — `work-tmp/echarts-arrow/scripts/bench_echarts_payload.py` (runs the real
`st.echarts_chart` inside AppTest; times only the command; prints spec/Arrow/proto/gzip
sizes; works before and after). **Baseline measured on this branch (current code):**

| 100k × 5 numeric | median build | spec | Arrow | proto | proto gzip |
|---|---|---|---|---|---|
| Before (JSON records) | **207.4 ms** | 10,141,697 B | 0 | 10,141,713 B | 3,957,655 B |
| After (estimate, `estimate_arrow_payload.py`) | **~3.2 ms** (+ enqueue) | 215 B | 4,001,376 B | ~4.0 MB | 3,226,275 B (Arrow) |

Re-run `bench_echarts_payload.py` after implementation and put both rows in the PR.
Frontend — a throwaway (uncommitted) vitest file next to `arrowDataset.ts` that builds a
100k × 5 table with `tableFromArrays` + `tableToIPC`, times `new Quiver(...)`,
`quiverToEChartsRows(...)`, and `JSON.parse` of the equivalent records JSON (the old wire
shape) with `performance.now()`. Gate: if hydration is well above the old `JSON.parse`
(or > ~150 ms), add a narrow `Quiver` accessor that hoists `getChildAt(col)` per column
(`getCell` allocates a cell object, a `dimensions` object and an Arrow `Vector` per call)
before considering the out-of-scope columnar `source`.

### Final checks
`make check` (Python lint/types incl. `ty`, frontend lint/types/tests on changed files),
`make frontend-knip`, `uv run pytest lib/tests/streamlit/elements/echarts_chart_test.py
lib/tests/streamlit/dataframe_util_test.py lib/tests/streamlit/errors_test.py`,
`cd frontend && yarn test lib/src/components/elements/EChartsChart lib/src/dataframes/arrowFormatUtils.test.ts`.

## 9. Open questions
1. Hydrate failure: parse-error alert (planned) vs. live-chart overlay — fine to treat as
   the spec's "in-chart error"?
2. `pd.cut` categorical labels may come out as `formatObject` JSON strings rather than
   `"(0, 1]"` because `isIntervalType` checks `"interval"` while pandas writes
   `"pandas.interval"`. Accept for this PR or fix `isIntervalType` (shared with
   `st.dataframe`)?
3. Frontend hydration perf gate: OK to add a small `Quiver` column accessor if the
   benchmark shows `getCell` dominating?
4. Feed the divergences (section 7) back into spec PR #16834, or only document them on
   the implementation PR?
