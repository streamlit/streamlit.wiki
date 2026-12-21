> **Note:** The merged code in [PR #18496](https://github.com/streamlit/streamlit/pull/18496) is authoritative. The code sketch below differs slightly: the final `pruneRedundantDomainFields` returns copies instead of mutating the spec, and it doesn't normalize the `{data, fields: [names]}` shorthand.

# #16614: Vega "Infinite extent" console warnings — implementation plan

Issue: https://github.com/streamlit/streamlit/issues/16614 (open, assigned to us)
Researched on develop `d69b1e3454` (2026-12-21), vega 6.2.0 / vega-lite 6.4.2 / vega-embed 7.x.

## TL;DR

The warning has **two independent causes**. The issue's triage hypothesis covers only one of them,
and it no longer applies to the issue's own Altair snippet:

| Cause | Who hits it | When |
|---|---|---|
| **A. Unnamed Arrow data is inserted after vega-embed's first run** | `st.vega_lite_chart(df, spec)`, specs with inline `data.values` (the backend moves them to `proto.data`), Altair charts with inline `alt.Data(values=...)` | Every `createView` (first render, and every re-embed, e.g. width changes) |
| **B. A selection-filtered "highlight" layer is part of the shared scale domain** | builtin `st.line_chart` (`_add_improved_hover_tooltips`), every `st.metric(chart_data=...)` sparkline, Altair charts using the "nearest point + `transform_filter`" pattern | Every first run, **every data swap / metric re-embed, and every hover-out** |

The issue snippet (`st.altair_chart(alt.Chart(df).mark_bar()...)`) logs **0 warnings on develop**: since
#16886 (released in 1.64.0) named Arrow datasets are merged into `spec.datasets` before `embed()`.
The report was filed against 1.62.0. The remaining noise comes from cause A for `st.vega_lite_chart`
and from cause B, which accounts for most of the dashboard noise (metrics + line charts, on every
`run_every` tick and every mouse-out).

**Chosen fix (frontend only, no backend, proto, or API change):** two small changes to the compiled
Vega spec, applied through vega-embed's `patch` option (runs after the Vega-Lite compile and before
`vega.parse`, so before the first dataflow run):

1. **Inline unnamed rows** (`useVegaEmbed.ts`): write the unnamed Arrow rows into the compiled
   default dataset entry (`values`) instead of `view.insert()`-ing them after the first run.
2. **Prune redundant union-domain refs** (new shared `pruneRedundantDomainFields.ts`, used by
   `useVegaEmbed.ts` and `Metric.tsx`): in a continuous scale's multi-field domain, drop a
   `{data, field}` ref whose dataset is a filter-only subset of another ref with the same field.
   The union extent is unchanged by construction, and the empty highlight dataset no longer gets an
   `Extent` operator, so it can't warn.

Offline, across 189 compiled chart specs (every Vega chart in 12 e2e apps plus synthetic metric,
line, Altair, and stats specs), this removes 223 of 238 warnings, leaves **every scale domain
identical**, and leaves the **rendered SVG identical** for all specs except one, where only the DOM
order of identical axis grid lines differs. The remaining 15 warnings come from intentionally empty
charts or from URL-loaded data.

## 1. Reproduction

Files (all in `work-tmp/`, gitignored):

- `bug-16614-repro.py`: repro app. Pick a case with `?case=<name>`:
  - altair: `altair_bar` (issue snippet, pandas), `altair_line`, `altair_interactive`,
    `altair_selection`, `altair_interval_selection`
  - vega-lite: `vega_lite` (`st.vega_lite_chart(df, spec)`), `vega_lite_inline` (spec `data.values`)
  - builtin charts: `line_chart`, `bar_chart`, `area_chart`, `scatter_chart`
  - metric: `metric_line`, `metric_bar`, `metric_area`
  - empty charts: `empty_bar_chart` (`st.bar_chart(pd.DataFrame())`), `empty_line_chart_cols`,
    `empty_altair`
  - `dataframe_stats` (column-menu statistics histogram)
  - `swap`: button-driven reruns A→B (same shape), →empty, empty→data, data→data
  - `fragment`: `run_every=1` fragment with metric, line chart, and Altair chart
  - `e2e:<app>`: runs `e2e_playwright/<app>.py` unchanged
- `bug-16614-count-warnings.py`: Playwright counter. It prints the "Infinite extent" warning count
  and field names per case, including 3 hover-in/out cycles for line charts and metrics, the
  statistics histogram, swap steps, fragment ticks, and 5 e2e app pages, followed by a TOTAL.
- `bug-16614-before.txt`: before output plus ordering evidence (temporary `console.log` markers
  around `embed()` / insert / `updateView`, and a dump of the compiled scale domains and datasets).
- `bug-16614-vega-analysis.mjs`, `bug-16614-specs.json`, `bug-16614-e2e-specs*.json`,
  `bug-16614-offline-analysis.txt`: headless Vega harness (Node, real vega and vega-lite from
  `frontend/node_modules`). It compares the current behavior with the candidate fix (first run,
  same-shape swap, hover-out) and checks that scale domains and SVG output are equal.
- Helpers: `bug-16614-hover.py`, `bug-16614-dump-specs.py`, `bug-16614-dump-e2e-specs.py`
  (AppTest, so every e2e chart spec is dumped with its Arrow data inlined),
  `bug-16614-autosize-check.mjs`, `bug-16614-bench.mjs`.

Run:

```bash
make debug work-tmp/bug-16614-repro.py            # read the printed App URL
uv run python work-tmp/bug-16614-count-warnings.py http://localhost:<port>
node work-tmp/bug-16614-vega-analysis.mjs                                   # synthetic specs
node work-tmp/bug-16614-vega-analysis.mjs work-tmp/bug-16614-e2e-specs.json # all e2e chart specs
```

Polars could not be installed in this environment (free-threaded CPython 3.14t, no wheel). Pandas
goes through the same frontend path (a named Arrow dataset), and the issue itself says pandas
behaves the same.

### Before (browser, develop)

| Case | Warnings | Fields |
|---|---|---|
| altair_bar / line / interactive / selection / interval | 0 | — |
| vega_lite, vega_lite_inline | 2 each | `y_start`, `y_end` |
| line_chart | 2 (+6 per 3 hover-outs) | `index -- streamlit-generated`, `value -- streamlit-generated` |
| bar / area / scatter_chart | 0 | — |
| metric_line / bar / area | 2 each (+6 per 3 hover-outs) | `x`, `y` |
| empty_bar_chart | 3 | `DOES_NOT_EXIST -- streamlit-generated` (+`_start`/`_end`) |
| empty_line_chart_cols | 6 | `a` ×3, `index` ×3 |
| empty_altair | 2 | `y_start`, `y_end` |
| dataframe_stats (histogram open) | 0 | — |
| swap: initial / A→B / B→empty / empty→data / data→data | 4 / 4 / 10 / 4 / 4 | line + metric (+altair on →empty) |
| fragment `run_every=1`: initial / next ~5 s | 8 / 20 | 4 per tick (metric x,y + line index,v) |
| e2e:st_vega_charts_width / st_vega_lite_chart / st_altair_chart / st_line_chart / st_metric | 39 / 39 / 2 / 37 / 12 | |
| **TOTAL** | **230** | |

## 2. Root cause (with evidence)

`WARN Infinite extent for field "f"` comes from Vega's `Extent` transform
(`vega-transforms` `Extent.transform`). It fires when the extent over a dataset's field has no
finite values, most commonly because the dataset is **empty** at that point in the dataflow. For a
quantitative or temporal scale whose domain unions several data refs (`{fields: [...]}`),
vega-parser's `numericMultipleDomain` creates one `Extent` per `(data, field)` ref and combines them
with `MultiExtent`, so a single empty ref warns even though the combined domain is fine.

vega-embed's `embed()` always runs the view once (`await view.initialize(...).runAsync()`). There is
no option to skip that run. It does accept `patch` (a function over the compiled Vega spec, applied
before `vega.parse`) and `logger`/`logLevel`.

### Cause A: unnamed Arrow data arrives after the first run

`useVegaEmbed.createView` merges *named* Arrow datasets into `spec.datasets` before `embed()`
(since #16886). *Unnamed* data (`element.data`, i.e. `proto.data`) is still inserted after `embed()`
resolves (`createdView.insert(defaultDataNameRef.current, dataObj)` followed by `runAsync()`).
`lib/streamlit/elements/vega_charts.py` moves the spec's top-level `data` / `data.values` into
`proto.data`, so this path covers `st.vega_lite_chart(df, spec)`, specs with inline values, and
Altair charts built on inline values.

Evidence (`bug-16614-before.txt`, case `vega_lite`): both warnings are logged between "embed start"
and "embed done". The compiled spec has `data: source (no values) | data_0<-source:stack,filter` and
`y={"data":"data_0","fields":["y_start","y_end"]}`. Only then does createView insert the 4 rows. The
`altair_bar` case has `98e0…[values:3]` in the compiled spec and no warnings.

### Cause B: an empty, selection-filtered highlight layer in the shared domain

Both Streamlit-owned specs use the same three-layer hover pattern:

- builtin `st.line_chart`: `lib/streamlit/elements/lib/built_in_chart_utils.py`
  `_add_improved_hover_tooltips`: a base line, invisible detection points with a
  `selection_point(nearest=True, empty=False, clear="mouseleave")`, and
  `highlighted_points = chart.mark_point(...).transform_filter(nearest)`. #13156 chose the filter
  layer deliberately for hover performance.
- `st.metric` sparkline: `Metric.tsx` `getMetricChartSpec`, layer `${baseName}_highlighted_points`
  with `filter: {param: hover_selection, empty: false}`.

Vega-Lite unions each layer's dataset into the shared x/y scale domains:

```text
line_chart: x={"fields":[{data_0,index},{data_1,index},{data_2,index}]}
  data_1 <- data_0 : filter(valid)
  data_2 <- data_0 : filter(vlSelectionTest(param_1_store)), filter(valid)   <- empty until hover
metric_bar: y={"fields":[{data_1,y_start},{data_1,y_end},{data_2,y},{data_3,y}]}
  data_3 <- source_0 : filter(vlSelectionTest(hover_store)), filter(valid)    <- empty until hover
```

`data_2` / `data_3` are empty whenever nothing is hovered, so their `Extent` warns:

- on the first run (data is already inline here, so this is not cause A);
- on every data change, because the filtered dataset is re-evaluated: `updateView` for line charts
  and the full re-embed the metric does on every `chart_data` change. In the browser that is
  2 warnings per line chart per rerun and 2 per metric per `run_every` tick;
- on every hover-out, because `mouseleave` clears the selection and empties the dataset again. In
  the browser that is 2 more per hover-out per line chart or sparkline.

bar/area/scatter builtin charts have no highlight layer and log nothing. Upstream knows this
pattern: vega-lite#6922 (open, P4, maintainer: "only a warning and can be ignored") and #6266.

### Per element

| Element | Cause | Notes |
|---|---|---|
| `st.altair_chart(alt.Chart(df))` | none on develop | Named datasets are inlined since #16886. Inline `alt.Data(values=…)` → A. User nearest-highlight layers → B. URL data (`alt.Chart(url)`) loads async, so its first run still warns (e2e `st_altair_chart` geoshape: `population`). Out of scope. |
| `st.vega_lite_chart(df, spec)` / spec `data.values` | A | Also each re-created view, e.g. width-driven re-embeds (39 on e2e `st_vega_charts_width`) |
| builtin `st.line_chart` | B | Load + every swap + every hover-out |
| builtin bar / area / scatter | none | — |
| `st.metric(chart_data=…)` | B | Per embed (every `chart_data` change) + every hover-out |
| dataframe statistics histogram | none | Single layer with inline values: 0 warnings in the browser and offline. No change needed. |
| Data-swap path (#17793) | B for line charts; A not involved | A→B: line chart 2, Altair 0. →empty: real empty data warns (expected). |
| Intentionally empty charts | legitimate | `st.bar_chart(pd.DataFrame())` 3, empty-column line chart 6 (2 after the fix), empty Altair 2, data→empty swaps. These remain; see Risks. |

## 3. Chosen fix

### 3.1 Inline unnamed rows before the first run (`useVegaEmbed.ts`)

In `createView`, compute `const inlineRows = getInlineData(compiledData)` before `embed()` and add a
`patch` to the embed options:

```ts
let isInlineDataInSpec = false
const options = {
  ...,
  // Runs after the Vega-Lite compile and before vega.parse, so the view's
  // first run already has the rows.
  patch: (vgSpec: VgSpec): VgSpec => {
    const name = getDefaultDataName(datasetNames, vgSpec)   // existing heuristic, moved up
    const entry = inlineRows ? vgSpec.data?.find(d => d.name === name) : undefined
    if (entry && !("source" in entry) && !("url" in entry) && !("format" in entry)) {
      entry.values = [...(entry.values ?? []), ...inlineRows]
      isInlineDataInSpec = true
    }
    return pruneRedundantDomainFields(vgSpec)
  },
}
```

- The current default-dataset heuristic (single named dataset → that name; no named datasets and
  `vgSpec.data` present → `"source"`; otherwise keep the ref) moves into a small helper that both the
  patch and the post-embed code use, so `defaultDataNameRef` keeps its value.
- After `embed()`, call `createdView.insert(defaultDataNameRef.current, dataObj)` **only when
  `!isInlineDataInSpec`**. The fallback covers string (URL) specs, compiled specs with no such entry,
  and entries with `source`/`url`/`format`, and behaves exactly like today.
- Appending to existing `values` (single-named-dataset + unnamed-data combination) gives the same
  rows `view.insert()` produces today.
- Keep `prevDataRef = compiledData` etc. unchanged, so the swap path (`syncViewData`/`updateView`)
  is unaffected. `view.data("source", …)` and `view.remove("source", …)` work the same on a
  values-backed dataset, as they already do for Altair's named datasets.
- Update the comment at "Unnamed Arrow table data is inserted after embed".
- Why `patch` rather than adding the rows to the Vega-Lite spec (`datasets.source` +
  `data: {name: "source"}`): the patch writes into exactly the Vega dataset that `insert()` targets
  today. The Vega-Lite input stays as it is, so data naming, `getZoomStores`, copy-to-clipboard, and
  layered/concat inheritance don't change.

### 3.2 Prune redundant union-domain refs (new `pruneRedundantDomainFields.ts`)

New pure module in `frontend/lib/src/components/elements/ArrowVegaLiteChart/`. It has type-only
imports from `vega`, so `Metric` keeps lazy-loading Vega.

```ts
/**
 * Vega-Lite unions every layer's dataset into a shared scale's domain. A layer that filters
 * its data by a selection (such as a hover highlight with `empty: false`) is empty until the
 * selection is set, and Vega logs "Infinite extent" for every empty extent: on the first run,
 * on each data change, and each time the selection clears. Its rows are a subset of another
 * layer's rows in the same domain, so dropping its ref leaves the domain unchanged.
 */
export function pruneRedundantDomainFields(spec: VgSpec): VgSpec
```

Algorithm (prototype in `work-tmp/bug-16614-vega-analysis.mjs`):

1. Collect data definitions by name from the top-level `data` and from nested group marks'
   `data` (recursively via `marks`).
2. `lineage(name)`: follow `source` while the definition has a string `source`, no
   `values`/`url`/`format`/`on`, and only `{type: "filter", expr: string}` transforms. Return
   `{root, filters: exprs[]}`. Anything else is its own root with no filters.
3. For each scale (top level and group marks) with a `domain.fields` array whose type is continuous
   (`undefined`/linear, log, pow, sqrt, symlog, time, utc, sequential; skip ordinal, band, point,
   bin-ordinal, quantile, threshold, and signal-valued types): normalize string fields to
   `{data: domain.data, field}`. A ref `r` is redundant if another ref `o` in the same domain has the
   same field, the same root, and `o.filters ⊆ r.filters`. For identical sets, keep the first. Keep
   every non-ref entry (literal arrays such as the area `y2` datum `[1]`, signal refs).
4. If anything was dropped, set `scale.domain = {...rest, fields: kept}` (drop `data` once fields are
   normalized; keep `sort` etc.). Never touch `domainRaw`, `domainMin`/`Max`/`Mid`, `zero`, `nice`.
5. Mutate and return the spec. vega-embed compiles a fresh Vega spec for every embed.

Correctness: `r`'s rows are a subset of `o`'s rows with identical field values (filters don't change
tuples), so `extent(r.f) ⊆ extent(o.f)` and the union is unchanged. The function is restricted to
extent-based (continuous) domains because ordinal and quantile multi-domains aggregate counts or
values, where duplicates matter. Dropping the ref also removes an `Extent`/`MultiExtent` dependency
that each hover touched.

Use it in:

- `useVegaEmbed.ts`: inside the `patch` above.
- `Metric.tsx`: `embed(chartElement, spec, { ..., patch: pruneRedundantDomainFields })`.
- `StatisticsChart.tsx`: no change. It has a single layer and logs 0 warnings.

### Expected after counts (`bug-16614-count-warnings.py`)

0 for every non-empty case, including hover in/out, swap A→B / empty→data / data→data, fragment
ticks, `e2e:st_vega_charts_width`, and `e2e:st_metric`. What remains: `empty_bar_chart` 3,
`empty_line_chart_cols` 2 (down from 6), `empty_altair` 2, swap B→empty 4 (Altair 2 + line chart 2,
both with truly empty data; the metric adds 0), `e2e:st_vega_lite_chart` only its empty chart,
`e2e:st_line_chart` only `st.line_chart()` (`DOES_NOT_EXIST`), and `e2e:st_altair_chart` 2 (URL
geoshape, async load).

## 4. Rejected alternatives

| Alternative | Why not |
|---|---|
| Lower Vega's log level (`logLevel: vega.Error` / `view.logLevel`) | Hides every Vega warning, including real ones: misspelled or missing quantitative fields (which log this same message), "Scale bindings are currently only supported for …" (logged today by builtin bar charts), selection and projection warnings. |
| Custom `logger` that drops only "Infinite extent" | The message has no dataset context, so it would also hide real user-spec problems (wrong field name, all-null column). It doesn't fix anything, only hides it. |
| Silence the logger only during the initial empty run | Covers cause A only. Cause B fires after creation (swaps, hover-out, metric re-embeds), and the race and restore logic adds state for a cosmetic issue. |
| Build the `vega.View` ourselves (`vega.parse` + `new View`, insert, then run) or a `viewClass` that defers the first run | Re-implements vega-embed features we rely on (tooltip handler, `fit-x`/`fit-y` autosize classes, config/theme merge, usermeta embed options). Doesn't fix B. `patch` gives the same "data before first run" result in one function. |
| Put unnamed rows into the Vega-Lite spec (`datasets.source`, `data: {name:"source"}`) | Works, but changes the Vega-Lite input (top-level data inheritance in layer/concat specs, the spec used by `getZoomStores`). The Vega-level patch matches today's `insert()` exactly. |
| Rewrite the highlight layers as conditional opacity (metric + builtin line chart) | Changes hover behavior and the performance trade-off #13156 chose on purpose. Needs a backend change and a frontend change, and doesn't help user Altair charts with the same nearest/rule pattern (the Altair docs' multi-line tooltip example warns too). |
| Explicit `scale.domain` for metric sparklines | Metric-only. It re-implements Vega's extent and stack logic (bar's zero baseline, area `y2`), and line charts and user charts still warn. |
| `resolve: {scale: independent}` for highlight layers | Puts the highlighted points at wrong positions. |
| Fix upstream (vega-lite#6922) | Open since 2020 at P4, with maintainers saying "ignore". Not something we can wait on. |

## 5. Files to change

- `frontend/lib/src/components/elements/ArrowVegaLiteChart/pruneRedundantDomainFields.ts` (new)
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/pruneRedundantDomainFields.test.ts` (new)
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.ts`: `patch` option,
  conditional post-embed insert, default-name helper, comments
- `frontend/lib/src/components/elements/ArrowVegaLiteChart/useVegaEmbed.test.ts`: new tests
- `frontend/lib/src/components/elements/Metric/Metric.tsx`: `patch: pruneRedundantDomainFields`
- `frontend/lib/src/components/elements/Metric/Metric.test.tsx`: new test
- `e2e_playwright/st_metric_test.py`, `e2e_playwright/st_vega_charts_width_test.py`: console tests
  (no app changes, no snapshots)

No changes to `loadVegaEmbed.ts`, `StatisticsChart.tsx`, the backend, protos, AppTest, or typing
tests (no API change).

## 6. Test strategy

### Unit tests (vitest), each failing without the fix

`pruneRedundantDomainFields.test.ts` compiles real Vega-Lite specs (`compile` from `vega-lite`) and,
for the behavioral tests, runs a real headless view
(`new View(parse(spec), { renderer: "none", logger })`, the same pattern as
`useVegaLiteSelections.test.ts`), with a logger whose `warn` is a `vi.fn()`:

- Behavioral, `it.each` over (a) a builtin-line-chart-like 3-layer nearest-highlight spec, (b) a
  stacked bar with a highlight layer, (c) an area with a `y2` datum. Without pruning there is at
  least one "Infinite extent" warning (sanity check). With pruning there are none on the first run,
  after a same-shape `view.data()` swap, and after inserting and then removing a selection-store
  tuple (hover-out). `view.scale("x" | "y").domain()` is equal with and without pruning.
- Structural: only the subset refs are dropped (base ref kept). Literal-array and signal domain
  entries are kept. Ordinal/band/point/quantile scales are untouched. Single-ref domains are
  untouched. Refs through non-filter transforms (stack/formula/aggregate), an array `source`, `on`
  triggers, or different roots are kept. With identical filter sets the first ref is kept.
  `sort`/`domainRaw` are preserved.

`useVegaEmbed.test.ts` (`vega-embed` is mocked). Add a mock implementation that applies `opts.patch`
to a provided compiled spec, as vega-embed does:

- "writes unnamed rows into the compiled default dataset before the first run": with compiled
  `{data: [{name: "source"}]}`, `data[0].values` equals the inline rows and `view.insert` is not
  called. Without the fix there is no `patch` and `insert` is called.
- Single named dataset + unnamed rows: values are appended to that entry and no insert happens.
- Fallback: compiled spec without that entry (or with `url`/`source`) → `insert(defaultName, rows)`
  is still called (today's behavior).
- The patch prunes a redundant domain ref (one small delegation check).
- Existing tests ("uses single dataset name as default for inline data insert", "uses 'source' as
  default dataset name…") keep passing with the default mock, which doesn't call `patch` and so
  exercises the fallback. Retitle them if needed.

`Metric.test.tsx` (`vega-embed` is mocked, vega-lite and vega are real):

- `it.each([LINE, BAR, AREA])`: the embed options include `patch`. Applying it to
  `compile(getMetricChartSpec(...)).spec` and running a headless view logs no "Infinite extent"
  warnings on the first run or after a hover-out. Fails without the fix (`patch` is undefined).

Commands: `cd frontend && yarn test lib/src/components/elements/ArrowVegaLiteChart lib/src/components/elements/Metric`

### E2E (Playwright; no snapshots, `app` fixture, attach the listener and then `goto_app(app, app_base_url)` as `st_image_test.py` does)

- `st_vega_charts_width_test.py::test_charts_log_no_infinite_extent_warnings`: this app has no empty
  charts and covers `st.vega_lite_chart(df, spec)` with facet/row/column/hconcat/vconcat/repeat plus
  Altair. Wait until all 14 charts' graphics documents are visible (`get_vega_graphics_document`),
  then assert that no console message contains "Infinite extent". Today: 39.
- `st_metric_test.py::test_sparklines_log_no_infinite_extent_warnings`: wait for the sparklines to
  draw (`_get_metric_after_sparkline_draws`), hover the "User growth" sparkline, wait for its
  highlighted point to appear, move away (`reset_hovering`) and wait for the point to disappear (a
  deterministic sync point for the selection clear), then assert no "Infinite extent" messages.
  Today: 12 on load + 2 per hover-out.
- Optional: in `st_line_chart_test.py`, assert that a hover-in/out over a non-empty line chart adds 0
  warnings (count delta, because the app's empty `st.line_chart()` still warns on load). Unit tests
  already cover the builtin spec shape.

Run: `make run-e2e-test st_metric_test.py`, `make run-e2e-test st_vega_charts_width_test.py`
(after `make frontend-fast`). Also rerun the existing chart suites for visual regressions:
`st_altair_chart*`, `st_vega_lite_chart`, `st_vega_charts_width`/`height`, `st_line_chart`,
`st_area_chart`, `st_bar_chart`, `st_scatter_chart`, `st_chart_builtin_colors`, `st_metric`,
`st_altair_chart_basic_select`, `st_altair_chart_multiview_select`.

### Phase 2 verification

Rerun `uv run python work-tmp/bug-16614-count-warnings.py <url>` and compare with
`bug-16614-before.txt` and the expected counts above. Port the offline harness's prune to the real
module (or run the harness against it) to confirm 0 domain mismatches.

## 7. QA

A light manual QA pass is warranted, because the change touches the compiled spec of every Vega chart
(rendering is expected to be identical):

- Hover tooltips and highlight points on `st.line_chart` and on metric line, bar, and area sparklines.
- `.interactive()` zoom/pan, double-click reset, and zoom reset on data swap (#17793).
- Point and interval selections with `on_select="rerun"`, including brush restore on remount (#17744).
- `run_every` fragments, and facet/concat/repeat and `autosize: fit` `st.vega_lite_chart` charts.
- The repro app's swap and fragment cases.

A full `qa-testing-feature` run isn't needed. Existing e2e snapshot suites cover visuals broadly.

## 8. Risks

- **Domain change by pruning**: union-preserving by construction (filter-only subset, same field,
  continuous scale). Offline: 0 domain mismatches across 189 specs (12 synthetic + 147 from 8 e2e
  chart apps + 28 from selection, color, and title apps), and identical SVG except one axis-grid DOM
  order. If a future Vega-Lite emits a different structure, the patch drops fewer refs and the
  warnings come back. It never changes a domain.
- **Selections / zoom (`bind: "scales"`)**: selection stores aren't in domains, `domainRaw` is never
  touched, and zoom-store reset (`view.remove(store)`) and brush restore don't change.
- **Data-swap path**: `updateView` is unchanged. Inlining only affects `createView`.
  `prevDataRef = compiledData` is unchanged.
- **Empty datasets**: still warn, which is legitimate. The chart really has no data, and the same
  message flags real problems such as a misspelled field. Optional follow-up (not in this PR): give
  the builtin empty-chart placeholder (`DOES_NOT_EXIST` fields) an explicit domain so
  `st.bar_chart(pd.DataFrame())` stays quiet.
- **URL-loaded data** (e.g. Altair geoshape from `./app/static/...`): Vega loads it asynchronously,
  so the first run warns. Out of scope.
- **`autosize: fit` layout with inline data**: the first layout pass already sees the data. The
  final size matches (checked with `bug-16614-autosize-check.mjs`). Only the DOM order of identical
  grid lines differs. Pixel snapshots are unaffected.
- **Performance**: pruning is linear in #data + #scales, once per embed. Inlining skips one
  empty-data render pass. A Node micro-benchmark (9k-row builtin line chart, first run + hover
  in/out) shows no measurable difference (within ±10% noise). Metric keeps lazy-loading Vega (the
  prune module has type-only imports). Check with `make frontend-knip` and the metric lazy-load
  e2e/perf checks from #17853.
- **usermeta embed options**: `sanitizeUsermetaEmbedOptions` keeps only theme, renderer, and
  padding, so a spec can't override our `patch`.

## 9. PR notes

- Title idea: `[fix] Avoid Vega "Infinite extent" console warnings for charts with data`.
  Labels: `change:bugfix`, `impact:users`. Closes #16614.
- Mention that the issue's literal Altair snippet has been fine since 1.64.0 (#16886). The PR covers
  the remaining paths: `st.vega_lite_chart` data, builtin line charts, metric sparklines, and user
  layers filtered by a selection.
- No new API, so no spec needed.
