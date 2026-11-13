# Charting in Streamlit: capability and positioning reference

A comparison of **all twelve** first-party chart and diagram commands, scoped
deliberately to *what is actually reachable through our Python API* rather than
what the upstream libraries can do standalone. The two differ more than any
upstream documentation suggests: our Vega integration is *better* at large data
than Altair is by default, our ECharts integration now ships dataframes as Arrow
and reports selections, and two commands are effectively unusable in dark mode.

The second half proposes **positioning copy** for `docs/` and the
`developing-with-streamlit` skill, so we can answer "which chart command should
I use?" consistently. The skill's `references/charts.md` implements it.

*Last full audit: 2026-10-30 against `develop` at `66731a35c6`. First written
2026-09-04. Positioning updated 2026-11-13 (PR #18006): `st.echarts_chart` is
now the recommended default, ahead of the Vega-based charts.*

## Bottom line

**Recommend `st.echarts_chart` as the default chart command.** The ranking is
**ECharts > built-in charts > Altair / Vega-Lite > Plotly > others**: ECharts for
new charts and every chart on a dashboard, the built-in charts (`st.line_chart`
and friends) for a quick one-line view, `st.altair_chart` / `st.vega_lite_chart`
for Vega-Lite-only features (faceting, statistical transforms, in-browser
linked brushing) or an existing spec, **Plotly as a specialist** for 3D and
scientific charts and existing figures, and **`st.pyplot` as legacy**. ECharts
and Vega-Lite are both themed end to end, including runtime light/dark
switches, ship dataframes as Arrow (ECharts through `dataset.source`), report
selections to Python, and need no extra Python package. ECharts wins the
default because it covers the widest range of chart types, animates data
changes, has built-in zoom (`dataZoom`), and stays fastest with large data.

The twelve commands fall into **five categories**, and most of the questions
people ask are really "which category?"

| Category | Commands | Engine | Stance |
|---|---|---|---|
| Convenience layer over Vega-Lite | `st.line_chart`, `st.bar_chart`, `st.area_chart`, `st.scatter_chart` | Vega-Lite (same as `st.altair_chart`) | Quick one-line views (rank 2) |
| General-purpose charting | **`st.echarts_chart`** | ECharts | **Default** (rank 1) |
| | `st.altair_chart` / `st.vega_lite_chart` | Vega-Lite | Vega-Lite-only features, existing specs (rank 3) |
| | `st.plotly_chart` | plotly.js | Specialist: 3D, scientific, existing figures |
| Geospatial | `st.map` (convenience), `st.pydeck_chart` | deck.gl | Only maps option |
| Diagrams, not data charts | **`st.mermaid_chart`** (preferred), `st.graphviz_chart` | mermaid, Graphviz (WASM) | Prefer mermaid |
| **Legacy — discourage** | `st.pyplot` | matplotlib → static PNG | Existing figures only |

`st.map` graduates to `st.pydeck_chart` on the same engine: the convenience
command has a restricted parameter set, no selections, and no `key`. The simple
charts share Vega-Lite with `st.altair_chart`, but when one runs out of options
the guidance now moves it to `st.echarts_chart`, and reserves `st.altair_chart`
for Vega-Lite-only features.

**Prefer one engine per page.** The engines differ in tooltip style, legend
behavior, toolbars, zoom gestures, and selection gestures, even when all of them
use the Streamlit theme, so mixing them costs some consistency. It is a
preference, not a rule: combine engines when a chart needs a type or feature
the page's main engine lacks. Recommend `st.echarts_chart` for every chart on
the page, simple line, bar, area, and scatter charts included. The built-in
charts stay Vega-based (an ECharts engine for them was considered and
rejected), so they are only a quick shortcut on a page without ECharts charts;
where ECharts charts exist, simple charts should be ECharts too. A single Altair chart for a
Vega-Lite-only feature (for example faceting) on an ECharts page is fine. In an
existing Vega-based app, small changes can stay on Vega; move the page to
ECharts when its charts are reworked. The simple charts and `st.altair_chart`
share one engine, so mixing those two is always fine. `st.metric` sparklines
and dataframe chart columns are fine next to either engine.

**Dashboards use ECharts.** Recommend `st.echarts_chart` for every chart on a
dashboard: filter changes tween from old to new values, time series get a
`dataZoom` slider, gauges and funnels match the line and bar charts, and canvas
keeps many charts fast. Add an `st.altair_chart` only for a chart that needs a
Vega-Lite-only feature such as faceting. Every dashboard template in the skill
uses `st.echarts_chart`.

Three pairings carry an explicit preference rather than a neutral description:

- **Prefer `st.echarts_chart` over `st.plotly_chart`** for everything outside
  Plotly's specialist niche. ECharts covers the same business and dashboard
  chart types (gauge, funnel, sankey, sunburst, treemap, candlestick,
  waterfall-like stacks) plus graphs, trees, and chord diagrams that Plotly
  lacks. Its chunk is ~4× smaller (369 KB vs. 1,380 KB gzipped), it needs no
  Python package, its dataframes travel as Arrow, keyed selections survive data
  changes (Plotly's reset whenever the figure changes, key or not), and it has
  no WebGL context ceiling. Plotly's
  real advantages are 3D, volumetrics, a few scientific traces, and the cheapest
  Python-side serialization.
- **`st.pyplot` is legacy and should be discouraged for new charts.** It costs
  ~45 ms of *server* CPU per rerun versus 0.4 ms for `st.plotly_chart` and
  1.5 ms for a 100k-row `st.echarts_chart` (measured, see
  [Part 4](#part-4--the-legacy-escape-hatch-stpyplot)), and is a non-interactive
  raster. Critically, its theming gap is **structural rather than unfinished** —
  it bakes pixels in Python, where the active theme is unknowable and a runtime
  light/dark toggle cannot reach it — so it will never look native no matter
  what we build. It remains the right answer for exactly one job: displaying a
  matplotlib or seaborn figure a user already has.
- **`st.mermaid_chart` should be preferred over `st.graphviz_chart`** wherever
  the diagram can be expressed in mermaid. Mermaid is themed and dark-mode
  aware, shows real in-app error messages, and has a maintained spec. Its old
  weight advantage has mostly gone: mermaid 12 defaults to the ELK layout, so a
  flowchart now loads ~475 KB against graphviz's 576 KB. Reserve graphviz for
  diagrams that genuinely need its layout engines or cluster support.

Among the three general-purpose integrations:

| Command | The job it wins | The reason |
|---|---|---|
| `st.echarts_chart` | The default: everyday and dashboard charts, plus relationship, hierarchy, and flow charts (with click-through), business chart types, dashboard chrome, animated updates, dense canvas rendering | Native force-directed graphs, trees, chord, sankey, gauges, plus `dataZoom`/`toolbox`/`visualMap` without host code, data changes that animate from old to new values, and `on_select` that reports graph and sankey nodes and edges separately |
| `st.altair_chart` / `st.vega_lite_chart` | Statistical exploration, small multiples, in-browser linked multi-view analysis, existing Vega-Lite specs | Transforms, faceting, and cross-filtering are language features, and our Arrow transport removes Altair's usual data-size ceiling |
| `st.plotly_chart` | 3D, volumetric, and a few scientific charts; an existing Plotly figure | We ship the **full** plotly.js, so every trace type works — including the 3D suite nothing else here has |

Four cross-cutting findings that matter more than any single chart type:

1. **Only five of twelve commands report events to Python** —
   `st.plotly_chart`, `st.altair_chart`, `st.vega_lite_chart`,
   `st.pydeck_chart`, and `st.echarts_chart`. The other seven are display-only.
   Each of the five enables selection differently (see
   [Events and selections](#events-and-selections-five-of-twelve)).
2. **`st.pyplot` and `st.graphviz_chart` are effectively broken in dark mode.**
   Neither applies any Streamlit color theming, so a default figure or an
   unstyled graph renders as black-on-white or black-on-transparent.
3. **`st.pyplot` is the only command that renders on the server**, and it costs
   roughly 100× more Python CPU per rerun than `st.plotly_chart`. Every other
   command serializes a spec and lets the browser draw.
4. **Only the Vega and ECharts integrations use Arrow**, and ECharts only for
   a dataframe in `dataset.source`. Plotly, pydeck, `st.map`, and inline
   ECharts `series.data` arrays all inline their data as JSON in a single spec
   string.

Since the first version of this document, every chart and diagram command has
gained an author `alt` parameter, so accessibility is no longer a
differentiator between them (see
[Accessibility](#accessibility-every-command-now-takes-alt)).

## Methodology / evidence base

This reconciles **four independent library comparisons** (Opus 5, Grok, Grok
4.6, GPT) against a direct audit of the Streamlit codebase. The four agreed on
the upstream library facts and **all four were wrong about Streamlit** in the
same places, because they reasoned from upstream docs (see
[Corrections](#corrections-things-that-are-true-upstream-but-not-in-streamlit)).

- **Upstream capability** was taken from each project's type registry rather
  than its gallery, because the galleries are curated and inconsistent:
  plotly.js `plot-schema.json` (47 trace types), ECharts 6
  `src/export/charts.ts` (23 core series), the Vega-Lite mark/transform
  reference plus all 202 titled gallery examples, deck.gl's four bundled layer
  packages, and the mermaid diagram directory (11.17.2 in September; mermaid
  12.2.0 adds more types, listed in Part 5).
- **Streamlit behavior** was audited end to end across the Python element
  modules, the corresponding frontend components, and the protobuf definitions.
  Several claims were verified empirically (a 50k-row Altair chart, `to_json`
  output for NumPy-backed figures, `st.map` deck JSON, `st.map` zoom levels).
- **Bundle sizes** are measured with `gzip -9`, with the basis noted per row:
  either `dist/*.min.js` in `frontend/node_modules`, or the built chunks from
  `make frontend-fast` in `lib/streamlit/static/static/js/`. The October
  measurement scripts (`chart_chunk_sizes.py`, `vega_dist_size.py`) are in
  [`pull-requests/17769/`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart_chunk_sizes.py).
- **Serialization cost** was benchmarked locally with
  `work-tmp/chart_serialization_bench.py`, which times the dominant Python-side
  payload-build primitive each command runs per rerun, using Streamlit's own
  options (median of 7 runs after a warm-up). It measures server work only, not
  browser render time.

**October re-audit** (`develop` at `66731a35c6`, 2026-10-30). Every section was
re-checked against the code by five parallel audits (Vega family, Plotly,
ECharts, deck.gl, and pyplot/graphviz/mermaid), each walking the PRs merged to
its files since September. The ECharts row of the serialization table and the built
chunk sizes were re-measured; the other serialization rows are from the
September run.

**Versions as audited:** plotly.js 4.1.2 + react-plotly.js 4.1 / plotly.py
`>=4.0.0`; vega 6.4 + vega-lite 6.5.0 + vega-embed 7.3 / altair
`>=5.0.0,<7,!=5.4.0,!=5.4.1`; echarts 6.1.0; deck.gl 9.4.0 + react-map-gl 5.3.21
+ mapbox-gl 1.13.2 / pydeck `>=0.8.0b4,<1`; d3-graphviz 5.6.0 + `@hpcc-js/wasm`
2.22.4; mermaid 12.2.0. Altair and pydeck are required dependencies; plotly,
matplotlib, and graphviz are only in the `charts` extra; ECharts needs no
Python package.

**Caveats.** `st.echarts_chart` shipped in 1.64. Its selections are in nightlies
since `1.66.2.dev20261026`, and as of 2026-10-30 neither selections nor the
Arrow transport is in a stable release. The ECharts animation findings come from
running ECharts 6.1.0 in Node against the same `setOption` calls the frontend
makes, plus product-team observation in the app, not from an instrumented
browser run. Performance ceilings are orders of magnitude synthesized from each
project's own performance guidance, not lab benchmarks on Streamlit's
transport. The `compose`
vs. "not available" boundary in the coverage matrix is a judgment call. A few
sizing/overflow behaviors are derived from code reading rather than execution
and are marked as such.

## The twelve commands at a glance

| Command | Engine | Data transport | Events | Theming | `width` / `height` |
|---|---|---|---|---|---|
| `st.line_chart` | Vega-Lite | Arrow | — | full (forced `"streamlit"`) | stretch/content/int, both |
| `st.bar_chart` | Vega-Lite | Arrow | — | full (forced) | both |
| `st.area_chart` | Vega-Lite | Arrow | — | full (forced) | both |
| `st.scatter_chart` | Vega-Lite | Arrow | — | full (forced) | both |
| `st.altair_chart` | Vega-Lite | Arrow | `on_select` | full (`"streamlit"` or `None`) | both |
| `st.vega_lite_chart` | Vega-Lite | Arrow | `on_select` | full | both |
| `st.plotly_chart` | plotly.js | JSON (+ base64 typed arrays) | `on_select` | full, with caveats | both |
| `st.echarts_chart` | ECharts | Arrow for `dataset.source` frames, JSON otherwise | `on_select` | full | both |
| `st.map` | deck.gl | JSON | — | basemap + primary-color markers | no `"content"` |
| `st.pydeck_chart` | deck.gl | JSON | `on_select` | basemap + selection colors | no `"content"` |
| `st.graphviz_chart` | Graphviz WASM | DOT string | — | **font only** | both |
| `st.mermaid_chart` | mermaid | markdown fence | — | full | `width` only |
| `st.pyplot` *(legacy)* | matplotlib | PNG via media endpoint | — | **none** | `width` only |

Shipped JavaScript weight, all lazily code-split:

| Chunk | Min + gzip | Basis |
|---|---|---|
| Vega stack (vega 6.4 + vega-lite 6.5 + vega-embed 7.3) | 276 KB | `node_modules` dist |
| ECharts 6.1 full | 359 KB | `node_modules` dist |
| plotly.js 4.1 full | 1,441 KB | `node_modules` dist |
| `EChartsChart` chunk (ECharts + integration) | 369 KB | built chunk |
| `PlotlyChart` chunk | 1,380 KB | built chunk |
| `DeckGlJsonChart` chunk | 808 KB | built chunk (was 737 KB before extensions and views were registered) |
| `GraphVizChart` chunk | 576 KB | built chunk |
| mermaid 12 core + parser + `MermaidChart` | 38 KB | built chunks, plus small per-diagram chunks |
| ELK layout (mermaid 12's default `layout`) | 436 KB | built chunk |

Built chunks were re-measured on 2026-10-30 at `66731a35c6` (`make frontend-fast`,
`gzip -9`, KiB). `PlotlyChart` is the largest element chunk in the build, then
`DeckGlJsonChart`. `GraphVizChart` barely compresses because the Graphviz WASM
binary is embedded in the JS rather than fetched as a separate asset. Every chart
engine, Vega included, loads lazily on first use: Vega sits in a shared chunk
imported by the lazy `ArrowVegaLiteChart` and `Metric` components (and so is
already loaded on any page with an `st.metric` sparkline), not in `index.js`.

## Corrections: things that are true upstream but not in Streamlit

These are the claims to stop repeating. Each is a case where the upstream
library's documented limitation does not describe our integration, or where our
integration adds a limitation the library does not have.

### 1. Altair's 5,000-row `MaxRowsError` does not apply in Streamlit

Every comparison treats this as the defining constraint of Altair. It is not a
constraint of `st.altair_chart`. Streamlit registers its own Altair data
transformer that replaces each dataframe with a content-hash name reference
before calling `chart.to_dict()`, ships the rows as **Arrow IPC bytes on
separate protobuf fields**, and merges them into the spec's `datasets` on the
client before embedding (#16886; only an unnamed top-level `data` buffer is
still added afterwards with `view.insert()`):

```python
# lib/streamlit/elements/vega_charts.py (_to_arrow_dataset, abridged)
if _is_geojson_or_topojson_payload(data):
    name = calc_hash(json.dumps(data, sort_keys=True))
    datasets[name] = data  # GeoJSON/TopoJSON stays inline JSON
else:
    data_bytes = dataframe_util.convert_anything_to_arrow_bytes(data)
    name = calc_hash(str(data_bytes))
    datasets[name] = data_bytes
return {"name": name}
```

Because our transformer is `enable`d for the duration of the conversion,
Altair's default `limit_rows` transformer — the thing that raises
`MaxRowsError` — is never in the pipeline. Verified: a 50,000-row chart produces
a **250-byte spec** plus 800 KB of Arrow data and no error. There are zero
references to `max_rows` or `MaxRowsError` anywhere in the repo.

Two residual caveats worth documenting for users:

- If a user calls `.to_dict()` or `.to_json()` **themselves** before handing the
  object to Streamlit, Altair's own transformer applies in their code and can
  still raise.
- Sidestepping serialization does not sidestep *rendering*. All rows still land
  in the browser and Vega still evaluates transforms client-side.

### 2. VegaFusion is unavailable — but its main benefit is already covered

Correct that we do not support it (no references anywhere). Misleading to frame
it as a gap in the same terms as upstream, because VegaFusion exists mostly to
solve the inlined-JSON problem that correction 1 already solves.

What is genuinely lost is **server-side transform pre-computation**: Vega-Lite
`aggregate`, `bin`, `density`, `regression`, and friends all run in the browser.
For a heavy aggregation over a large table, pre-aggregating in pandas/Polars is
still the right advice — not because the spec would be too big, but because the
browser would do the work.

### 3. Our Vega renderer is SVG, which is the real large-data ceiling

We never pass a `renderer` option, so vega-embed's default applies and every
mark becomes a DOM node. This, not spec size, is what makes a dense scatter
plot slow in `st.altair_chart`.

Useful and underdocumented: a user **can** switch to canvas from inside the
spec, because `renderer` survives our `usermeta.embedOptions` sanitization:

```python
st.vega_lite_chart(spec | {"usermeta": {"embedOptions": {"renderer": "canvas"}}})
```

Browser measurements (October 2026,
[chart rendering performance](2026-10-30-chart-rendering-performance.md))
refine this: SVG is the ceiling for pointer interaction and accessibility
cost, but canvas does not rescue large data. At 1M rows, Vega's dataflow
(mostly the CSP-safe expression interpreter) still takes 10–19 s with canvas.

### 4. We ship the *full* plotly.js — 3D and every trace type work

Three of the four analyses hedged on this. `react-plotly.js` 4.1 imports
`plotly.js/dist/plotly`, the complete 4.83 MB minified build of plotly.js 4.1.2,
and there is no Vite alias or partial bundle anywhere in the repo. **The list of
trace types unavailable in Streamlit is empty**: all 47 traces in plotly.js 4's
schema ship, including `scatter3d`, `surface`, `mesh3d`, `isosurface`,
`volume`, `cone`, `streamtube`, the new 2D `quiver`, `carpet`, `scattersmith`,
and `parcats`.

Two adjacent gotchas that *are* real:

- **Geo traces fetch topojson from `cdn.plot.ly/un/` at runtime.** We never
  override `topojsonURL` and do not bundle `plotly-geo-assets.js`, so
  `scattergeo` / `choropleth` break in air-gapped deployments.
- **Mapbox traces no longer exist, and we translate them.** plotly.js 4 removed
  `scattermapbox`, `choroplethmapbox`, `densitymapbox`, the `mapbox` subplot,
  and `mapboxAccessToken`. Streamlit's `mapboxCompat.ts` (#16740) rewrites old
  figures to the MapLibre `*map` equivalents, strips tokens, and maps
  `mapbox://styles/mapbox/<slug>` and Stamen styles to built-in styles. Any
  other `mapbox://` style, such as a custom Mapbox Studio style, falls back to
  `"basic"` with a console warning, so no token is ever used.

### 5. We ship the *full* ECharts too — the restrictions are policy

The frontend does `import * as echarts from "echarts"`, the full
self-registering build. Every core series and component is registered,
including `CustomChart`, `MapChart`, `GeoComponent`, `MatrixComponent`,
`ThumbnailComponent`, `AxisBreak`, `ScatterJitter`, and `UniversalTransition`.
So nothing is unavailable due to tree-shaking. Every restriction you hit comes
from Python-side validation.

### 6. ECharts animations work in Streamlit, `universalTransition` included

The September version of this document, and the product spec's out-of-scope
note on merge control, said that `setOption(option, { notMerge: true })` blocks
update animations and `universalTransition`. **That was wrong.** `notMerge`
discards the option *model*, but ECharts keeps series *views* keyed by a stable
ID across the call (its own source comments that this is so `notMerge` keeps
transitions: `core/echarts.js`, `util/model.js`). The morph state for
`universalTransition` lives on the chart instance, not on the option model.
Running ECharts 6.1.0 in Node with the same calls the frontend makes:

- **A data change animates from the old values to the new ones.** Bar heights
  went 77/108/46 px → 31/139/93 px with the same tween as without `notMerge`.
- **A series-type change morphs** when the series sets `universalTransition`
  (bar → pie produced morph tracks under `notMerge: true`), and otherwise plays
  the new series' entry animation.
- Morphing needs matching series IDs and fewer than 10k items, as upstream.

Streamlit injects no `animation*` defaults, so ECharts' own apply, including
`animationThreshold: 2000`, which turns animation off for large series. When the
chart animates:

| Event | Animation |
|---|---|
| First render | Entry animation. The instance is created only once its container has a non-zero size, so a chart in a hidden tab animates when the tab first opens |
| Spec change | Tween from old to new values; morph with `universalTransition` |
| Unrelated rerun | None — `setOption` is skipped by an identity check on the memoized option |
| Light/dark toggle | None — `setTheme` in place, and the option is not rebuilt |
| `renderer` change, moved unkeyed chart, expander remount | Entry animation replays (new instance) |
| Spec change on an **unkeyed `on_select` chart** | Entry animation replays, because the spec feeds the element ID used as the React key, so the chart remounts |

That last row is the one real gap: give a selection-enabled chart a `key` if its
data updates should animate. This matches what the product team sees in the
app: entry and update animations look good. `timeline` autoplay works too.

Full replacement does clear ECharts' native `select` and `brush` state, and
`dataZoom`, legend, and toolbox state. When `on_select` is active, the frontend
re-applies the persisted selection after every in-place `setOption`, so
selections survive spec changes on a keyed chart.

### 7. `st.graphviz_chart` does not use dagre-d3

The docstring used to say *"Display a graph using the dagre-d3 library"*; #16815
fixed it to "the d3-graphviz library and Graphviz WASM". It is **d3-graphviz
5.6.0 driving real Graphviz compiled to WebAssembly** (`@hpcc-js/wasm` 2.22.4).
This matters for user expectations: the full Graphviz feature set is available
(clusters, gradients, HTML-like labels, all seven layout engines), which
dagre-d3 would not have provided. (Mermaid, by contrast, does pull in
`dagre-d3-es` as one of its layout engines.)

## Part 1 — The three general-purpose integrations

### Chart type availability

`native` = first-class type; `compose` = buildable from primitives;
`blocked` = rejected by our Python API with an error; `—` = not available.

#### Core and business charts

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Line, bar, area, scatter, pie, heatmap, box plot | native | native | native | Prefer the simple charts for the trivial cases |
| Stacked / 100%-stacked | native | native | native | |
| Radar / spider | compose | — | native | Plotly: filled `scatterpolar` |
| Gauge / dial | native | — | native | Plotly: `indicator` trace |
| Funnel | native | compose | native | |
| Waterfall | native | compose | compose | Plotly has a dedicated trace |
| KPI number + delta | native | compose | compose | Plotly: `indicator` |
| Calendar heatmap | compose | compose | native | ECharts `calendar` coordinate system |
| Candlestick / OHLC | native | compose | native | Vega-Lite: layered `rule` + `bar` |
| Gantt / ranged bars | compose | native | compose | Vega-Lite: ranged bar marks |
| Pictorial / isotype bars | — | compose | native | |
| Beeswarm | compose | compose | native | ECharts 6 |
| Word cloud, liquid fill | — | — | **blocked** | Extensions not bundled |

#### Statistical charts

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Histogram (auto binning) | native | native | compose | ECharts has no bin transform — pre-bin in Python |
| Box plot (computed quartiles) | native | native | native | ECharts' `echarts:boxplot` dataset transform computes quartiles from raw rows in plain JSON |
| Violin | native | — | **blocked** | ECharts 6 ships it as a custom series, which we reject |
| KDE / density | native | native | — | Vega-Lite `density` transform |
| Regression / trendline | native | native | — | Plotly needs statsmodels; ECharts needs `ecStat` (not bundled) |
| LOESS | native | native | — | |
| Error bars and bands | native | native | compose | |
| 2D histogram / contour | native | native | compose | |
| Q-Q plot | compose | native | compose | |
| Parallel coordinates | native | compose | native | |
| Parallel categories (alluvial) | native | — | compose | Plotly `parcats` |
| Scatterplot matrix | native | native | compose | Plotly `splom`; Vega-Lite `repeat`; ECharts 6 `matrix` |
| Mosaic, ridgeline, horizon, lasagna | compose | native | compose | Vega-Lite idioms that fall out of the grammar |
| Ternary | native | compose | compose | |

#### Hierarchy, flow, and relationship charts

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Treemap | native | — | native | |
| Sunburst | native | — | native | |
| Icicle | native | — | compose | Plotly-only among the three |
| Sankey | native | — | native | |
| Chord | — | — | native | ECharts 6 |
| Streamgraph / theme river | compose | native | native | |
| Tree / dendrogram | compose | — | native | Plotly: `figure_factory.create_dendrogram` |
| **Force-directed network** | — | — | **native** | ECharts `graph` runs the layout; the clearest single justification for the command |

#### Geospatial (see also Part 3 for deck.gl)

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Point / bubble maps | native | native | **blocked** | |
| Choropleth (bundled geometries) | native | compose | **blocked** | Plotly fetches topojson from a CDN |
| Tile basemap | native | — | **blocked** | Plotly MapLibre, no token; custom Mapbox Studio styles fall back to `"basic"` |
| Cartographic projections | native | native | **blocked** | Plotly ~40; Vega-Lite exposes the d3-geo set |
| Animated flow / great-circle lines | compose | compose | **blocked** | |

All map and geo specs are rejected in `st.echarts_chart` because they require
`registerMap`, which we do not expose. This removes several of ECharts'
most-demoed examples (migration maps, geo ripples) from the sales floor.

#### 3D and volumetric

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| 3D scatter, line, surface, mesh | native | — | **blocked** | `echarts-gl` is not bundled; `mapbox3D`/`maptalks3D` render empty on `66731a35c6` and are rejected from #17769 |
| Volume, isosurface | native | — | — | Plotly-only |
| Vector fields (cone, streamtube, 2D `quiver`) | native | — | — | Plotly-only; `quiver` is new in plotly.js 4 |
| 3D globe | — | — | **blocked** | |

**`st.plotly_chart` is the only route to 3D charting in Streamlit today.** (For
3D *geography* — extruded hexagons, terrain, 3D tiles — `st.pydeck_chart` is the
answer; see Part 3.)

#### Composition and misc

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Data table as a plot element | native | compose | compose | Plotly `table` trace works inside subplots; ECharts 6 `matrix` draws text in body cells |
| Image / raster marks | native | native | compose | |
| LaTeX in labels | — | — | compose | plotly.js renders TeX only with a global MathJax, which Streamlit never loads (code reading); ECharts has rich text, not TeX |
| Carpet plot, Smith chart | native | — | — | Plotly-only |
| Arbitrary charts in matrix cells | — | compose | native | ECharts 6 `matrix` coordinate system |
| Custom render callback | — | — | **blocked** | `custom` series needs a JS `renderItem` |

### What only one of them can do

**Only Plotly.** A genuine 3D engine; `carpet` and `contourcarpet`; the Smith
chart; `parcats`; `violin` as a real trace; `indicator` for KPI tiles; a `table`
trace that drops into a subplot grid; 2D `quiver` vector fields; MapLibre tile basemaps;
bundled choropleth geometries; and the domain packs (`figure_factory`,
dash-bio: dendrograms, volcano, Manhattan, clustergram).

**Only Vega-Lite.** Data transforms *inside the spec*; data-driven faceting via
`facet`/`repeat`/`concat` with per-channel `resolve`; declarative cross-filtering
across views; `param` + `bind` generating real HTML widgets; per-mark ARIA; and a
portable, schema-validated JSON spec.

**Only ECharts.** Force-directed `graph` and `tree` layouts; `chord` and
`beeswarm`; a real `calendar` coordinate system; `pictorialBar`;
`effectScatter`; the `matrix` coordinate system, which places any series or
coordinate system into table cells declaratively; selection on graph and sankey
nodes and edges; and update animations, including `universalTransition`
morphs. (`themeRiver` is a native series, but Vega-Lite streamgraphs cover the
same chart.)

### `st.plotly_chart`

**Works.** Every trace type including the 3D suite. `plotly.figure_factory`
figures (they are plain `go.Figure`). matplotlib figures via `mpl_to_plotly` —
the only route to an *interactive* rendering of a matplotlib figure. Dicts,
lists of traces, and bare trace objects. Animation: `frames` are serialized by
`plotly.io.to_json` and passed through to `Plotly.react`, so
`px.scatter(animation_frame=...)` play buttons and sliders work. WebGL traces.
plotly.py ≥6 base64 typed arrays (`bdata`/`dtype`) pass through end to end.

**Selections.** `on_select` with `"points"`, `"box"`, `"lasso"`. There is no
trace-type validation anywhere, so the restrictions are emergent: we subscribe
to `plotly_selected`, which plotly.js only emits for subplot types that support
box/lasso. **3D, map, and polar traces silently return empty selections.**
Treemap and sunburst are special-cased through `plotly_click`.

**Gotchas.**

- `theme="streamlit"` is installed as a **process-wide**
  `pio.templates.default` at import time. A figure built after `import
  streamlit` and rendered outside Streamlit (`fig.write_image()`, `fig.show()`)
  paints literal sentinel colors (`#000001`…) unless the user passes `template=`.
- Under `theme="streamlit"`, chart titles are **force-bolded** by wrapping the
  text in `<b>`. With `theme=None` (#17671), Streamlit injects no app fonts or
  backgrounds, and placeholder colors resolve to Plotly's light palette.
- Trace-level theming covers only 10 trace types; everything else gets
  layout-level styling only. A raw-JSON figure without a template still gets
  Streamlit theming, because a missing `layout.template` is created.
- Our modebar defaults now merge with a user's
  `config={"modeBarButtonsToRemove": [...]}` instead of being skipped, and
  `displaylogo` can be turned back on. plotly.js 4's "Upload to Cloud" button
  is forced off unless the app opts in.
- `height="stretch"` outside a fixed-height container falls back to
  `layout.height`, or 450 px (#17410).
- `alt` (#17081) sets `role="figure"` and an `aria-label` on the container.
- plotly.js 4 behavior changes users will notice: stricter color parsing,
  `geo.fitbounds` defaulting to `'locations'`, and `splom` axes matching by
  default.
- Zoom/pan state survives a rerun only when the figure serializes
  byte-identically, because the spec feeds the element-ID hash. `key=` does not
  pin identity.
- The docstring's claim that "by default, Plotly charts have scroll zoom
  enabled" is inaccurate for cartesian subplots — plotly's default flaglist is
  `'gl3d+geo+map'`.

### `st.altair_chart` / `st.vega_lite_chart`

**Works.** The full Vega-Lite grammar: `layer`, `facet`, `repeat`, `hconcat`,
`vconcat` with per-channel `resolve`; every in-spec transform; `param` + `bind`
generating real HTML widgets, now styled with Streamlit fonts, colors, and focus
rings (#16813) but still native controls that do not rerun the app; `geoshape`
with d3-geo projections, including `transform_lookup` and inline GeoJSON
(#16886, closes #2910). Arbitrarily large dataframes (correction 1). **URL-based
data works** — we configure no loader, and `{"data": {"url": ...}}` passes
through untouched, subject only to the deployment's CORS/CSP. `alt` (#17041,
#17069) becomes the Vega-Lite `description` and so the `aria-label` of the
`role="graphics-document"` root, overriding any description in the spec.

**Selections.** `on_select` on any **named** param that has a `select` key,
found recursively through `layer`/`concat`/facet/repeat. Variable and binding
params are excluded by construction. For `point` selections without explicit
`encodings` or `fields`, we inject all the chart's encoding channels so results
resolve to a PointSelection rather than an opaque `vgsid` (#16809 stopped the
injection when `fields` is set, which fixed duplicate bind widgets in #8765).
Altair 4.x + selections is hard-blocked. Since #17666, clicks, keyboard, and
in-form changes are sent immediately, a pointer brush is sent once on release
(including releases outside the chart), and hover, wheel, and bindings keep a
150 ms trailing debounce, so Python no longer receives intermediate brush
values.

**Gotchas.**

- The renderer is **SVG** (correction 3). This is the practical scale limit.
- Expressions run through `vega-interpreter` (`ast: true`) for CSP compliance
  rather than being compiled with `new Function`, so expression-heavy specs are
  slower than standalone Vega.
- `theme=None` is **not** raw Vega-Lite defaults — we still apply colors, fonts,
  and `mark.tooltip: true`.
- All built-in vega-embed actions are disabled (`actions: false`) for security;
  we substitute our own toolbar. "Copy Vega-Lite spec" is **localhost-only**.
- Streamlit's named colors are rewritten to theme colors in
  `encoding.color.value` and `color.scale.range`, but deliberately **not** in
  `mark.color` / `mark.fill` / `mark.stroke`.
- Only a **single index column** is supported; a MultiIndex dataframe silently
  drops the remaining index levels. `BigInt` values above `MAX_SAFE_INTEGER`
  lose precision on the Arrow→JS hop.
- Altair's `data_transformers` and `theme` are process-global, so we serialize
  the swap behind a module-level lock.
- `usermeta.embedOptions` is allow-listed: `renderer` (`svg`/`canvas`/`hybrid`),
  a non-`"streamlit"` `theme`, and `padding` survive; everything else is
  dropped.
- Layout (#17410, #17424): `height="stretch"` falls back to the 350 px default,
  `width="content"` single-view charts no longer render at 0×0, and bind
  controls get reserved height. Facet, repeat, and concat charts with a stretch
  height and no definite parent height still render empty.

### `st.echarts_chart`

**Works.** Every core ECharts 6 series and component (correction 5).
**String-template formatters are fully supported** and are the documented
alternative to callbacks: `{"formatter": "{b}: {c}"}`,
`{"formatter": "{value}%"}`, and ECharts' `#{...}` rich-text styles are plain
strings. Accepts a dict, a JSON string, or a duck-typed pyecharts chart
(detected via `dump_options`, without importing pyecharts). Timeline and
responsive `media` variants are validated and themed. Entry and update
animations, including `universalTransition` morphs, work (correction 6).

**Tooltip formatting without JavaScript** (#17755, #17333). Two Streamlit
extensions cover most of what `formatter` callbacks were used for:

- `valueFormatter` (on `tooltip` or `series[i].tooltip`) accepts an `st.metric`
  number format — a named format (`"dollar"`, `"compact"`, `"percent"`, …) or a
  printf string (`"%,d sessions"`). Python logs a warning for any other value,
  and the frontend drops it.
- Tooltip string templates expand `{@dimension}` and `{@[index]}`, which ECharts
  otherwise supports only in series labels.

Under `theme="streamlit"`, long tooltip numbers are shortened by default.

**Other behavior added since September.**

- `alt` (#17080, #17211) is its own proto field, mapped to
  `aria.label.description`. A blank string is treated as `None` and logged, and
  a warning is logged when it overrides the author's description.
- **Dark mode** (#17750) turns on ECharts' `darkMode` flag, uses filled line
  markers, and themes inactive legend items, axis-pointer chips, chord and
  sankey opacity, and the toolbox `dataView` panel. **Candlesticks rise green
  and fall red**, like Plotly, flipping ECharts' red-up default.
- **Wheel guard** (#17507): for an inside `dataZoom` and for geo/graph `roam`,
  the mouse wheel scrolls the page until the pointer has rested on the chart for
  400 ms; pinch or the configured modifier zooms at once. This stops a chart
  from hijacking page scrolling.
- **Errors render in the chart** as "ECharts chart error: …" with
  `role="alert"`, instead of tripping the element error boundary.
- **Toolbar:** download as PNG (2×, page background filled in under the
  Streamlit theme) or SVG with the SVG renderer, plus fullscreen. Since #17708
  (on `develop` after `66731a35c6`), dataframe-backed charts also get a
  **"Show data"** action like the Vega charts': a read-only table of the
  chart's `dataset.source` frame, including its pandas index. The chart stays
  mounted (hidden) while the table shows, so zoom, legend, and timeline state
  survive "Show chart". On a timeline chart the table shows the first tick's
  frame. Charts with inline `series.data` have no table. ECharts' own toolbox
  `dataView` also works and is themed.

**Dataframes travel as Arrow.** A dataframe-like `dataset.source` (anything
`dataframe_util.is_dataframe_like` accepts), on a single `dataset` or on each
entry of a `dataset` list, is replaced with a `{"name": <content hash>}`
placeholder. The table ships as Arrow IPC on the `datasets` proto field, the
same `convert_anything_to_arrow_bytes` path `st.dataframe` and the Vega charts
use, and identical frames are sent once. The frontend rebuilds ECharts row
objects in the parse step, which reruns only when the spec string changes. That
string embeds each content hash, so unrelated reruns still skip `setOption`.
`dataset.dimensions` is auto-filled to preserve column order.

**Recommend `dataset.source` over inline lists** (`series.data`, `xAxis.data`)
for any dataframe-shaped data, and especially for large data. Inline values
stay JSON, while the frame travels as Arrow. For agents, a chart over exactly
one `dataset.source` frame reports that table in its agent-API `data` block
(schema, a bounded preview, and a URL serving the full data), the way a
Vega-Lite chart over one dataframe does. A chart with inline values reports
only its raw option, and one with several frames reports
`unavailable: "multiple_datasets"`, so prefer one frame per chart and map
columns with `series[i].encode`. Selected `data_indices` then address the
frame's rows directly (`df.iloc[indices]`), and the chart gets the "Show data"
toolbar table (#17708).

What users should know:

- **The index is dropped.** Its fields are sent but skipped, so plot it with
  `df.reset_index()`.
- **Values follow `st.dataframe`'s display, with two plottable exceptions.**
  Durations become milliseconds, and timezone-aware datetimes become ISO strings
  in UTC. Naive datetimes stay timezone-less ISO strings, dates become
  `YYYY-MM-DD`, times of day `HH:mm:ss`, Decimals numbers, periods and
  intervals labels (`"2020-01"`, `"(0, 1]"`), and NaN/NaT/±inf `null`. Several
  of these changed from the pre-Arrow JSON-records output, which shipped in 1.64,
  so existing charts can render differently. For example, a date that was
  `"2020-01-01T00:00:00.000"` is now `"2020-01-01"`.
- **New errors.** A sparse column raises `StreamlitDataframeConversionError`
  (`echarts-dataset-not-arrow-serializable`) as it does in `st.dataframe`, and
  so do two data columns whose names collide as strings (labels `1` and `"1"`),
  because each row is an object keyed by column name. Int64 values above
  `Number.MAX_SAFE_INTEGER` lose precision on the Arrow→JS hop, as in Vega.
- **Only `dataset.source` is converted.** A dataframe in `series.data`,
  `xAxis.data`, or anywhere else fails the JSON check with an error pointing at
  `dataset.source`. Inline arrays stay JSON.

**Blocked, with a specific error each.** GL series and `geo3D`/`globe`/`grid3D`
components; `custom` series; map/geo coordinate systems; `wordCloud` and
`liquidFill`; any JavaScript callback. We reject in Python because ECharts
otherwise renders an empty chart with only a console message (GL) or raises an
internal `TypeError` (geo).

**JS callback detection** runs four ways: a bare-`function`/arrow regex on the
unparsed suffix of a failed JSON parse; the pyecharts `JsCode` `--x_x--`
sentinel; the structural `custom`-series rejection; and a strict final
`json.dumps(..., allow_nan=False)` with no `default=` fallback (the `JsCode`
check now requires the whole string to be wrapped in `--x_x--`). The cost is
every function-valued option: `tooltip.formatter`, `axisLabel.formatter`,
`label.formatter`, `renderItem`, `symbolSize`-as-function, and
`itemStyle.color`-as-callback. The tooltip extensions above recover the most
common case.

**Selections.** `on_select="rerun"` or a callback returns a read-only
`EChartsState`, following the `st.plotly_chart` widget contract. There is **no
`selection_mode` parameter**. Selection is enabled *in the spec*, and
Streamlit reports whatever the spec enables without injecting any selection
config:

| Interaction | Enable it with | Commits on |
|---|---|---|
| Point selection | a truthy `selectedMode` on a series (`"single"`, `"multiple"`, `"series"`) | `selectchanged` |
| Box, axis-range, or lasso | a `brush` component or `toolbox.feature.brush` (`rect`, `lineX`, `lineY`, `polygon`) | `brushEnd`, one rerun per gesture |

The payload is `selection.selected`, the union of point and brushed data grouped
by series with sorted, series-local `data_indices`, plus `selection.areas`, the
brush geometry in data coordinates. Graph and sankey series report nodes and
edges as separate groups (`data_type` `"node"` / `"edge"`), so a click on a
network node or a sankey link reaches Python, which no other command can do.
Indices
address `dataset.source` rows when the dataset has no transforms, so
`df.iloc[indices]` works directly on the frame you passed.

Selections are re-drawn after every rerun. With a `key`, they also survive spec,
theme, and renderer changes. Without one, the selection resets whenever the
spec, theme, renderer, size, or `alt` changes, because those feed the widget
ID. Double-click clears. Inside a form, submit runs one unthrottled brush
hit-test so it never sends stale indices, and refuses to submit if that
hit-test does not arrive.

Gotchas:

- **A spec with no selection config only warns.** If `on_select` is active and
  the spec has neither a series `selectedMode` nor a brush, Streamlit logs a
  warning and the widget never updates. The check is structural, so
  `selectedMode` on a `gauge` or `funnel` passes it and still never fires.
- **Target an axis on the brush** (`"brush": {"xAxisIndex": "all"}`). A brush
  without an axis, grid, or geo target only has pixel geometry, so its regions
  are omitted from `areas` and dropped on resize.
- **Pre-selected marks are not seeded.** `data[].selected` in the option is
  visible but not reflected in the initial `EChartsState`, the same as Plotly
  and Vega-Lite.
- **Indices are not revalidated** when a keyed chart's data changes, so check
  bounds before indexing.
- **Pointer-only.** ECharts has no keyboard navigation for points or brushes.
- **Other interactions stay in the browser.** Tooltips, legend toggling,
  `dataZoom`, `timeline`, and the rest of the toolbox work but never reach
  Python.

**Rerun semantics** (better than users will assume):

| Event | Behavior |
|---|---|
| Unrelated rerun, identical spec | `setOption` skipped entirely — `dataZoom`, legend, toolbox, timeline, and selection state all survive |
| Spec change | `setOption(notMerge: true)` — instance kept, values animate from old to new, and interaction state resets; selections are re-applied, and survive only on a keyed chart. An **unkeyed `on_select` chart remounts** instead, because the spec feeds its element ID |
| Light/dark toggle | `setTheme` in place; no dispose, no animation replay |
| `renderer` change | Dispose + re-init (renderer is fixed at `init`); selections are re-applied |
| Resize / fullscreen | `resize()` only |

**Defaults we inject** regardless of `theme`: `aria.enabled: true` when the
option leaves it unset (an explicit `aria.enabled: false` wins, unless a
non-empty `alt` is passed), and `series.cursor: "default"` on display-only
(`on_select="ignore"`) charts so they do not look clickable. Under
`theme="streamlit"` we also apply title size and weight; a cartesian `grid` with
`left: spacing.sm`, `right: spacing.twoXL`, and `outerBoundsMode: "same"`, which
omits insets on whichever side carries a title, legend, or bottom control;
bottom controls (`dataZoom`/`visualMap`/`timeline`) stacked with `grid.bottom`
set to the stack's height and the legend moved to the top; and a readable halo
on inside pie and funnel labels. A `grid` array (multiple grids) is left
untouched.

### The four differentiators, re-scored for Streamlit

#### Large data

| | Practical ceiling in Streamlit | Why |
|---|---|---|
| Vega-Lite | Serialization is solved; **rendering** is the limit | Arrow transport removes the 5k cap, but the SVG renderer creates a DOM node per mark. Switch to canvas via `usermeta` for dense scatters; pre-aggregate for heavy transforms since there is no VegaFusion |
| Plotly | ~1M points with WebGL, but **4–8 WebGL figures per page** | `render_mode="webgl"` auto-engages above 1,000 rows. Browsers cap WebGL contexts at 8–16 per document; our own docstring warns about this |
| ECharts | Highest raw ceiling — `large`, `progressive`, `sampling: "lttb"`, `dataZoom` all work | Put the data in `dataset.source` to get Arrow transport: at 100k × 5 numeric columns, the payload build drops from 207 ms to 7 ms and the wire from a 10.1 MB spec to 4.0 MB of Arrow (#17678). Inline `series.data` arrays are still JSON, the browser still rebuilds row objects (~21 ms at that size), and `appendData` streaming is unreachable without an imperative API |

The WebGL context cap deserves emphasis: it is the constraint most likely to
bite a real Streamlit dashboard, which routinely puts many charts on one page.
It applies to `st.pydeck_chart` too — our docstring there states pydeck uses
**two contexts per chart** and recommends no more than eight on a page. Core
(non-GL) ECharts uses one ordinary 2D canvas per chart and has no such ceiling.

##### Measured in the browser (October 2026)

[Chart rendering performance](2026-10-30-chart-rendering-performance.md) loads
the same line, scatter, and bar DataFrames (1k–2M rows) in headless Chromium
with hardware WebGL, timing navigation → painted → main thread quiet, long
tasks, memory, and the Update rerun. Time to settled, median of 3 cold loads:

| | 10k rows | 100k rows | 1M rows |
|---|---:|---:|---:|
| Plotly px default, line / scatter (WebGL from 1k) | 0.7 / 0.6 s | 0.9 / 0.8 s | 2.7 / 2.0 s |
| Plotly `px.bar` (SVG, no WebGL) | 1.1 s | **59 s** | timeout |
| ECharts default before #17788, line / scatter / bar | 0.3 / 0.3 / 0.4 s | 2.3 / 7.8 / 0.6 s | 9.7 s / timeout (at 500k) / 5.0 s |
| ECharts default on `develop` (auto large-data settings, re-measured 2026-11-03), line / scatter / bar | 0.6 / 0.3 / 0.3 s | 0.4 / 0.3 / 0.4 s | 1.7 / 0.7 / 0.8 s |
| ECharts `sampling: "lttb"` (line) / `large: True` (scatter, bar) | 0.3 / 0.3 / 0.2 s | 0.4 / 0.3 / 0.3 s | 1.5 / 0.7 / 0.7 s |
| Altair default (SVG), line / scatter / bar | 0.3 / 0.4 / 0.4 s | 1.1 / 1.8 / 1.7 s | 9.5 s / timeout / timeout |
| Altair canvas, line / scatter / bar | 0.4 / 0.4 / 0.4 s | 1.3 / 1.2 / 1.4 s | 11 / 10 / 19 s |

What that changes in this document:

- **The ECharts "highest raw ceiling" now holds with defaults.** Before
  #17788, line drew a symbol per point (1.7 GB of heap at 1M, renderer crash at
  2M), and non-`large` scatter rendered progressively and never finished at
  500k. Streamlit now sets `large: true` (scatter > 20k points, bar > 2k bars)
  and `showSymbol: false` (lines > 2k points on value/time axes) when the
  author hasn't. Re-measured on `develop`, default ECharts settles in
  0.7–1.7 s at 1M rows and handles 2M lines and scatters, within ~10–25% of the
  hand-tuned settings. The "Show data" table (#17708) brought a
  side effect: every ECharts chart now also loads the dataframe grid and the
  chunk that holds Vega (+1.5 MB of JS). Vega charts have always loaded the
  grid. Lazy-loading it on click saves 1.5 MB for both (small on a fast laptop,
  larger on slow networks and devices).
- **Vega-Lite's limit is the dataflow, not only SVG.** Canvas helps scatter
  and bar from ~100k marks (and fixes SVG pointer lag: 0.4 s per mouse move at
  10k SVG points), but 1M rows still takes 10–19 s. About two-thirds of Vega's
  JS time is in the CSP-safe `vega-interpreter` we always enable; Vega-Lite
  `config.aria=False` saves another 10–30%. With renderer accessibility on,
  Vega SVG at 10k marks is ~17× slower (per-mark ARIA labels).
- **Plotly's WebGL claim holds** (1M points in ~2–3 s, cheap updates), but
  `px.bar` hits an O(n²) loop in plotly.js 4.1.2 (`getZeroBarDir`, all
  same-sign values): 100k bars freeze the page for a minute. Plotly also pays a
  ~300 ms long task on every cold page load to evaluate its 4.7 MB chunk.
- **Payload size is not the bottleneck**: 16 MB of Arrow per 1M rows and
  40–60 ms of Python for ECharts and Altair, 27–33 MB and ~200–270 ms for
  Plotly. The browser takes 5–100× longer.

#### Animation

Re-scored, the upstream ranking holds, and ECharts wins:

- **ECharts is the best animation story in Streamlit.** Entry animations play
  on first render, and data driven by widgets *animates from old to new values*
  on every rerun that changes the spec, which is the Streamlit-native way to
  animate (correction 6). `universalTransition` morphs between series types,
  and `timeline` autoplay works. Give a selection-enabled chart a `key`, or its
  updates replay the entry animation instead of tweening.
- **Plotly** animates through `frames`, which reach `Plotly.react`, so
  `px.scatter(animation_frame=...)` play buttons work. Upstream caveats apply —
  Plotly's own docs state smooth inter-frame transitions are *"today only
  possible for `scatter` and `bar`"*, everything else needs a full redraw, and
  axis ranges must be fixed manually or scales jump.
- **Vega-Lite has no animation** upstream or here (vega-lite#4060, still open).

#### Chart controls

ECharts wins decisively and it survives the Streamlit scoping intact, because
the toolbox is pure option config. `toolbox.magicType` — letting the end user
flip between line, bar, and stacked in-chart — has no equivalent in either other
command, and neither does `visualMap`, a color legend that doubles as a filter.

Two product caveats remain. ECharts' toolbox can duplicate Streamlit's own
toolbar (download and fullscreen). The Streamlit toolbar floats above the chart
and lines up with ECharts' toolbox rather than covering it, and the docstring
advises setting `toolbox.left` or dropping `saveAsImage`. And only point and
brush selections report back to Python, only when `on_select` is active:
`dataZoom` ranges, `magicType` switches, legend toggles, and `visualMap`
filters change the chart but never `st.session_state`.

Vega-Lite's `param` + `bind` is the only declarative widget generator of the
three, and it works fully.

#### Combined and composite charts

- **Vega-Lite** for data-driven composition: `facet`/`repeat` generate panels
  from a field, and `resolve` controls scale sharing. Nothing else here does this.
- **Plotly** for mixed-type figures: `make_subplots(specs=...)` puts cartesian,
  polar, 3D, geo, and domain traces in one figure; `secondary_y`; `px` faceting.
- **ECharts** for dashboard panel layouts: multiple series in one `grid` is the
  default, extra axes give dual axes with no ceremony, multiple `grid`s plus
  `axisPointer.link` tie panels together, and the v6 `matrix` coordinate system
  places whole coordinate systems into table cells. No faceting.

## Part 2 — The convenience layer

### Simple charts: `st.line_chart`, `st.bar_chart`, `st.area_chart`, `st.scatter_chart`

These are Altair charts under the hood, so everything in the Vega section
applies — including the Arrow transport and the SVG renderer. What differs is
the API surface.

**Shared parameters:** `data, x, y, x_label, y_label, color, width, height, alt`.
Per-command additions: `stack` (bar, area), `horizontal` and `sort` (bar only),
`size` (scatter only).

**Data shapes.** Everything `convert_anything_to_pandas_df` accepts, which is a
long list: pandas, Polars, PyArrow, NumPy, xarray, Dask, Modin, PySpark,
Snowpark, Snowpandas, DuckDB relations, DB-API cursors, dataclasses,
namedtuples, pydantic models, generators, plain lists/dicts/sets. Wide format is
reshaped automatically: the index becomes the x column whenever `x` is not
given, and multiple `y` columns are melted into internal columns named
`"value -- streamlit-generated"` / `"color -- streamlit-generated"`.

**The graduation list.** You must move to `st.altair_chart` for any of:

1. Selections or click events — the simple charts have **no widget plumbing at
   all**, so no `on_select`, no `selection_mode`, no `key`.
2. Faceting or small multiples.
3. Composition: `layer`, `hconcat`, `vconcat` — including combining a line with
   a bar.
4. A dual/secondary axis, or any `resolve` configuration.
5. Any transform: `aggregate`, `bin`, `timeUnit`, `window`, `filter`,
   `calculate`, `regression`, `loess`, `density`, `lookup`.
6. Scale control: log/sqrt/pow scales, explicit `domain`, `zero=False`, `nice`,
   or a named color `scheme`.
7. Axis control beyond the label text: `format`, `tickCount`, `labelAngle`,
   `orient`.
8. Encoding channels beyond x/y/color/size: `shape`, `strokeDash`, `detail`,
   `order`, `text`, `theta`/`radius` (so no pie or donut), `latitude`/`longitude`
   (so no maps), or `opacity` as a data encoding.
9. Tooltip control — the tooltip list is derived mechanically and cannot be
   customized or disabled.
10. Mark styling: point markers on lines, `interpolate` (step/monotone),
    `strokeWidth`, bar `cornerRadius`.
11. A chart title or subtitle.
12. Legend placement or title — orientation is pinned to `"bottom"`.
13. Mark types beyond line/area/bar/circle: `boxplot`, `errorband`, `rect`
    (heatmap), `rule`, `text`, `geoshape`, `arc`.
14. **A `color` column together with multiple `y` columns** — the melt consumes
    the color channel, so this combination is impossible.
15. Custom `params`, variable widgets, or conditional encodings.

**Theming.** All four hardcode `theme="streamlit"` and there is **no way to opt
out**, unlike `st.altair_chart` which accepts `theme=None`. Colors come from
`theme.chartCategoricalColors`. The `color` parameter accepts a literal
hex/`rgb()`/tuple, one of the named colors (`red`, `blue`, `primary`, …), a list
matching the number of `y` columns, or a column name.

**Silent behaviors worth knowing.** Non-numeric `y` is never rejected — it
infers as `"nominal"` and renders as a category axis. A bar chart decides
whether its x axis is discrete from the column's *first* value only, so a mixed
column can be misclassified with no diagnostic. Columns not referenced by any
parameter are dropped without notice. A color column whose first value looks
like a color silently suppresses the legend. Ordered categoricals keep their
order on the x axis, except on a bar chart with `sort=False`, but lose it on
the **color** channel, which is built without a sort.

### `st.map`

A convenience wrapper that generates **one hardcoded deck.gl
`ScatterplotLayer`**. Parameters: `data, latitude, longitude, color, size, zoom,
width, height, alt`.

**What you get.** Circles in the theme's primary color (alpha 160) on a Carto
basemap that follows the Streamlit light/dark theme (Positron / Dark Matter),
with a shared Streamlit Carto key injected automatically — **no Mapbox token
needed**. Pan/zoom is interactive via
a `NavigationControl`, even though the initial view state is server-computed.
`zoom` is auto-derived from the bounding-box span of the points when omitted.

**Limits.** `size` is a literal radius **in meters** with a 3-pixel floor —
there is no size *scale*, so you cannot map a data range onto a pixel range.
`pitch` is always 0. There is no tooltip, no legend, no stroke, and no `on_select`.

**The graduation list.** Move to `st.pydeck_chart` for: any layer type other
than `ScatterplotLayer`; multiple layers; polygons, lines, arcs, paths, or
GeoJSON geometry; 3D (pitch, bearing, extrusion); tooltips; selections; a
different basemap or tile source; `bearing`/`min_zoom`/`max_zoom`; picking and
highlight behavior; a layer `id`; or data by URL.

**Three inconsistencies worth fixing or documenting.**

- **Named colors are not supported**, unlike the simple charts, except
  `"primary"`. `color="red"` raises `StreamlitInvalidColorError`. This asymmetry
  is surprising given the two commands sit side by side in the docs.
- **A typo in `latitude`/`longitude` is silently ignored.** The lookup falls
  through to searching the default column names (`lat`, `latitude`, `LAT`,
  `LATITUDE`), so `latitude="typo_col"` on a frame with a `lat` column produces
  a plausible-looking but wrong chart with no diagnostic. Relatedly, the
  default-name search iterates a `set`, so a frame with both `lat` and
  `LATITUDE` resolves by set iteration order.
- **A typo in `size` is passed through verbatim** into the deck JSON
  (`"getRadius": "not_a_column"`), while the same mistake on `color` raises.
- Minor: `zoom` is unvalidated, and the docstring claims a range of 0–20 while
  the lookup loop can only return 19.

## Part 3 — Geospatial: `st.pydeck_chart`

**Accepted input is only a `pydeck.Deck`** (or `None` for an empty world map).
It is duck-typed on `.to_json()`, so a dict or JSON string raises a bare
`AttributeError` rather than a Streamlit error — worth a friendlier check.

**Layers available.** deck.gl 9.4.0, with four layer packages plus Carto
registered into the JSON converter, so the following all work:

- **Core:** `ScatterplotLayer`, `ArcLayer`, `LineLayer`, `PathLayer`,
  `PolygonLayer`, `SolidPolygonLayer`, `GeoJsonLayer`, `IconLayer`, `TextLayer`,
  `ColumnLayer`, `GridCellLayer`, `BitmapLayer`, `PointCloudLayer`
- **Aggregation:** `HexagonLayer`, `GridLayer`, `HeatmapLayer`,
  `ScreenGridLayer`, `ContourLayer`
- **Geo:** `TileLayer`, `MVTLayer`, `H3HexagonLayer`, `H3ClusterLayer`,
  `TerrainLayer`, `Tile3DLayer`, `TripsLayer`, `S2Layer`, `QuadkeyLayer`,
  `GeohashLayer`, `GreatCircleLayer`, and deck.gl 9.4's `A5Layer` and `WMSLayer`
- **Mesh:** `SimpleMeshLayer`, `ScenegraphLayer`
- **Carto:** the seven `CARTO_LAYERS` tile layers
- **Extensions** (#16823): every `@deck.gl/extensions` class, such as
  `DataFilterExtension`, `BrushingExtension`, and `PathStyleExtension`.
  `TerrainExtension` maps to deck.gl's `_TerrainExtension`, and unknown
  extensions are dropped with a console warning.
- **Views** (#16819): `MapView`, `OrbitView`, `OrthographicView`,
  `FirstPersonView`, and `GlobeView` (via `_GlobeView`). Non-map views get no
  basemap and no zoom buttons.

**Not available.** `@deck.gl/widgets` is declared in `package.json` but never
imported. Custom layer classes are impossible — only classes in the converter
configuration can be instantiated, plus three color functions (`colorBins`,
`colorCategories`, `colorContinuous`) and deck.gl's `@@=` accessor-expression
syntax. Only `CSVLoader` and `GLTFLoader` are registered as named loaders.
`Tile3DLayer` and `TerrainLayer` ship their own default loaders in deck.gl's
code, so they are likely usable, but this was not checked in a running app.

**Selections.** `on_select` with `selection_mode` of `"single-object"` or
`"multi-object"`. A list or set is rejected outright. Two footguns:

- **`pickable` is all-or-nothing.** We auto-set `pickable = true` on every layer
  *only if no layer declares it*. The moment any layer sets `pickable`, we stop
  injecting it everywhere — so a spec with one `pickable=True` layer and one
  that forgot it leaves the second silently unselectable.
- **Only 20 layer types get selection highlighting.** All aggregation layers
  (`HexagonLayer`, `GridLayer`, `HeatmapLayer`, `ScreenGridLayer`,
  `ContourLayer`), `TileLayer`, `TerrainLayer`, `Tile3DLayer`, `BitmapLayer`,
  `GreatCircleLayer`, `GridCellLayer`, `A5Layer`, `WMSLayer`, and every Carto
  tile layer register clicks but show **no visual feedback**.

A layer `id` is documented as required for stateful selections but is **not
enforced**; without it we fall back to deck.gl's auto-generated id and disable
orphan-selection cleanup.

**Other behaviors.** `views` are honored (see above), and the camera resets
when the views change between reruns (#17701). The docstring still says
multi-view layouts are unsupported (`deck_gl_json_chart.py:412-420`), which is
now a documentation bug. `controller` is forced on only when the spec has no
views; otherwise each view's own `controller` applies, so it can be turned off.
`map_provider=None` removes the basemap. `alt` sets `role="figure"` and an
`aria-label` on the chart. Under pandas ≥ 3 we
rewrite DataFrames to `list[dict]` **in place on the user's Deck object** — a
documented mutation side effect. `pydeck.Deck(width=...)` is ignored. Basemap
follows the Streamlit theme **only if** the spec omits `map_style`, and pydeck's
own default is non-empty, so users must pass `map_style=None` explicitly. There
is no `config.toml` option for the Mapbox token — only the `MAPBOX_API_KEY`
environment variable, `pydeck.Deck(api_keys=...)`, or a host-level config.

## Part 4 — The legacy escape hatch: `st.pyplot`

**Treat this as legacy and discourage it for new charts.** It is the only
command that does not produce a live, themed, interactive chart, and the gap is
not cosmetic — it is slower on the server by two orders of magnitude and
wrong-colored on a dark theme. It stays supported because displaying a figure
the user already has is a real and common need.

**A raster PNG at `dpi=200` with `bbox_inches="tight"`**, served from the media
endpoint and rendered in a plain `<img>`. Signature: `fig` (required),
`clear_figure`, `width`, keyword-only `alt`, and the deprecated
`use_container_width`. There is **no `height`**, no `key`, and no caption.

### Why it is discouraged

**1. It is the only command that renders on the server, and it is ~100× more
expensive.** Every other command serializes a spec and lets the browser draw.
`st.pyplot` rasterizes in the Python process on every rerun, then re-opens the
PNG with PIL to downsample it. Median Python-side payload-build time and
resulting payload, from `work-tmp/chart_serialization_bench.py`:

| Command | 1k rows | 10k rows | 100k rows | Payload @ 10k |
|---|---|---|---|---|
| `st.plotly_chart` | **0.4 ms** | 0.5 ms | 2.3 ms | 142 KB |
| `st.echarts_chart` (Arrow, re-measured)¹ | 0.2 ms | 0.3 ms | 1.5 ms | 161 KB |
| `st.echarts_chart` (JSON records, Sep 2026) | 0.8 ms | 8.2 ms | 85.5 ms | 331 KB |
| `st.altair_chart` | 3.2 ms | 2.5 ms | 2.9 ms | 157 KB |
| `st.pyplot` | **45.0 ms** | 49.4 ms | 64.8 ms | 57 KB |

¹ Re-measured on 2026-10-30 at `66731a35c6` with
[`pull-requests/17769/echarts_arrow_bench.py`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts_arrow_bench.py)
(hash split: `arrow_hash_split_bench.py` in the same folder): the same
two-float-column frame, median of 7
after a warm-up, timing the full `_normalize_spec` + `_serialize_option` path
including the content hash. The other rows are from the September run, whose
script is not available. The same run timed Altair's `_to_arrow_dataset` at
0.3 / 1.2 / 10.5 ms, higher than the Altair row above. The difference is the
hash: at `66731a35c6` Altair hashes `str(data_bytes)`, which costs ~9.4 ms at
100k rows, while ECharts hashes the bytes directly (~1.0 ms). Within that run,
ECharts' Arrow path is the cheaper of the two. #17769 switches Altair to hashing
the bytes too, which should bring both paths to roughly the same cost.

Read this carefully, because the shape matters more than the headline. The cost
is a **fixed floor you always pay**, not a function of data size — rasterizing a
1,280×960 canvas costs the same whether it holds 1,000 points or 100,000. So
`st.pyplot` is at its *worst* relative to the alternatives in the common case
(small to medium data), where it is ~14× slower than Altair and ~100× slower
than Plotly. And because that cost is server CPU inside the script run, it
scales with **concurrent users**, not with data — a page of ten pyplot charts
spends ~0.5 s of server CPU per rerun per user.

One honest counterpoint: pyplot's payload is the smallest and flattest of the
four (~60 KB regardless of row count), and it is the only one whose cost does
not grow with data. It used to beat `st.echarts_chart` at 100k rows, when
ECharts' JSON-record transport cost 85 ms. With the Arrow transport it no longer
beats any measured command at any size, so its only remaining edge is a
smaller wire payload for a genuinely enormous, static chart.

**2. It has only an author-written text alternative.** This was the sharpest
accessibility gap in September (`<img alt="0">`, no override) and is now fixed:
#17136 stopped using the array index as alt text, and #17137 added a
keyword-only `alt`. `alt=""` marks the image decorative, a whitespace-only
value becomes `None` and is logged, and #17211 feeds the text into the
fullscreen button's accessible name. Without `alt`, the `<img>` has no alt
attribute. What remains is structural: the image has no content a screen reader
can explore, while Vega-Lite exposes per-mark ARIA and ECharts generates a
data-derived description by default.

**3. Zero theming, and it is structurally unfixable.** A grep for `rcParams`
across all of `lib/streamlit` finds exactly one hit, and it is a comment. No
`plt.style.use`, no `transparent=True`, no theme colors ever reach `savefig`, and
the frontend applies no compensating filter. **On a dark theme a default
matplotlib figure is a white rectangle.**

This is not a missing feature — it is a consequence of where the rendering
happens, and it is the strongest single argument for the legacy classification.
Every other command sends *semantic data* (a spec, a DOT string, mermaid source)
to the frontend and lets the frontend apply the theme, which is the repo's
architecture rule:

> Theming and layout calculations must be done in the frontend, not the Python
> backend. Do not use `get_option("theme.primaryColor")` or similar theme
> options in backend code. This is unreliable because themes can be configured
> in multiple ways and the backend may not have access to the actual active
> theme. — `lib/streamlit/AGENTS.md:264-267`

`st.pyplot` inverts that: it bakes final pixels in Python, where the active theme
is genuinely unknowable. Three specific reasons a fix does not exist:

- **The backend cannot know the active theme.** It can be set through `[theme]`,
  `[theme.light]`, `[theme.dark]`, sidebar variants, or host config, and which
  one applies depends on the browser's color-scheme preference at render time.
- **Light/dark can switch at runtime with no rerun.** Every other chart
  re-themes in place — `st.echarts_chart` calls `setTheme` on the live instance,
  and the Vega components re-merge `spec.config` — so a toggle is instant. A
  baked PNG cannot respond at all; it would need a full script rerun to
  re-rasterize.
- **Frontend post-processing is not an option.** A CSS filter or invert would
  destroy colormaps (inverted viridis is meaningless) and any raster content in
  the figure.

So the realistic ceiling is a **documented user-side recipe** — a matplotlib
style sheet the app author maintains to match their own theme — not automatic
theming. Treat the theming gap as permanent when writing guidance.

**4. Zero interactivity.** No zoom, pan, hover, tooltip, selection, or legend
toggling. The only interaction is the fullscreen button, which scales the same
raster.

**5. Raster output with a resolution trap.** `width=<int>` bilinear-downsamples
the PNG to exactly that many pixels, then displays it at that many CSS pixels —
1× on any 2× display. Asking for a specific width silently forfeits the
`dpi=200` sharpness that `width="stretch"` preserves (capped at 1460 px = 2 ×
the 730 px content column). There is also no non-deprecated path to vector
output: SVG is reachable only through `**kwargs`, and **any** kwarg triggers a
browser-visible deprecation warning.

**6. Optional dependency.** matplotlib ships only in the `charts` extra, so the
command raises `ImportError` in a default install.

### When it is still the right answer

Displaying a matplotlib or seaborn figure the user **already has** — a plot from
an existing analysis, a library that only emits matplotlib (statsmodels
diagnostics, scikit-learn display helpers, `scipy.cluster` dendrograms), or a
figure whose exact styling must be preserved. For anything authored fresh,
recommend a Vega-based chart or `st.echarts_chart`.

This is a real and non-trivial audience: beyond seaborn, it covers plotnine,
arviz, scanpy, and most domain-specific scientific libraries, none of which have
another first-party path. So the discouragement should be scoped precisely to
*"a new chart from a dataframe"* rather than reading as *"don't display
matplotlib output"* — the latter would strand that audience with no alternative.
Because the theming gap is permanent, the accompanying guidance should be a
user-side matplotlib style-sheet recipe matching their configured theme, not a
promise that it will improve.

If a user wants the *same* figure to be interactive, `st.plotly_chart` accepts a
matplotlib figure and converts it via `mpl_to_plotly` — lossy, and long
deprecated upstream, but it is the only bridge.

The shipped skill's `references/charts.md` carries this stance (prefer
Vega-based charts and `st.echarts_chart` over Plotly and `st.pyplot`, and use
`st.pyplot` only for an existing figure), but the docstring and docs are still
neutral.

### Other behavior worth knowing

**Global state is gone.** `fig` is required; `st.pyplot()` raises `TypeError`
and `fig=None` raises `StreamlitMissingRequiredParameterError` explaining that
*"Matplotlib's global figure object is not thread-safe."* The runtime does call
`plt.close("all")` after each script run, but figures created inside
`@st.cache_resource`, at module scope, or in a repeatedly-rerunning fragment
still accumulate within a run. `clear_figure=True` calls `fig.clf()`, which
clears contents but leaves the figure registered with pyplot.

**Accepts anything that yields a matplotlib `Figure`**, so seaborn (covered by
e2e tests) and any matplotlib-backed library. It is duck-typed on
`.savefig(buf, **kwargs)`, so the annotation is stricter than the check.
`st.write` auto-dispatches matplotlib figures here. **pandas `.plot()` returns
an `Axes`, not a `Figure`**, so users must pass `ax.get_figure()`; passing the
`Axes` raises `AttributeError`. Nothing in the codebase covers this — worth a
docstring note.

## Part 5 — Diagrams, not data charts: prefer `st.mermaid_chart`

These two do not compete with the charting commands at all — they render
**node-link diagrams from a text description**, with no data binding, no
encodings, and no events. They are the right answer for architecture diagrams,
flowcharts, state machines, and ER models, and the wrong answer for anything
driven by a dataframe.

**Default to `st.mermaid_chart`.** Mermaid is themed and dark-mode aware,
reports real errors, and has a maintained product spec, while graphviz has no
color theming and no error surface. Reach for `st.graphviz_chart` only when the
diagram genuinely needs a Graphviz layout engine (`neato`, `fdp`, `circo`,
`twopi`, `osage`, `patchwork`) or real cluster support — those are its one
durable advantage. Mermaid's `layout` (`elk` or `dagre`) can be set by authors
but its layouts are otherwise per diagram type.

**The bundle argument has mostly gone.** Mermaid 12.2.0 (#16971) defaults the
top-level `layout` to `elk`, and Streamlit does not override it, so a flowchart
now loads the 436 KB ELK chunk on top of ~38 KB of mermaid code, close to
graphviz's 576 KB. (The default is read from mermaid's built config and the ELK
chunk is present in the build; that a flowchart fetches it was not observed at
runtime.) Whether to pin `layout: "dagre"` is an open question below.

| | `st.graphviz_chart` | `st.mermaid_chart` |
|---|---|---|
| Input | `graphviz.Graph`/`Digraph`/`Source`, or a raw DOT string | a mermaid source string |
| Renderer | d3-graphviz 5.6.0 + Graphviz WASM | mermaid 12.2.0, `look: "classic"` pinned to keep the flat theme |
| Diagram types | Whatever DOT expresses, laid out by 7 engines | 35+ named types |
| Theming | **font family and size only** | ~175 lines of theme mapping |
| Dark mode | **broken for unstyled graphs** | follows automatically |
| Invalid input | console error, empty div | styled in-app error with `role="alert"` |
| Accessibility | `alt` → `role="figure"` + `aria-label` (#17085) | `alt` as a `%% stAlt:` line, then `accTitle`/`accDescr`, then `"Mermaid <type>"` |
| Bundle | 576 KB gzipped chunk | ~38 KB + 436 KB ELK for a flowchart |
| Sizing default | `width="content"`, natural size | `width="stretch"`, scales to fit |
| Events | none | none |
| Spec doc | none (predates the process) | `specs/2026-05-02-mermaid-chart/product-spec.md` |

### `st.graphviz_chart` specifics

- **The `graphviz` Python package is optional even for this command.** The
  import is under `if TYPE_CHECKING` and detection uses string type-name
  comparison, so **raw DOT strings work with `graphviz` uninstalled**. The
  docstring's "You must install `graphviz>=0.19.0`" is stricter than reality.
- **pygraphviz is not supported** — an `AGraph` raises
  `StreamlitInvalidParameterTypeError`. Workaround: `A.to_string()`.
- **There is no `engine` parameter.** You choose a layout engine only by
  constructing the object with one (`graphviz.Digraph(engine="neato")`). A raw
  DOT string is **always laid out with `dot`**. Seven engines are typed and
  tested (`circo`, `dot`, `fdp`, `neato`, `osage`, `patchwork`, `twopi`);
  `sfdp` is accepted by the Python package and likely renders but is untyped
  and untested.
- **Layout runs synchronously on the main thread.** d3-graphviz wants a
  `javascript/worker` script tag, our bundle has none, so it falls back and logs
  a console warning on every chart. A large DOT source will block the UI thread;
  there is no size limit or timeout.
- **Pan/zoom is explicitly disabled** (`.zoom(false)`), so large graphs can only
  be inspected via fullscreen.
- **Images in nodes do not work** — d3-graphviz requires images to be
  pre-registered so Graphviz knows their dimensions, and we never call
  `.addImage()`.
- **Security:** the DOT is not sanitized or inspected; only rendered `<a>`
  hrefs are, via a blocklist of `javascript:` and `vbscript:` (with C0-control
  stripping). `data:` URLs are deliberately allowed. There is no DOMPurify pass
  over the graphviz SVG, which is inserted directly into the live app DOM.
- **Clusters, subgraphs, gradients, and HTML-like labels all work**, because
  this is real Graphviz.
- `alt` (#17085) sets `role="figure"` and an `aria-label`, and names the
  toolbar. A blank value becomes `None` and is logged.
- Derived from code reading: a pixel `height` neither clips, scrolls, nor scales
  the graph, contrary to the docstring's claim that "scrolling is enabled" — the
  element's container config overrides the computed `overflow: auto` with
  `overflow: visible`.

### `st.mermaid_chart` specifics

- **It is a thin wrapper over `st.markdown`**, emitting a fenced ```` ```mermaid ````
  block with a dynamically-sized fence. There is no dedicated proto or element
  type. Consequently **any ```` ```mermaid ```` block in any full-Markdown
  surface renders as a diagram** — the fence is the primary interface and
  `st.mermaid_chart` is a discovery helper. `st.code(src, language="mermaid")`
  is the escape hatch to show source instead.
- Parameters are `body`, `width`, and `alt` (#17096) — no `height`, no `key`,
  no `on_select`, all explicitly out of scope in the spec. `alt` is inserted as
  a `%% stAlt:` comment before the diagram type, which the frontend prefers over
  `accTitle`/`accDescr`. Streamlit logs a warning when the source already has
  those directives, and the marker appears in "Copy source".
- **Every diagram type in mermaid 12.2.0 is present**, including flowchart,
  sequence, class, state, ER, gantt, pie, journey, gitgraph, mindmap, timeline,
  quadrant, sankey, xychart, block, packet, architecture, treemap, radar,
  kanban, requirement, venn, the grammar diagrams, and mermaid 12's new cynefin,
  ishikawa, railroad, swimlanes, usecase, and wardley diagrams. **Two documented
  exclusions:** C4 renders incorrectly because it needs `foreignObject` HTML
  labels that our strict config disables, and ZenUML is not bundled.
- **Security is layered:** `securityLevel: "strict"`, `htmlLabels: false`, an
  *extended* locked-key list that blocks `%%{init}%%` from re-enabling
  `htmlLabels`, injecting `themeCSS`, or changing `fontFamily`,
  `altFontFamily`, or `dompurifyConfig`, and display inside a **blob-URL `<img>`**
  so no script can execute. `click` directives are inert on two independent
  counts (mermaid gates callbacks on loose mode, and we never call the returned
  `bindFunctions`). Deployments with a restrictive CSP must allow
  `img-src 'self' blob:`.
- **The `<img>` sandbox has a cosmetic cost:** the SVG cannot load the app's web
  font, so the browser falls back to a system font, and we shrink the font size
  to compensate for wider fallback metrics.
- Inherited caps: `maxTextSize` 50,000 characters and `maxEdges` 500, both in
  the locked list so users cannot raise them.
- **Wide diagrams scale down rather than scrolling**, and height is deliberately
  never clamped (a fixed max-height would squash tall diagrams into a sliver).
  Fullscreen is the escape hatch for dense diagrams.
- Mermaid is disabled while streaming (partial source shows as highlighted code
  instead of flickering errors) and in inline/truncated contexts.
- **Gotcha:** `StreamlitMarkdown` applies a global `:material/` → `:material_`
  replacement over the entire source *including inside fenced blocks*, so a
  diagram containing the literal text `:material/` is silently rewritten.
- Toolbar offers fullscreen, download as PNG (2× scaled), and copy source.

## Cross-cutting findings

### Events and selections: five of twelve

| Supports events | Display-only |
|---|---|
| `st.plotly_chart` (`points`/`box`/`lasso`) | the four simple charts |
| `st.altair_chart` (named params) | `st.map` |
| `st.vega_lite_chart` (named params) | `st.pyplot` |
| `st.pydeck_chart` (`single-object`/`multi-object`) | `st.graphviz_chart` |
| `st.echarts_chart` (series `selectedMode` / `brush`) | `st.mermaid_chart` |

The event-capable commands use **four different mental models** for enabling
selection, and the docs should compare them in one place rather than hope users
infer them:

| Command | How selection is enabled | What comes back |
|---|---|---|
| `st.plotly_chart` | nothing beyond `on_select`; the `selection_mode` parameter (default: all of `points`/`box`/`lasso`) narrows it | point indices, box/lasso geometry |
| `st.altair_chart` / `st.vega_lite_chart` | named `select` params *in the spec* | one entry per param name |
| `st.pydeck_chart` | an `id` on every layer (Streamlit sets `pickable` when no layer does); a single-value `selection_mode`, `"single-object"` by default or `"multi-object"` | objects per layer `id` |
| `st.echarts_chart` | ECharts' own `selectedMode` / `brush` keys *in the spec*, no Streamlit parameter | series-grouped indices plus brush `areas` |

ECharts and Vega-Lite are the two spec-enabled models, but they fail
differently when the spec enables nothing. Vega-Lite raises
(`vega-on-select-without-spec-selections`), while ECharts logs a warning and
returns an empty selection on every rerun. ECharts deliberately does not raise,
because series are often generated from data, and a filtered frame that yields
`series: []` would turn an ordinary rerun into a crash.

### Theming: two commands are broken in dark mode, and only one is fixable

| Theming quality | Commands |
|---|---|
| Full, automatic | simple charts, `st.altair_chart`, `st.vega_lite_chart` (including `bind` controls, #16813), `st.echarts_chart` (including `darkMode`, legend, axis-pointer, and `dataView` theming, #17750), `st.mermaid_chart` |
| Full with caveats | `st.plotly_chart` (global template leak, forced bold titles, 10 trace types themed, `theme=None` falls back to Plotly's light palette) |
| Partial | `st.map` (basemap follows theme; markers use the primary color) and `st.pydeck_chart` (basemap follows theme; layer colors are the user's) |
| **Font only** | `st.graphviz_chart` — black strokes and text, transparent background |
| **None** | `st.pyplot` — white figure background |

Both produce genuinely poor output on a dark theme, but for **different reasons,
and the distinction determines whether a fix is possible**. The dividing line is
*where the pixels are produced*.

- **`st.graphviz_chart` is fixable.** The DOT string is sent to the frontend and
  rendered there by d3-graphviz, so the frontend holds both the source *and* the
  active theme. It could inject `bgcolor` / `fontcolor` / `color` defaults into
  the DOT before `renderDot`, exactly the way we inject `grid` and `aria`
  defaults into ECharts options. Users cannot work around it themselves, because
  backend code cannot read theme options — which makes this a real bug rather
  than a limitation.
- **`st.pyplot` is not fixable.** It rasterizes in Python, before the frontend
  and its theme are in the picture. See
  [Part 4](#part-4--the-legacy-escape-hatch-stpyplot) for the full argument:
  the backend cannot reliably know the active theme, a baked PNG cannot respond
  to a runtime light/dark toggle the way every other chart does, and frontend
  post-processing would destroy colormaps. The realistic ceiling is a documented
  user-side matplotlib style sheet.

This asymmetry is worth holding onto when triaging: one is a bug to fix, the
other is a permanent property to document.

### Accessibility: every command now takes `alt`

All twelve commands gained a keyword-only `alt` between September and October
(#17041, #17069, #17080, #17081, #17085, #17086, #17096, #17137). A
whitespace-only value is treated as `None` and logged everywhere; `alt=""` means
decorative only on `st.pyplot` (and `st.image`). What still differs is the
content *behind* the name:

| Accessibility affordance | Commands |
|---|---|
| `alt` → Vega-Lite `description` (the `aria-label` of `role="graphics-document"`), plus per-mark ARIA and `description` encoding | `st.altair_chart`, `st.vega_lite_chart`, simple charts (SVG renderer, so marks are real DOM nodes) |
| Auto-generated, data-derived chart description by default; `alt` replaces it | `st.echarts_chart` (`aria.enabled: true` fills only a missing key; a non-empty `alt` forces it on) |
| `alt`, else `accTitle` / `accDescr`, else typed alt text per diagram | `st.mermaid_chart` |
| `alt` as the container's `aria-label` (`role="figure"`); the chart content itself has no text alternative | `st.plotly_chart`, `st.map`, `st.pydeck_chart`, `st.graphviz_chart` |
| `alt` on the `<img>` (decorative with `alt=""`); no alt attribute when omitted | `st.pyplot` |

The September outlier (`st.pyplot`'s `<img alt="0">` with no override) is fixed.
ECharts is the one command where omitting `alt` is often better, because its
generated description already summarizes the data.

### Server vs. browser render cost

`st.pyplot` is the only command that rasterizes in the Python process; the other
eleven serialize a spec or a string and let the browser draw. That makes its
per-rerun cost server CPU rather than client CPU, which is the scarce resource in
a multi-user deployment. See the measured table in
[Part 4](#part-4--the-legacy-escape-hatch-stpyplot): ~45 ms versus 0.4 ms for
`st.plotly_chart` at 1,000 rows.

The September benchmark also found `st.echarts_chart` the *most* expensive
command at 100k rows (85 ms), because it sent JSON records. The Arrow transport
(#17678) brought that to 1.5 ms, so ECharts now sits with Plotly and Altair
among the cheap commands for a dataframe in `dataset.source`.

The browser side is a different story: from 10k rows on, client rendering
dominates for all three, by 5–100× at 1M rows. See
[Chart rendering performance](2026-10-30-chart-rendering-performance.md) for
time-to-settled, long tasks, memory, and update cost from 1k to 2M rows.

### Data transport: Vega and ECharts use Arrow

`st.altair_chart`, `st.vega_lite_chart`, the four simple charts, and
`st.echarts_chart`'s `dataset.source` frames ship columnar Arrow IPC on
dedicated proto fields. All of them serialize through
`convert_anything_to_arrow_bytes` and reference each table by content hash from
the spec. Everything else inlines data as JSON in a single string field: Plotly
(mitigated by plotly.py ≥6 base64 typed arrays), ECharts `series.data` and other
inline arrays, and both deck.gl commands. For the same dataframe,
`st.pydeck_chart` is materially heavier on the wire than `st.altair_chart`, and
so is an ECharts chart that inlines its data instead of using `dataset.source`.

Neither library takes columnar input, so both frontends rebuild row objects from
the Arrow table: Vega merges named datasets into `spec.datasets` before embed
(#16886), and ECharts rebuilds rows in its parse step. For ECharts that rebuild
costs about what the old `JSON.parse` did (~21 ms at 100k × 5), so its Arrow
gain is mostly on the server and the wire. The smaller payload still cut page
render for that chart from ~1,000 ms to ~430 ms in the PR's manual QA.

### Not covered here: lightweight in-cell and in-metric charts

Two more chart surfaces exist outside the twelve commands and are often the
better answer for a dashboard: `st.metric(chart_data=..., chart_type="line" |
"bar" | "area")` draws a sparkline under a KPI, and
`st.column_config.LineChartColumn` / `BarChartColumn` / `AreaChartColumn` draw
one per row in `st.dataframe`. Both are themed and need no chart command. The
`Metric` sparkline is Vega-based, which is why it shares the Vega chunk.

## Positioning for docs and skills

### The stance

1. **Vega-based charts are the default.** Start with the simple charts and
   graduate to `st.altair_chart`. Altair is a required dependency, the
   templates in the shipped skill use it, and it covers everyday and
   statistical charts.
2. **ECharts is the second preferred engine**, not a niche escape hatch. Reach
   for it for chart types Vega-Lite lacks (graphs, trees, sankey, chord,
   sunburst, treemap, gauge, radar, funnel, calendar, candlestick), for
   dashboard chrome (`dataZoom`, `toolbox`, `visualMap`), for click-through on
   relationship charts, and when animated updates matter.
3. **Plotly is a specialist.** Recommend it for 3D, volumetric, and the few
   Plotly-only scientific traces, and for figures the user already has. Do not
   suggest it for 2D charts that Vega-Lite or ECharts draw.
4. **`st.pyplot` is legacy**, for existing matplotlib figures only.
5. **Prefer one engine per page**: Vega by default, ECharts across the page
   when it needs several ECharts-only charts, and a mix when a chart needs
   something the main engine lacks.
6. **Operational dashboards lean ECharts** across the page; analytical
   dashboards lean Altair.
7. **ECharts data goes in `dataset.source`** as one dataframe, not inline
   lists, for Arrow transport and agent-API access.

### The one-paragraph version

> Streamlit's chart commands fall into a few groups. For a quick chart from a
> dataframe, reach for **`st.line_chart`**, **`st.bar_chart`**,
> **`st.area_chart`**, or **`st.scatter_chart`** — they are themed and sized for
> you. When you need more control, graduate to **`st.altair_chart`** for custom
> encodings, aggregation, small multiples, and linked selections. Use
> **`st.echarts_chart`** for chart types Altair doesn't have — network graphs,
> trees, sankey and chord diagrams, sunbursts, gauges, candlesticks — and for
> dashboards that want built-in zoom sliders, toolbars, smooth animated updates,
> or click-through selections. Prefer one of these two engines per page, and
> mix them when a chart needs it. Use **`st.plotly_chart`** for 3D and scientific charts
> or a Plotly figure you already have. For geospatial data use **`st.map`** for
> quick point maps and **`st.pydeck_chart`** for everything else. For
> hand-authored diagrams — flowcharts, sequence diagrams, ER models — use
> **`st.mermaid_chart`**. **`st.pyplot`** renders a matplotlib figure as a static
> image; prefer one of the charting commands above for new work, since a pyplot
> chart is not interactive, does not follow your app's theme, and is rendered on
> the server.

### Decision table

| If you need… | Use | Because |
|---|---|---|
| A quick chart from a dataframe | `st.line_chart` / `st.bar_chart` / `st.area_chart` / `st.scatter_chart` | Themed, sized, and Arrow-backed with no spec to write |
| Aggregation, binning, regression, or density | `st.altair_chart` | These are in-spec transforms; ECharts wants pre-binned data and has no regression or density |
| Small multiples / faceting | `st.altair_chart` | `facet` and `repeat` generate panels from a data field |
| Linked brushing across several views | `st.altair_chart` | One spec, no host code; `on_select` returns the selection |
| A chart title, custom tooltip, dual axis, or log scale | `st.altair_chart` | None of these are exposed on the simple charts |
| Network graph, tree, sankey, or chord | `st.echarts_chart` | Native series with the layout included |
| Clicking a network node or sankey link to drive the app | `st.echarts_chart` | `on_select` reports nodes and edges separately; no other command selects on these charts |
| Gauge, funnel, radar, sunburst, treemap, calendar heatmap, or candlestick | `st.echarts_chart` | First-class series; Vega-Lite lacks or composes them |
| A zoom slider, in-chart toolbar, or filtering color legend | `st.echarts_chart` | `dataZoom`, `toolbox`, `visualMap` are option config |
| Charts whose values should animate when a widget changes them | `st.echarts_chart` (with a `key` if it uses `on_select`) | Updates tween from old to new values; Vega-Lite has no animation |
| Many dense charts on one page | `st.echarts_chart` | One 2D canvas per chart; no WebGL context ceiling |
| A page that already needs several ECharts-only charts | `st.echarts_chart` for its other charts too | One look and one interaction model per page |
| An operational dashboard (KPIs, monitoring, filter-driven charts) | `st.echarts_chart` across the page | Animated filter updates, `dataZoom` on time series, consistent gauges and funnels, fast canvas |
| An analytical dashboard (aggregation, faceting, linked brushing) | `st.altair_chart` across the page | In-spec transforms and composition |
| 3D surfaces, meshes, or volumetrics | `st.plotly_chart` | The only 3D *charting* route in Streamlit |
| Violin, ternary, carpet, or Smith charts | `st.plotly_chart` | First-class traces nothing else has |
| A Plotly figure you already have | `st.plotly_chart` | Don't rewrite working figures |
| Points on a map, fast | `st.map` | One call; Carto basemap follows your theme, no token needed |
| Polygons, arcs, heatmaps, 3D geography, tooltips, or map selections | `st.pydeck_chart` | `st.map` is a single `ScatterplotLayer` with no tooltip |
| A street/tile basemap under a *chart* | `st.plotly_chart` | MapLibre traces; ECharts geo is not supported |
| A flowchart, sequence diagram, ER model, or Gantt chart | `st.mermaid_chart` | Themed, dark-mode aware, real error messages |
| A Graphviz layout engine (`neato`/`fdp`/`circo`/`twopi`) or clusters | `st.graphviz_chart` | Its one durable advantage; set colors yourself or it will be unreadable on a dark theme |
| Selections / click events | `st.altair_chart`, `st.echarts_chart`, `st.pydeck_chart`, or `st.plotly_chart` | The other commands are display-only |
| A sparkline next to a KPI or in a table row | `st.metric(chart_data=...)` or a `*ChartColumn` | No chart command needed |
| To display a matplotlib or seaborn figure you **already have** | `st.pyplot` | The only route; accepts any object with `savefig`. Theme it yourself and expect no interactivity |
| A *new* chart, when the data is in a dataframe | anything **but** `st.pyplot` | pyplot is legacy: server-rendered, unthemed, and non-interactive |

### Graduation paths — say these explicitly

- `st.line_chart` / `st.bar_chart` / `st.area_chart` / `st.scatter_chart` →
  **`st.altair_chart`**. Same engine, full grammar. Trigger words: title,
  tooltip, dual axis, log scale, facet, layer, aggregate, selection.
- `st.altair_chart` → **`st.echarts_chart`** when the chart type is missing
  from Vega-Lite. Trigger words: network, graph, tree, sankey, chord, sunburst,
  treemap, gauge, radar, funnel, calendar, candlestick, zoom slider, animated.
- `st.map` → **`st.pydeck_chart`**. Same engine, full layer catalog. Trigger
  words: polygon, arc, heatmap, hexagon, 3D, tooltip, multiple layers,
  selection, basemap.
- `st.pyplot` → a Vega-based chart or **`st.echarts_chart`** when the user is
  willing to rewrite, or `st.plotly_chart` if they want the *same figure* to be
  interactive (`mpl_to_plotly`, lossy and long deprecated upstream).

### Anti-patterns — what not to say

1. **Do not position ECharts as the statistical option.** Steering a histogram
   to `st.echarts_chart` means telling the user to precompute bins. Box plots
   are fine (the `echarts:boxplot` transform computes quartiles), but violin,
   KDE, regression, and LOESS are absent.
2. **Do not call `st.echarts_chart` a static or animation-free chart.** Entry
   animations, update tweens, `universalTransition` morphs, and `timeline` all
   work. The one caveat is that an unkeyed `on_select` chart remounts, and so
   replays its entry animation, on every spec change.
3. **Do not repeat the Altair 5,000-row limit** as a Streamlit constraint.
4. **Do not describe `st.echarts_chart` as a general ECharts wrapper.** Maps,
   3D, `custom` series, and every JS callback are rejected. Point users at
   string-template formatters, number-format `valueFormatter` strings, and
   `{@dimension}` tooltip templates up front, because a large share of gallery
   examples use `formatter` functions and will not port as written.
5. **Do not present `st.pyplot` as a peer of the other chart commands.** Treat
   it as legacy. It is the correct answer only for displaying a figure the user
   already has; it should not appear in "how do I chart this dataframe?"
   guidance, examples, or tutorials, and it should never be the first suggestion
   for a new chart. When it is mentioned, say why: no interactivity, no theming,
   and server-rendered.
6. **Do not recommend `st.graphviz_chart` for diagrams by default** — prefer
   `st.mermaid_chart`, which is themed, dark-mode aware, and shows real error
   messages. Do not claim mermaid is much lighter any more; with ELK it is
   close to graphviz. Reserve graphviz for cases needing its layout engines or
   cluster support.
7. **Do not present Plotly as the default interactive option.** Older guidance
   and many tutorials reach for `px` first. In Streamlit, Vega-based charts and
   ECharts also have tooltips and selections, follow the theme more closely,
   ship far smaller bundles (276 KB and 369 KB against 1,380 KB), and need no
   extra package. Keep Plotly for 3D, scientific traces,
   and existing figures.
8. **Do not mix engines on a page without a reason.** Alternating Altair and
   Plotly (or ECharts) charts gives a page two tooltip styles, two toolbars, and
   two selection gestures. One ECharts-only chart on an Altair page is a reason;
   personal preference per chart is not.
9. **Do not imply `on_select` alone makes an ECharts chart selectable.** The
   spec must enable it with a series `selectedMode` or a `brush`. Otherwise the
   chart renders, logs a warning, and returns an empty selection forever. Show
   one of those keys in every ECharts selection example, and never suggest a
   `selection_mode` parameter, which `st.echarts_chart` does not have.

### Guidance that changes when the planned follow-ups land

**If the ECharts GL extension ships:**

- ECharts gains spectacle 3D (globe, `bar3D`, `surface`, `scatter3D`) but **not**
  scientific volumetrics (`volume`, `isosurface`, `cone`, `streamtube`), which
  ECharts-GL does not cover. Keep pointing those at Plotly.
- The WebGL context cap then applies to ECharts GL charts too, so the "many
  dense charts on one page" row must be qualified to core (non-GL) ECharts. Note
  the page budget is already shared with Plotly WebGL traces and
  `st.pydeck_chart`, which uses two contexts per chart.
- There will then be **three** commands offering 3D geography
  (`st.plotly_chart`, `st.pydeck_chart`, ECharts GL globe/geo3D), which needs an
  explicit tiebreak in the docs. The natural split: pydeck for data-driven 3D
  geography, ECharts for presentation globes, Plotly for scientific 3D.
- Bundle impact needs its own decision: GL is a separate package on top of the
  359 KB gzipped core.

## Open questions and suggested follow-ups

Roughly in descending order of value-to-effort.

**Resolved since September:** both documentation bugs (`chartCategoryColors`
and the graphviz dagre-d3 claim, #16815); an `alt` parameter for `st.pyplot`
(#17137) and every other chart command; Arrow transport for `st.echarts_chart`
(#17678); registering `@deck.gl/extensions` (#16823); honoring pydeck `views`
(#16819); and ECharts selections (#16786). The "merge control to unlock
`universalTransition`" item is dropped: it already works (correction 6).

**Addressed in [#17769](https://github.com/streamlit/streamlit/pull/17769)**
(open as of 2026-10-30): the skill's `references/charts.md`; `st.pyplot`,
`st.plotly_chart`, and `st.graphviz_chart` docstrings that recommend Vega-based
charts, `st.echarts_chart`, or `st.mermaid_chart`; the ECharts spec's
merge-control note; rejecting `mapbox3D` / `maptalks3D`; hashing Vega's Arrow
bytes directly; the `st.pyplot` HiDPI and pandas-`Axes` notes; the Plotly
`scroll_zoom` docstring; the graphviz install note (only graph objects need
the `graphviz` package); the operational-dashboard and `dataset.source`
guidance in the skill's `charts.md` and `dashboards.md`; and converting the
operational dashboard templates (`dashboard-metrics`, `dashboard-compute`,
`dashboard-stock-peers`) to ECharts, with `dataset.source` dataframes, `encode`,
number-format tooltips, and zoom sliders
([screenshots and notes](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/notes.md)).
The other four templates stay on Altair as analytical examples. Converting
them also surfaced an ECharts frontend fix, which ships separately in
[#17780](https://github.com/streamlit/streamlit/pull/17780): chart failures and
unknown series types are logged to the browser console (before, they only
showed as an in-chart alert, or not at all in a release build), and a new option
after a failed one replaces the ECharts instance, which ECharts otherwise left
stuck and blank.

1. **Bring docs.streamlit.io in line with the stance.** The skill and the
   docstrings now carry it; the chart overview page is still neutral. Present
   Vega-based charts as the default and ECharts as the second engine, frame
   `st.plotly_chart` as the 3D, scientific, and existing-figure option, frame
   `st.pyplot` as "display an existing figure" with the theming limitation
   stated as **permanent**, and say "prefer one engine per page". Scope the
   pyplot discouragement to new dataframe charts so the matplotlib-only
   ecosystem is not stranded.
2. **Keep unkeyed ECharts selection charts mounted across spec changes.** The
   element ID doubles as the React key, and for an unkeyed `on_select` chart it
   includes the spec, so every data change remounts the chart: the entry
   animation replays and `dataZoom`/legend state resets. Separating the remount
   identity from the widget ID would make these charts tween like display-only
   ones.
3. **Decide mermaid 12's layout default.** Mermaid 12 defaults to ELK (436 KB
   gzipped), and Streamlit doesn't override it. Confirm at runtime that a
   flowchart fetches the ELK chunk, then decide between pinning
   `layout: "dagre"` (lighter, mermaid 11 look) and accepting ELK (better
   layouts).
4. **Dark-mode theming for `st.graphviz_chart`.** The frontend holds both the
   DOT and the active theme, so it could inject `bgcolor`/`fontcolor`/`color`
   defaults before `renderDot`, the way we inject `grid` and `aria` defaults into
   ECharts options. Users cannot work around it themselves because backend code
   cannot read theme options, which makes this a bug rather than a limitation.

   **Explicitly not on this list: theming for `st.pyplot`.** It is structurally
   unfixable — see [Part 4](#part-4--the-legacy-escape-hatch-stpyplot). The most
   we should do is publish a user-side matplotlib style-sheet recipe and state
   the limitation plainly in the docstring.
5. **Drop the midnight time from ECharts time-axis tooltips.** On a `time`
   axis spanning less than about five months, the axis tooltip header reads
   `YYYY-MM-DD 00:00:00` for daily data (seen in the converted
   `dashboard-stock-peers` template). The header comes from
   `axisPointer.label.formatter`, and `TimeScale.getLabel` switches to second
   precision for spans under a few months. A JSON string formatter can't fix
   it, but the frontend can inject a function default on `time` axes (as it
   already does for `valueFormatter`) that drops a midnight time, without a
   new Python API.
6. **ECharts selection follow-ups the spec defers.** A `selection_mode`
   convenience that injects `selectedMode`/`brush`, seeding `data[].selected`
   into the initial state, a runtime check for series that accept
   `selectedMode` but never fire (`gauge`, `funnel`), and keyboard selection.
   The first one would also cut the selection models in the
   [events table](#events-and-selections-five-of-twelve) from four to three.
7. **`st.map` inconsistencies.** Named colors other than `"primary"` rejected
   while the simple charts accept them; a `latitude`/`longitude` typo silently
   falls back to default column names; a `size` typo passes through verbatim
   while `color` raises.
8. **Document the Vega canvas-renderer escape hatch.** Undocumented today and
   the single best fix for dense Altair scatters.
9. **Vega composite charts with `height="stretch"`.** Facet, repeat, and concat
   charts with a stretch height and no definite parent height still render
   empty (#17410 fixed the single-view case).
10. **`st.pydeck_chart` docstring and validation.** The docstring says
   multi-view layouts are unsupported; #16819 registered the view classes, but
   whether several simultaneous views render was not verified. A dict raises a
   bare `AttributeError`, and the `pickable` all-or-nothing rule is an easy
   silent failure. `@deck.gl/widgets` is declared in `package.json` but never
   imported.
11. **`pio.templates.default` leakage.** A figure built after `import streamlit`
    and rendered outside Streamlit paints sentinel colors.
12. **Plotly LaTeX labels.** plotly.js renders TeX only with a global MathJax,
    which Streamlit never loads, so `$...$` labels show a console warning
    instead of math (code reading). Document it, or load MathJax on demand.
13. **Bundle topojson for offline Plotly geo**, or document the CDN dependency
    for air-gapped deployments.
14. **`st.graphviz_chart` web worker.** Layout currently blocks the main thread
    and logs a console warning on every render because no matching script tag
    exists.
15. **`st.mermaid_chart` telemetry gap.** The spec claims markdown-based mermaid
    blocks are tracked via frontend telemetry; no such call exists. Only
    `st.mermaid_chart` itself is tracked.

## Sources

**Upstream:** [ECharts examples](https://echarts.apache.org/examples/en/index.html) ·
[ECharts 6 features](https://echarts.apache.org/handbook/en/basics/release-note/v6-feature/) ·
[Plotly Python](https://plotly.com/python/) ·
[Plotly performance](https://plotly.com/python/performance/) ·
[Plotly animations](https://plotly.com/python/animations/) ·
[Altair gallery](https://altair-viz.github.io/gallery/index.html) ·
[Altair large datasets](https://altair-viz.github.io/user_guide/large_datasets) ·
[Vega-Lite gallery](https://vega.github.io/vega-lite/examples/) ·
[vega-lite#4060 (animation)](https://github.com/vega/vega-lite/issues/4060) ·
[deck.gl layers](https://deck.gl/docs/api-reference/layers) ·
[mermaid config schema](https://mermaid.js.org/config/schema-docs/config.html)

**In-repo:** `lib/streamlit/elements/{plotly_chart,vega_charts,echarts_chart,map,deck_gl_json_chart,pyplot,graphviz_chart,mermaid_chart}.py` ·
`lib/streamlit/elements/lib/{built_in_chart_utils,streamlit_plotly_theme,image_utils}.py` ·
`frontend/lib/src/components/elements/{PlotlyChart,ArrowVegaLiteChart,EChartsChart,DeckGlJsonChart,GraphVizChart,ImageList}/` ·
`frontend/lib/src/components/shared/StreamlitMarkdown/MermaidChart.tsx` ·
`proto/streamlit/proto/{PlotlyChart,VegaLiteChart,EChartsChart,DeckGlJsonChart,GraphVizChart}.proto` ·
`specs/2026-07-06-echarts-chart/product-spec.md` ·
`specs/2026-05-02-mermaid-chart/product-spec.md` ·
`frontend/lib/src/components/elements/PlotlyChart/mapboxCompat.ts` ·
`frontend/lib/src/components/elements/EChartsChart/{useEChartsSelections,arrowDataset,insideDataZoomWheel,CustomTheme}.ts` ·
`lib/streamlit/.agents/skills/developing-with-streamlit/references/charts.md` ·
PRs [#16786](https://github.com/streamlit/streamlit/pull/16786) (ECharts selections),
[#17678](https://github.com/streamlit/streamlit/pull/17678) (ECharts Arrow transport),
[#16740](https://github.com/streamlit/streamlit/pull/16740) (plotly.js 4),
[#16971](https://github.com/streamlit/streamlit/pull/16971) (mermaid 12),
[#16819](https://github.com/streamlit/streamlit/pull/16819) and
[#16823](https://github.com/streamlit/streamlit/pull/16823) (deck.gl views and extensions)
