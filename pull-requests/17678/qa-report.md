# QA Report: `st.echarts_chart` Arrow datasets + "Show data"

## Summary
- **Date:** 2026-10-26
- **Branch:** `feature/echarts-arrow-datasets` (uncommitted, worktree `distributed-enchanting-fiddle`)
- **Environment:** macOS, `make debug` (Vite dev), Chromium headless (plus Firefox/WebKit smoke), pandas 3.1.0, pyarrow 23.0.1, Polars 2.0.0 (ephemeral `uv run --with polars`), baseline `streamlit-nightly==1.66.2.dev20261025`
- **Total checks:** 215 (backend 48, Polars 5, browser 133, A/B pixel diffs 29)
- **Passed:** 205
- **Failed:** 3 caused by the branch (all Low or Low-Medium), plus 4 that fail the same way on nightly or in Vega (see "Issues")
- **Not regressions:** 3 that look like failures but are intended changes or ECharts behavior (date labels, `{"name": "Matcha"}`, special column names)
- **Blocked:** 0 (the E2E suite was not run because it needs `make frontend-fast`; see Notes)

## Overall status
**PASS with minor issues.** Every required behavior works: Arrow transport, dedup, index removal, the
cell mapping, timezone handling, errors, and the Show data toggle that keeps chart state. The 29-chart A/B
against nightly is pixel-identical except for the intended `YYYY-MM-DD` date labels. Unit tests pass
(`pytest` 682 passed; vitest 427 passed for EChartsChart and the dataframes utils).

## Test results

### Passed tests (highlights; full logs in `work-tmp/qa/run_*.log`, `results_*.json`)
| ID | Scenario | Notes / evidence |
|----|----------|------------------|
| B1 | Proto shape | 1 dataset, `has_name`, no styler, `source == {"name": <32-hex>}`, spec is 131 bytes and holds no cell values |
| B2 | User spec not mutated | Caller's dict keeps `source is df`; no `dimensions` added |
| B4/B5/B6 | Dedup and walk order | Identical frames give 1 entry; a dtype change gives 2; timeline/base/media walk dedups; tuple of datasets works |
| B11 | 100k x 5 backend | `_normalize_spec` + serialize median **3.5 ms**; Arrow 4.0 MB |
| F1 | Visual parity | df chart and old-format records chart give the same rows and are **pixel-identical** (`shots/F1_basic_df.png`, `F1_basic_records.png`) |
| F2/F3 | Column order, user dims | Legend `['2017','2015','2016']` follows column order; user `dimensions: ["product","2016"]` kept |
| F4 | Index excluded | Named, int, MultiIndex rows, `pa.Table.from_pandas(named_idx)`, and a stale `select()` all have dims and row keys = data columns only; Show data CSV header has no index (`shots/F4_idx_named_table.png`); `period[M]` pandas metadata preserved |
| F5 | Polars | DataFrame / Series / LazyFrame convert; LazyFrame with 10,005 rows truncates to 10k with caption, exactly 10k shows no caption; `to_arrow()` table (large_string, uint32 dict, list, duration, date32) hydrates (NaN becomes null, dur 1500 ms, `d` `2020-01-01`) |
| F6 | Other inputs | Styler (raw values, no CSS), numpy 2d dims `["0","1"]`, Series `["value"]`, pa.Table/Array, Index, column mapping, large_list becomes arrays, empty df, zero-column df |
| F7 | Dataset lists | Different frames render in both grids; identical frames both hydrated; inline 2D-array entry kept; `transform: sort` over Arrow rows gives `a,c,b`; Show data shows the first **dataframe** entry (`[["k","v"],["x","30"],["y","10"]]`) |
| F8 | Timeline | Tick 0 `[1,10,5]` "Year 2019", tick 2 `[3,30,5]` "Year 2021"; `baseOption` frame hydrated |
| F9 | Media | Narrow column (168 px) uses override frame + "narrow" title; wide uses base frame |
| F10 | `{"name": "Matcha"}` | Not replaced in either case; in a list next to a df the df is hydrated and the records, keyed-columns, and `{"name":"Matcha"}` entries are untouched with no error (see note on ECharts behavior) |
| E-map | Dtype matrix (19 cols) | i, float NaN/inf to null, bool, nullable Int64/boolean, str, categorical, `pd.cut` `"(0, 1]"`, naive `"2020-01-01T08:30:00.000"`, UTC `"...Z"`, NY-aware `"2020-01-01T13:30:00.000Z"`, date `"2020-01-01"`, timedelta 1500 / 172800000, period `"2020-01"`, decimal 1.1, list `[3,null]`, mixed `"1"` all match. Extras: Arrow struct `{"x":1,"y":"a"}` (same as st.dataframe), binary `"97,98"`, `right=False` cut `"[0, 1)"`, Kolkata tz, date64, decimal128, Arrow dictionary, negative and sub-ms durations, ns datetimes, pre-1970 dates |
| E1 | Gaps | y `[1,2,null,null,3,null]`, NaT becomes null, line breaks visually (`shots/E1_gaps.png`) |
| E2/E3 | Timezones | Naive time-axis labels identical in UTC, NY, and Tokyo (`09:00..18:00`); tooltip `2020-01-01 08:30:00` everywhere; tz-aware labels shift (NY `04:00..`, Tokyo `18:00..`); date category labels `2020-01-01..` in all TZs, never `2019-12-31` |
| E11-E13 | Errors | `[1,"1"]`, `["a","a"]`, duplicate pa.Table fields, and stringified-MultiIndex collisions raise `echarts-dataset-duplicate-columns`; int > int64 raises `StreamlitDataframeConversionError` `echarts-dataset-not-arrow-serializable` naming `dataset.source` (`shots/E_errors_raw_big.png`); df in `series.data` and Series in `xAxis.data` raise `echarts-spec-not-json-serializable` mentioning `dataset.source` |
| E-hydrate | Corrupt / empty bytes (simulated by patching the serializer) | "...dataset.source could not be read: The Arrow stream has no schema." / "...is missing."; toolbar shows only Fullscreen (no Show data, no Download) |
| E16 | 100k rows | Page load to `aria-busy=false`: Arrow **427-439 ms** warm (1156 cold) vs inline JSON records **955-1295 ms**; backend 9 ms vs 175 ms; longest main-thread task about equal (61-75 vs 61-74 ms); all 100,000 rows hydrated; Show data opens in about 230 ms |
| I1/I2/I4 | Toggle keeps state | dataZoom 20-60 and legend `cost:false` preserved; `setOption` calls 0, same instance; frames at 60 ms and 960 ms after Show chart are pixel-identical (no entry animation) |
| I3 | Timeline | `currentIndex` 2 preserved across the toggle |
| I5 | Reruns | Unrelated rerun (chart shown **and** table open): 0 `setOption`, zoom kept, table stays open; slider data change while the table is open updates the table (15 rows) and the hidden chart (1 `setOption`), and the chart is sized correctly after Show chart; title-only change gives exactly 1 more `setOption` |
| I6 | Dataset dropped while table open | Chart shown again, no Show data button |
| I7 | Keyboard | Tab to "Show data" + Enter opens the table |
| I8 | Resize while hidden / download | Viewport changed to 560 px while the table was open: after Show chart, ECharts width = container (528); Download as PNG still works |
| V1/V6 | Theme | Dark table themed (`shots/V1_dark_fixed_table.png`); switching to dark while the table is open re-themes the chart on return (`shots/V6_theme_switch_chart.png`) |
| V2 | Sizes | Table equals chart size with no jump for fixed 250, default 350, stretch in a fixed container (388 = 388, same as Vega), `width="content"` (700), `width=400`, both columns, tab, expander |
| V3 | Fullscreen | Table fills fullscreen (842 = 842); Show chart returns to the fullscreen chart; after leaving fullscreen with the chart shown, chart is back to 250 |
| V4/V5 | Labels | `Show data: Daily sales and cost`, `Show chart: ...`, grid `role=region aria-label="Daily sales and cost"`; order Show data, Download, Fullscreen; grid has no nested fullscreen button |
| E27 | No-dataframe charts | `series.data`, inline records, and JSON-string specs: no Show data |
| F-twin | Two charts, same frame | Opening one table does not affect the other |
| X | Firefox + WebKit | Dtype matrix, NY date and naive labels, toggle keeps zoom with 0 `setOption`, no page errors |
| AB | Branch vs nightly (NY TZ) | 27/29 charts pixel-identical (basic, colorder, userdims, 4 index variants, gaps, 4 lists, 2 timelines, 2 media, time naive/tz, datetime category, styler, numpy, series, pa_table, special, empty, multicol, matcha_mixed) |

### Failed tests
| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| F9b | Show data on a responsive (`media`) chart | Table shows the media override frame, not the frame on screen | `shots/F9_media_wide_show_data.png` |
| I6b | Re-add the dataframe dataset after it was dropped while the table was open | Table re-opens without a click | `shots/I6b_readded_dataset.png` |
| V3b | Leave fullscreen (Esc) while the table is open | Table keeps the 842 px fullscreen height and overlaps the next elements (same in Vega) | `shots/V3_echarts_viewport_after_exit.png`, `V3_vega_viewport_after_exit.png` |
| V2b | `height="stretch"` chart in a content-height container inside a fixed-height container | Table wrapper is 8 px taller (358 vs 350) (same in Vega) | `shots/L_stretch_table.png` |

### Not regressions (intended changes, or identical on nightly)
| ID | Scenario | Result |
|----|----------|--------|
| AB date_cat | Date category labels | Nightly `2020-01-01T00:00:00.000`, branch `2020-01-01`: the intended improvement (`AB_nightly_date_cat.png` vs `AB_branch_date_cat.png`) |
| F10 / AB matcha_inline | Lone `dataset.source = {"name": "Matcha"}` | Not replaced (correct), but ECharts itself rejects the shape: branch (dev build) shows "Invalide sourceFormat: unknown", nightly shows "Bind must be called on a function". It errors on both, so it cannot "render as data" in either build |
| E15 | Columns `__proto__`, `a.b`, unicode, `constructor`, `""` | ECharts shows "Cannot read properties of undefined (reading 'coordDim')" on **both** branch and nightly (pixel-identical). `__proto__` cannot be checked through `getOption()` (ECharts' clone drops it); a unit test covers it (`arrowDataset.test.ts:518`) |
| B7 complex / object() | "Unconvertible" frame candidates | Auto-converted to strings by `fix_arrow_incompatible_column_types` (same as st.dataframe), so no error. Only int > int64 reaches the new error |

### Blocked tests
| ID | Scenario | Reason |
|----|----------|--------|
| — | `make run-e2e-test e2e_playwright/st_echarts_chart_test.py` | Needs `make frontend-fast` (static build is stale); not run, to keep the worktree untouched. The new e2e scenario is covered in substance by I1-I4 and E3 above |

## Issues found

### Issue 1: "Show data" on a responsive chart shows the media-override frame, not the frame on screen
- **Severity:** Low-Medium (the table can show different data from the chart in the standard `baseOption` + `media` layout)
- **Test ID:** F9b
- **Description:** The first proto dataset (which Show data uses) follows the Python walk order: option, **its `media`**, then `baseOption`, and so on. ECharts' standard responsive layout has `baseOption` and top-level `media`, so a media override frame comes before the base frame. On a wide screen the chart shows the base frame while the table shows the narrow-screen frame.
- **Steps to reproduce:**
  1. `st.echarts_chart({"baseOption": {"dataset": {"source": df_a}, "xAxis": {"type": "category"}, "yAxis": {}, "series": [{"type": "bar"}]}, "media": [{"query": {"maxWidth": 400}, "option": {"dataset": {"source": df_b}}}]})` at full width.
  2. Click "Show data".
- **Expected:** Table shows `df_a` (rows a, b, c), the data on screen.
- **Actual:** Table shows `df_b` (rows x, y). Chart option rows are a, b, c.
- **Where:** `lib/streamlit/elements/echarts_chart.py:370-375` (`_iter_option_variants` yields top-level media before `baseOption`) feeds `frontend/lib/src/components/elements/EChartsChart/arrowDataset.ts:466` (`datasets[0]`). Possible fixes: walk `baseOption` before media when ordering, or pick the first dataset of a non-media variant for the viewer.
- **Related UX note:** on a timeline chart with per-tick frames, Show data always shows tick 0, even at tick 2 (it matches "first dataframe dataset" but may surprise users; consider the current tick or documenting it).
- **Screenshot:** `shots/F9_media_wide_show_data.png`

### Issue 2: The table re-opens on its own after the dataframe dataset comes back
- **Severity:** Low
- **Test ID:** I6b
- **Description:** If a rerun removes the dataframe dataset while the table is open, the chart correctly shows again. `isShowingData` stays `true`, though, so when a later rerun brings a dataframe back, the table opens again without a click.
- **Steps to reproduce:** Use a chart whose source switches between a df and inline records based on a checkbox. Click Show data, tick the checkbox (records: chart shows), then untick it (df again).
- **Expected:** Chart stays visible.
- **Actual:** Table re-opens.
- **Where:** `frontend/lib/src/components/elements/EChartsChart/EChartsChart.tsx:523-527` (`isDataViewOpen = isShowingData && dataViewData !== null`, and `isShowingData` is never reset). Fix: reset `isShowingData` when `dataViewData` becomes `null`, for example by keying the state on the dataset.
- **Screenshot:** `shots/I6b_readded_dataset.png`

### Issue 3: Leaving fullscreen while the table is open keeps the fullscreen height and overlaps the next elements (same in Vega)
- **Severity:** Low (Vega has the same behavior, so it is not a regression; it is more visible here because ECharts element containers have a fixed height)
- **Test ID:** V3b
- **Steps to reproduce:** On a chart with `height=250`, open Fullscreen, click Show data, press Esc.
- **Expected:** Table returns to 250 px.
- **Actual:** The grid stays 842 px tall inside a 250 px element container and covers the following charts. "Show chart" fixes it.
- **Where:** `EChartsChart.tsx:529-531` captures the measured `height` while fullscreen, and `:547` falls back to it after `fullScreenHeight` clears. Vega has the same logic at `ArrowVegaLiteChart.tsx:614-616`. Possible fix: record the non-fullscreen height, or ignore captures made while `isFullScreen`.
- **Screenshot:** `shots/V3_echarts_viewport_after_exit.png`

### Issue 4 (cosmetic, same in Vega): 8 px layout jump for a stretch chart whose stretch falls back to the minimum height
- **Severity:** Low
- **Test ID:** V2b
- **Description:** A `height="stretch"` chart inside a content-height `st.container` inside a fixed-height container measures 350. The `stDataFrame` wrapper of the table is 358 (grid 350), so the block grows by 8 px. `st.line_chart(height="stretch")` in the same setup behaves identically. A real stretch in a fixed container (388 = 388) has no jump.

### Issue 5 (a11y, same in Vega): Keyboard focus moves to `<body>` after Show data / Show chart
- **Severity:** Low
- **Test ID:** I7
- **Description:** The activated button disappears and focus falls back to `BODY`, so keyboard users lose their place. `st.line_chart` does the same. Consider moving focus to the counterpart button (Show chart / Show data) or the grid.

### Observations (no action required, or worth documenting)
- **Show data table vs chart labels for `pd.cut`:** the chart shows `"(0, 1]"`, but the table (st.dataframe rendering, unchanged from nightly) shows `{"left": 0, "right": 1}`. A datetime categorical shows epoch ms in st.dataframe's CSV. The `isIntervalType` change does not change st.dataframe output (A/B of a `pd.cut` frame matches nightly).
- **Time-of-day columns** become epoch ms on 1970-01-01 (`08:30` becomes `30600000`). The product spec's mapping list doesn't cover them, while st.dataframe shows `08:30:00.000`. Consider documenting this.
- **int64/uint64 above 2^53** lose precision (`2**53+1` becomes `9007199254740992`). JS numbers can't hold them; the old path did the same.
- **Improvement over nightly:** a frame mixing pandas extension/Arrow dtypes (`string[pyarrow]`, `ArrowDtype(list/struct/duration/date64/decimal)`, IntervalArray) crashed on nightly with a raw pandas `IndexError`. The branch renders it.
- Error UI for the bigint case: the message is clear ("...could not be converted for display... Unable to convert dataframe to Arrow table. Python int too large to convert to C long"), but the chained pyarrow traceback is long (`shots/E_errors_raw_big.png`).
- Data change (new hash) re-applies the option with `notMerge`, so zoom and legend reset. This is expected for a data change; unrelated reruns keep state.

## Recommendations
1. Choose the Show data frame from the base variant: order `baseOption` before top-level `media`, or skip media variants when picking the viewer dataset (Issue 1). Consider documenting the timeline "tick 0" behavior.
2. Reset `isShowingData` when `dataViewData` becomes `null` (Issue 2).
3. Optional, shared with Vega: don't capture the table height while fullscreen (Issue 3); move focus to the counterpart toggle button (Issue 5).
4. Docs: say in the spec mapping list that time-of-day becomes epoch ms, or map it to `HH:mm:ss.SSS`.
5. Before merge: `make frontend-fast` + `make run-e2e-test e2e_playwright/st_echarts_chart_test.py`, and add the `update-snapshots` label for the new `st_echarts_chart-arrow_dataset` snapshot.

## Notes
- Artifacts: app `work-tmp/qa/test_app.py` (`?only=<section>`), scripts `qa_test.py` (groups), `qa_backend.py`, `qa_polars.py`, `qa_cross.py`, probes `probe_*.py`, screenshots `work-tmp/qa/shots/`, logs `run_*.log`, structured results `results_*.json`, plan `test-plan.md`.
- Debug session logs: `work-tmp/debug/20261026-214307-test_app.py-40017/`. The frontend log only has known noise ("Cannot send rerun backMessage...", React Aria label warnings, Vega "Infinite extent" from `st.line_chart`). No ECharts or hydration errors.
- The live option is read through the app's own Vite pre-bundled `echarts` module (`/node_modules/.vite/deps/echarts.js?v=<hash>` + `getInstanceByDom`). Table contents come from the grid's Download as CSV (with `window.showSaveFilePicker` deleted so the Blob fallback runs).
- Polars is not in the venv; it was tested with `uv run --with polars` (AppTest), and the resulting `to_arrow()` table was rendered in the browser as a `pa.Table` (same bytes as the Polars path).
- No product code or git state was changed. Both servers (make debug on 3001/8501 and nightly on 8650) are stopped.
