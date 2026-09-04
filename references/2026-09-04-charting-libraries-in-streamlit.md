# Charting in Streamlit: capability and positioning reference

A comparison of **all twelve** first-party chart and diagram commands, scoped
deliberately to *what is actually reachable through our Python API* rather than
what the upstream libraries can do standalone. The two differ more than any
upstream documentation suggests, in both directions: our Vega integration is
*better* at large data than Altair is by default, while our ECharts integration
cannot reach ECharts' headline animation feature at all, and two commands are
effectively unusable in dark mode.

The second half proposes **positioning copy** for `docs/` and the
`developing-with-streamlit` skill, so we can answer "which chart command should
I use?" consistently.

## Bottom line

The twelve commands are not twelve competitors. They fall into **five
categories**, and most of the questions people ask are really "which category?"

| Category | Commands | Engine |
|---|---|---|
| Convenience layer over Vega-Lite | `st.line_chart`, `st.bar_chart`, `st.area_chart`, `st.scatter_chart` | Vega-Lite (same as `st.altair_chart`) |
| General-purpose charting | `st.altair_chart` / `st.vega_lite_chart`, `st.plotly_chart`, `st.echarts_chart` | Vega-Lite, plotly.js, ECharts |
| Geospatial | `st.map` (convenience), `st.pydeck_chart` | deck.gl |
| Diagrams, not data charts | **`st.mermaid_chart`** (preferred), `st.graphviz_chart` | mermaid, Graphviz (WASM) |
| **Legacy — discourage** | `st.pyplot` | matplotlib → static PNG |

Two of the categories contain a **convenience/power pair on the same engine**:
simple charts graduate to `st.altair_chart`, and `st.map` graduates to
`st.pydeck_chart`. Both pairs have the same shape — the convenience command has
a restricted parameter set, no selections, and no `key`. Framing them as
graduation paths rather than alternatives is the single biggest clarity win
available in the docs.

Two of the twelve should carry an explicit preference rather than a neutral
description:

- **`st.pyplot` is legacy and should be discouraged for new charts.** It does
  not feel like a modern integrated chart and it is not a small penalty: it
  costs ~45 ms of *server* CPU per rerun versus 0.4 ms for `st.plotly_chart`
  (measured, see [Part 4](#part-4--the-legacy-escape-hatch-stpyplot)), is a
  non-interactive raster, and is invisible to screen readers. Critically, its
  theming gap is **structural rather than unfinished** — it bakes pixels in
  Python, where the active theme is unknowable and a runtime light/dark toggle
  cannot reach it — so it will never look native no matter what we build. It
  remains the right answer for exactly one job: displaying a matplotlib or
  seaborn figure a user already has.
- **`st.mermaid_chart` should be preferred over `st.graphviz_chart`** wherever
  the diagram can be expressed in mermaid. Mermaid is themed and dark-mode
  aware, an order of magnitude lighter (~61 KB vs. 576 KB gzipped), shows real
  in-app error messages, and has a maintained spec. Reserve graphviz for
  diagrams that genuinely need its layout engines or cluster support.

Among the three general-purpose integrations:

| Command | The job it wins | The reason |
|---|---|---|
| `st.altair_chart` / `st.vega_lite_chart` | Statistical exploration, small multiples, linked multi-view analysis | Transforms, faceting, and cross-filtering are language features, and our Arrow transport removes Altair's usual data-size ceiling |
| `st.plotly_chart` | 3D, scientific, and tile-map charts; fastest path from a dataframe | We ship the **full** plotly.js, so every trace type works — including the 3D suite nothing else here has |
| `st.echarts_chart` | Relationship, hierarchy, and flow diagrams; dashboard chrome; dense canvas rendering | Native force-directed graphs, trees, chord, sankey, gauges, plus `dataZoom`/`toolbox`/`visualMap` without host code |

Four cross-cutting findings that matter more than any single chart type:

1. **Only four of twelve commands report events to Python** —
   `st.plotly_chart`, `st.altair_chart`, `st.vega_lite_chart`, and
   `st.pydeck_chart`. The other eight are display-only. `st.echarts_chart`
   selections are a committed follow-up.
2. **`st.pyplot` and `st.graphviz_chart` are effectively broken in dark mode.**
   Neither applies any Streamlit color theming, so a default figure or an
   unstyled graph renders as black-on-white or black-on-transparent.
3. **`st.pyplot` is the only command that renders on the server**, and it costs
   roughly 100× more Python CPU per rerun than `st.plotly_chart`. Every other
   command serializes a spec and lets the browser draw.
4. **Only the Vega integration uses Arrow.** Plotly, ECharts, pydeck, and
   `st.map` all inline their data as JSON in a single spec string.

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
  packages, and the mermaid 11.17.2 diagram directory.
- **Streamlit behavior** was audited end to end across the Python element
  modules, the corresponding frontend components, and the protobuf definitions.
  Several claims were verified empirically (a 50k-row Altair chart, `to_json`
  output for NumPy-backed figures, `st.map` deck JSON, `st.map` zoom levels).
- **Bundle sizes** are measured, with the basis noted per row: either `gzip -9`
  on `dist/*.min.js` in `frontend/node_modules`, or on the built chunks in the
  committed `lib/streamlit/static/static/js/` output.
- **Serialization cost** was benchmarked locally with
  `work-tmp/chart_serialization_bench.py`, which times the dominant Python-side
  payload-build primitive each command runs per rerun, using Streamlit's own
  options (median of 7 runs after a warm-up). It measures server work only, not
  browser render time.

**Versions as audited** (branch `feature/echarts-chart-v1`, Sep 2026):
plotly.js 3.7 / plotly.py `>=4.0.0`; vega 6.4 + vega-lite 6.4.3 + vega-embed 7.1
/ altair `>=5.0.0,<7`; echarts 6.1.0; deck.gl 9.3.10 + react-map-gl 5.3.21 +
mapbox-gl 1.13.2; pydeck `>=0.8.0b4,<1`; d3-graphviz 5.6.0 + `@hpcc-js/wasm`
2.22.4; mermaid 11.17.2; matplotlib `>=3.0.0` and graphviz `>=0.19.0` (both in
the `charts` extra).

**Caveats.** `st.echarts_chart` is unreleased and described from branch state.
Performance ceilings are orders of magnitude synthesized from each project's own
performance guidance, not lab benchmarks on Streamlit's transport. The `compose`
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
| `st.echarts_chart` | ECharts | JSON records | **none yet** | full | both |
| `st.map` | deck.gl | JSON | — | basemap only | no `"content"` |
| `st.pydeck_chart` | deck.gl | JSON | `on_select` | basemap + selection colors | no `"content"` |
| `st.graphviz_chart` | Graphviz WASM | DOT string | — | **font only** | both |
| `st.mermaid_chart` | mermaid | markdown fence | — | full | `width` only |
| `st.pyplot` *(legacy)* | matplotlib | PNG via media endpoint | — | **none** | `width` only |

Shipped JavaScript weight, all lazily code-split except the Vega stack:

| Chunk | Min + gzip | Basis |
|---|---|---|
| Vega stack (vega + vega-lite + vega-embed) | 272 KB | `node_modules` dist |
| ECharts 6.1 full | 359 KB | `node_modules` dist |
| plotly.js 3.7 full | 1,429 KB | `node_modules` dist |
| `DeckGlJsonChart` chunk | 737 KB | built chunk |
| `GraphVizChart` chunk | 576 KB | built chunk |
| mermaid core + parser + flowchart | ~61 KB | built chunks |

`DeckGlJsonChart` is the largest single element chunk in the build. Its
`GraphVizChart` neighbor barely compresses because the Graphviz WASM binary is
embedded in the JS rather than fetched as a separate asset.

## Corrections: things that are true upstream but not in Streamlit

These are the claims to stop repeating. Each is a case where the upstream
library's documented limitation does not describe our integration, or where our
integration adds a limitation the library does not have.

### 1. Altair's 5,000-row `MaxRowsError` does not apply in Streamlit

Every comparison treats this as the defining constraint of Altair. It is not a
constraint of `st.altair_chart`. Streamlit registers its own Altair data
transformer that replaces each dataframe with a content-hash name reference
before calling `chart.to_dict()`, ships the rows as **Arrow IPC bytes on
separate protobuf fields**, and injects them into the Vega view client-side with
`view.insert()`:

```python
# lib/streamlit/elements/vega_charts.py
def _to_arrow_dataset(data: Any, datasets: dict[str, Any]) -> dict[str, str]:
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

### 4. We ship the *full* plotly.js — 3D and every trace type work

Three of the four analyses hedged on this. `react-plotly.js` imports
`plotly.js/dist/plotly`, the complete 4.85 MB minified build, and there is no
Vite alias or partial bundle anywhere in the repo. **The list of trace types
unavailable in Streamlit is empty**: all ~50 traces ship, including
`scatter3d`, `surface`, `mesh3d`, `isosurface`, `volume`, `cone`, `streamtube`,
`carpet`, `scattersmith`, and `parcats`.

Two adjacent gotchas that *are* real:

- **Geo traces fetch topojson from `cdn.plot.ly/un/` at runtime.** We never
  override `topojsonURL` and do not bundle `plotly-geo-assets.js`, so
  `scattergeo` / `choropleth` break in air-gapped deployments.
- **Mapbox-family traces need a user-supplied access token**; we set none.

### 5. We ship the *full* ECharts too — the restrictions are policy

The frontend does `import * as echarts from "echarts"`, the full
self-registering build. Every core series and component is registered,
including `CustomChart`, `MapChart`, `GeoComponent`, `MatrixComponent`,
`ThumbnailComponent`, `AxisBreak`, `ScatterJitter`, and `UniversalTransition`.
So nothing is unavailable due to tree-shaking. Every restriction you hit comes
from Python-side validation.

### 6. ECharts' `universalTransition` cannot fire in Streamlit

The most-cited ECharts differentiator — morphing marks across *different* series
types on update — does not work today. The frontend calls
`setOption(option, { notMerge: true })` unconditionally, and
`universalTransition` depends on ECharts diffing the previous option model
against the new one. Full replacement discards that model.

This is deliberate. The product spec lists merge control as out of scope for v1:
*"v1 uses deterministic full replacement (`notMerge`); smooth cross-update
transitions can be added later."* The feature **is** registered and the option
key already passes through our JSON pipeline, so this will start working if and
when merge control lands — no other change required.

What *does* work: entry animations on first render, `timeline` autoplay, and any
option-level `animation` config. And because unrelated reruns are skipped
entirely by an identity check on the memoized option, the common "another widget
reran the app" case is animation-free rather than janky.

### 7. `st.graphviz_chart` does not use dagre-d3

The docstring says *"Display a graph using the dagre-d3 library"*
(`lib/streamlit/elements/graphviz_chart.py:53`). It is **d3-graphviz 5.6.0
driving real Graphviz compiled to WebAssembly** (`@hpcc-js/wasm` 2.22.4).
dagre-d3 is not a dependency. This matters for user expectations: the full
Graphviz feature set is available (clusters, gradients, HTML-like labels, all
seven layout engines), which dagre-d3 would not have provided.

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
| Box plot (computed quartiles) | native | native | compose | ECharts wants precomputed five-number summaries |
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
| Tile basemap | native | — | **blocked** | Plotly MapLibre; token needed for Mapbox styles |
| Cartographic projections | native | native | **blocked** | Plotly ~40; Vega-Lite exposes the d3-geo set |
| Animated flow / great-circle lines | compose | compose | **blocked** | |

All map and geo specs are rejected in `st.echarts_chart` because they require
`registerMap`, which we do not expose. This removes several of ECharts'
most-demoed examples (migration maps, geo ripples) from the sales floor.

#### 3D and volumetric

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| 3D scatter, line, surface, mesh | native | — | **blocked** | `echarts-gl` is not bundled |
| Volume, isosurface | native | — | — | Plotly-only |
| Vector fields (cone, streamtube) | native | — | — | Plotly-only |
| 3D globe | — | — | **blocked** | |

**`st.plotly_chart` is the only route to 3D charting in Streamlit today.** (For
3D *geography* — extruded hexagons, terrain, 3D tiles — `st.pydeck_chart` is the
answer; see Part 3.)

#### Composition and misc

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Data table as a plot element | native | compose | — | Plotly `table` trace works inside subplots |
| Image / raster marks | native | native | compose | |
| LaTeX in labels | native | — | compose | ECharts has rich text, not TeX |
| Carpet plot, Smith chart | native | — | — | Plotly-only |
| Arbitrary charts in matrix cells | — | compose | native | ECharts 6 `matrix` coordinate system |
| Custom render callback | — | — | **blocked** | `custom` series needs a JS `renderItem` |

### What only one of them can do

**Only Plotly.** A genuine 3D engine; `carpet` and `contourcarpet`; the Smith
chart; `parcats`; `violin` as a real trace; `indicator` for KPI tiles; a `table`
trace that drops into a subplot grid; MathJax labels; MapLibre tile basemaps;
bundled choropleth geometries; and the domain packs (`figure_factory`,
dash-bio: dendrograms, volcano, Manhattan, clustergram).

**Only Vega-Lite.** Data transforms *inside the spec*; data-driven faceting via
`facet`/`repeat`/`concat` with per-channel `resolve`; declarative cross-filtering
across views; `param` + `bind` generating real HTML widgets; per-mark ARIA; and a
portable, schema-validated JSON spec.

**Only ECharts.** Force-directed `graph` and `tree` layouts; `chord` and
`beeswarm`; a real `calendar` coordinate system; `themeRiver`; `pictorialBar`;
`effectScatter`; and the `matrix` coordinate system, which places any series or
coordinate system into table cells declaratively.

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
- Chart titles are **force-bolded** by wrapping the text in `<b>`.
- Trace-level theming covers only 10 trace types; everything else gets
  layout-level styling only.
- Our modebar defaults (hidden Plotly logo, hidden lasso/box on read-only
  charts) are **silently skipped** if the user passes their own
  `config={"modeBarButtonsToRemove": [...]}`.
- Zoom/pan state survives a rerun only when the figure serializes
  byte-identically, because the spec feeds the element-ID hash. `key=` does not
  pin identity.
- The docstring's claim that "by default, Plotly charts have scroll zoom
  enabled" is inaccurate for cartesian subplots — plotly's default flaglist is
  `'gl3d+geo+map'`.

### `st.altair_chart` / `st.vega_lite_chart`

**Works.** The full Vega-Lite grammar: `layer`, `facet`, `repeat`, `hconcat`,
`vconcat` with per-channel `resolve`; every in-spec transform; `param` + `bind`
generating real HTML widgets; `geoshape` with d3-geo projections. Arbitrarily
large dataframes (correction 1). **URL-based data works** — we configure no
loader, and `{"data": {"url": ...}}` passes through untouched, subject only to
the deployment's CORS/CSP.

**Selections.** `on_select` on any **named** param that has a `select` key,
found recursively through `layer`/`concat`/facet/repeat. Variable and binding
params are excluded by construction. For `point` selections without explicit
`encodings`, we inject all the chart's encoding channels so results resolve to a
PointSelection rather than an opaque `vgsid`. Altair 4.x + selections is
hard-blocked.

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

### `st.echarts_chart`

**Works.** Every core ECharts 6 series and component (correction 5).
**String-template formatters are fully supported** and are the documented
alternative to callbacks: `{"formatter": "{b}: {c}"}`,
`{"formatter": "{value}%"}`, and ECharts' `#{...}` rich-text styles are plain
strings. Dataframes are accepted at `dataset.source` (anything
`dataframe_util.is_dataframe_like` accepts) with `dataset.dimensions`
auto-filled to preserve column order. Accepts a dict, a JSON string, or a
duck-typed pyecharts chart (detected via `dump_options`, without importing
pyecharts). Timeline and responsive `media` variants are validated and themed.

**Blocked, with a specific error each.** GL series and `geo3D`/`globe`/`grid3D`
components; `custom` series; map/geo coordinate systems; `wordCloud` and
`liquidFill`; any JavaScript callback. We reject in Python because ECharts
otherwise renders an empty chart with only a console message (GL) or raises an
internal `TypeError` (geo).

**JS callback detection** runs four ways: a bare-`function`/arrow regex on the
unparsed suffix of a failed JSON parse; the pyecharts `JsCode` `--x_x--`
sentinel; the structural `custom`-series rejection; and a strict final
`json.dumps(..., allow_nan=False)` with no `default=` fallback. The cost is
every function-valued option: `tooltip.formatter`, `axisLabel.formatter`,
`label.formatter`, `renderItem`, `symbolSize`-as-function, and
`itemStyle.color`-as-callback.

**No events.** Zero `.on()` subscriptions. ECharts' own interactions (tooltips,
legend toggling, `dataZoom`, `toolbox`, `brush` drawing) all work inside the
chart; they just never reach Python. The proto reserves fields 4 and 5 for the
follow-up.

**Rerun semantics** (better than users will assume):

| Event | Behavior |
|---|---|
| Unrelated rerun, identical spec | `setOption` skipped entirely — `dataZoom`, legend, toolbox, and timeline state all survive |
| Spec change | `setOption(notMerge: true)` — instance kept, but all interaction state resets |
| Light/dark toggle | `setTheme` in place; no dispose, no animation replay |
| `renderer` change | Dispose + re-init (renderer is fixed at `init`) |
| Resize / fullscreen | `resize()` only |

**Defaults we inject** regardless of `theme`: `aria.enabled: true` and
`series.cursor: "default"`. Under `theme="streamlit"` we also supply a tighter
cartesian `grid` that omits insets on whichever side carries a title, legend, or
bottom-anchored `dataZoom`/`visualMap`/`timeline`.

### The four differentiators, re-scored for Streamlit

#### Large data

| | Practical ceiling in Streamlit | Why |
|---|---|---|
| Vega-Lite | Serialization is solved; **rendering** is the limit | Arrow transport removes the 5k cap, but the SVG renderer creates a DOM node per mark. Switch to canvas via `usermeta` for dense scatters; pre-aggregate for heavy transforms since there is no VegaFusion |
| Plotly | ~1M points with WebGL, but **4–8 WebGL figures per page** | `render_mode="webgl"` auto-engages above 1,000 rows. Browsers cap WebGL contexts at 8–16 per document; our own docstring warns about this |
| ECharts | Highest raw ceiling — `large`, `progressive`, `sampling: "lttb"`, `dataZoom` all work | But the **wire cost is the worst of the three** (JSON records, no Arrow), and `appendData` streaming is unreachable without an imperative API |

The WebGL context cap deserves emphasis: it is the constraint most likely to
bite a real Streamlit dashboard, which routinely puts many charts on one page.
It applies to `st.pydeck_chart` too — our docstring there states pydeck uses
**two contexts per chart** and recommends no more than eight on a page. Core
(non-GL) ECharts uses one ordinary 2D canvas per chart and has no such ceiling.

#### Animation

Re-scored, this inverts the upstream ranking:

- **Plotly is currently the best animation story in Streamlit**, since `frames`
  reach `Plotly.react`. Upstream caveats still apply — Plotly's own docs state
  smooth inter-frame transitions are *"today only possible for `scatter` and
  `bar`"*, everything else needs a full redraw, and axis ranges must be fixed
  manually or scales jump.
- **ECharts loses its headline feature** to `notMerge: true` (correction 6).
- **Vega-Lite has no animation** upstream or here (vega-lite#4060, open since
  2018).

#### Chart controls

ECharts wins decisively and it survives the Streamlit scoping intact, because
the toolbox is pure option config. `toolbox.magicType` — letting the end user
flip between line, bar, and stacked in-chart — has no equivalent in either other
command, and neither does `visualMap`, a color legend that doubles as a filter.

The caveat is a product one: ECharts' chrome overlaps Streamlit's own (download,
fullscreen, theme menu), and none of it reports back to Python. A user who
brushes a region gets a visual result and no `st.session_state` change — which
will read as a bug until selections land.

Vega-Lite's `param` + `bind` is the only declarative widget generator of the
three, and it works fully.

#### Combined and composite charts

- **Vega-Lite** for data-driven composition: `facet`/`repeat` generate panels
  from a field, and `resolve` controls scale sharing. Nothing else here does this.
- **Plotly** for mixed-type figures: `make_subplots(specs=...)` puts cartesian,
  polar, 3D, geo, and domain traces in one figure; `secondary_y`; `px` faceting.
- **ECharts** for spatial dashboard mashups: multiple series in one `grid` is the
  default, extra axes give dual axes with no ceremony, multiple `grid`s plus
  `axisPointer.link` tie panels together, and the v6 `matrix` coordinate system
  places whole coordinate systems into table cells. No faceting.

## Part 2 — The convenience layer

### Simple charts: `st.line_chart`, `st.bar_chart`, `st.area_chart`, `st.scatter_chart`

These are Altair charts under the hood, so everything in the Vega section
applies — including the Arrow transport and the SVG renderer. What differs is
the API surface.

**Shared parameters:** `data, x, y, x_label, y_label, color, width, height`.
Per-command additions: `stack` (bar, area), `horizontal` and `sort` (bar only),
`size` (scatter only).

**Data shapes.** Everything `convert_anything_to_pandas_df` accepts, which is a
long list: pandas, Polars, PyArrow, NumPy, xarray, Dask, Modin, PySpark,
Snowpark, Snowpandas, DuckDB relations, DB-API cursors, dataclasses,
namedtuples, pydantic models, generators, plain lists/dicts/sets. Wide format is
reshaped automatically: the index is promoted to a column when `y` is given
without `x`, and multiple `y` columns are melted into internal columns named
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
infers as `"nominal"` and renders as a category axis. Date detection inspects
only the *first* value of a column, so a mixed column can be misclassified with
no diagnostic. Columns not referenced by any parameter are dropped without
notice. A color column whose first value looks like a color silently suppresses
the legend. Ordered categoricals lose their category order (issue #7776).

**Documentation bug.** All four docstrings tell users to configure
`theme.chartCategoryColors`, which is not a real option — the correct name is
`theme.chartCategoricalColors`. Seven occurrences in `vega_charts.py`;
`st.plotly_chart`, `st.echarts_chart`, and `st.altair_chart` all use the correct
name.

### `st.map`

A convenience wrapper that generates **one hardcoded deck.gl
`ScatterplotLayer`**. Parameters: `data, latitude, longitude, color, size, zoom,
width, height`.

**What you get.** Circles on a Carto basemap that follows the Streamlit
light/dark theme (Positron / Dark Matter), with a shared Streamlit Carto key
injected automatically — **no Mapbox token needed**. Pan/zoom is interactive via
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

- **Named colors are not supported**, unlike the simple charts. `color="red"`
  raises `StreamlitInvalidColorError`. This asymmetry is surprising given the
  two commands sit side by side in the docs.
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

**Layers available.** deck.gl 9.3.10, with four layer packages plus Carto
registered into the JSON converter, so the following all work:

- **Core:** `ScatterplotLayer`, `ArcLayer`, `LineLayer`, `PathLayer`,
  `PolygonLayer`, `SolidPolygonLayer`, `GeoJsonLayer`, `IconLayer`, `TextLayer`,
  `ColumnLayer`, `GridCellLayer`, `BitmapLayer`, `PointCloudLayer`
- **Aggregation:** `HexagonLayer`, `GridLayer`, `HeatmapLayer`,
  `ScreenGridLayer`, `ContourLayer`
- **Geo:** `TileLayer`, `MVTLayer`, `H3HexagonLayer`, `H3ClusterLayer`,
  `TerrainLayer`, `Tile3DLayer`, `TripsLayer`, `S2Layer`, `QuadkeyLayer`,
  `GeohashLayer`, `GreatCircleLayer`
- **Mesh:** `SimpleMeshLayer`, `ScenegraphLayer`
- **Carto:** the seven `CARTO_LAYERS` tile layers

**Not available.** `@deck.gl/extensions` and `@deck.gl/widgets` are both
declared in `package.json` but **never imported**, so `DataFilterExtension`,
`BrushingExtension`, `PathStyleExtension`, `TerrainExtension`, and the rest are
unregistered and unusable. Custom layer classes are impossible — only classes in
the converter configuration can be instantiated, plus three color functions
(`colorBins`, `colorCategories`, `colorContinuous`) and deck.gl's `@@=`
accessor-expression syntax. Only `CSVLoader` and `GLTFLoader` are registered, so
`Tile3DLayer` and `TerrainLayer` have their classes but not their loaders.

**Selections.** `on_select` with `selection_mode` of `"single-object"` or
`"multi-object"`. A list or set is rejected outright. Two footguns:

- **`pickable` is all-or-nothing.** We auto-set `pickable = true` on every layer
  *only if no layer declares it*. The moment any layer sets `pickable`, we stop
  injecting it everywhere — so a spec with one `pickable=True` layer and one
  that forgot it leaves the second silently unselectable.
- **Only 20 layer types get selection highlighting.** All aggregation layers
  (`HexagonLayer`, `GridLayer`, `HeatmapLayer`, `ScreenGridLayer`,
  `ContourLayer`), `TileLayer`, `TerrainLayer`, `Tile3DLayer`, `BitmapLayer`,
  `GreatCircleLayer`, and every Carto tile layer register clicks but show **no
  visual feedback**.

A layer `id` is documented as required for stateful selections but is **not
enforced**; without it we fall back to deck.gl's auto-generated id and disable
orphan-selection cleanup.

**Other behaviors.** `views` is **silently deleted** from every spec, so
multi-view layouts (`OrthographicView`, `FirstPersonView`, split views) are
dropped with no warning. `controller` is hardcoded on. Under pandas ≥ 3 we
rewrite DataFrames to `list[dict]` **in place on the user's Deck object** — a
documented mutation side effect. `pydeck.Deck(width=...)` is ignored. Basemap
follows the Streamlit theme **only if** the spec omits `map_style`, and pydeck's
own default is non-empty, so users must pass `map_style=None` explicitly. There
is no `config.toml` option for the Mapbox token — only the `MAPBOX_API_KEY`
environment variable, `pydeck.Deck(api_keys=...)`, or a host-level config.

## Part 4 — The legacy escape hatch: `st.pyplot`

**Treat this as legacy and discourage it for new charts.** It is the only
command that does not produce a live, themed, interactive chart, and the gap is
not cosmetic — it is slower on the server by two orders of magnitude, invisible
to assistive technology, and wrong-colored on a dark theme. It stays supported
because displaying a figure the user already has is a real and common need.

**A raster PNG at `dpi=200` with `bbox_inches="tight"`**, served from the media
endpoint and rendered in a plain `<img>`. Signature: `fig` (required),
`clear_figure`, `width`. There is **no `height`**, no `key`, and no caption or
`alt` parameter.

### Why it is discouraged

**1. It is the only command that renders on the server, and it is ~100× more
expensive.** Every other command serializes a spec and lets the browser draw.
`st.pyplot` rasterizes in the Python process on every rerun, then re-opens the
PNG with PIL to downsample it. Median Python-side payload-build time and
resulting payload, from `work-tmp/chart_serialization_bench.py`:

| Command | 1k rows | 10k rows | 100k rows | Payload @ 10k |
|---|---|---|---|---|
| `st.plotly_chart` | **0.4 ms** | 0.5 ms | 2.3 ms | 142 KB |
| `st.echarts_chart` | 0.8 ms | 8.2 ms | 85.5 ms | 331 KB |
| `st.altair_chart` | 3.2 ms | 2.5 ms | 2.9 ms | 157 KB |
| `st.pyplot` | **45.0 ms** | 49.4 ms | 64.8 ms | 57 KB |

Read this carefully, because the shape matters more than the headline. The cost
is a **fixed floor you always pay**, not a function of data size — rasterizing a
1,280×960 canvas costs the same whether it holds 1,000 points or 100,000. So
`st.pyplot` is at its *worst* relative to the alternatives in the common case
(small to medium data), where it is ~14× slower than Altair and ~100× slower
than Plotly. And because that cost is server CPU inside the script run, it
scales with **concurrent users**, not with data — a page of ten pyplot charts
spends ~0.5 s of server CPU per rerun per user.

Two honest counterpoints: pyplot's payload is the smallest and flattest of the
four (~60 KB regardless of row count), and it is the only one whose cost does
not grow with data — at 100k rows it beats `st.echarts_chart`, whose JSON-record
transport costs 85 ms. If a chart is genuinely enormous and static, pyplot is
not the worst choice. That is a narrow window.

**2. It is invisible to screen readers, with no author fix.** The image renders
as `<img alt="0">` — the alt text is the element's array index
(`ImageList.tsx:108,229`), and `st.pyplot` hardcodes `caption=None` with no
parameter to override it. Compare: Vega-Lite exposes per-mark ARIA, ECharts
auto-generates a chart description (we force `aria.enabled: true`), and mermaid
extracts `accTitle`/`accDescr`. This is the sharpest accessibility regression in
the chart family.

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
recommend a Vega-based chart.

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

The shipped skill already leans this way — *"Prefer Vega-based charts over
`st.pyplot` and Plotly"* — but the docstring and docs are currently neutral.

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

**Default to `st.mermaid_chart`.** The comparison below is lopsided: mermaid is
themed and dark-mode aware, roughly 9× lighter to load, reports real errors, and
has a maintained product spec, while graphviz has no theming, no error surface,
a 576 KB WASM chunk, and a docstring that names the wrong library. Reach for
`st.graphviz_chart` only when the diagram genuinely needs a Graphviz layout
engine (`neato`, `fdp`, `circo`, `twopi`, `osage`, `patchwork`) or real cluster
support — those are its one durable advantage, since mermaid's layouts are
per-diagram-type and not swappable.

| | `st.graphviz_chart` | `st.mermaid_chart` |
|---|---|---|
| Input | `graphviz.Graph`/`Digraph`/`Source`, or a raw DOT string | a mermaid source string |
| Renderer | d3-graphviz 5.6.0 + Graphviz WASM | mermaid 11.17.2 |
| Diagram types | Whatever DOT expresses, laid out by 7 engines | ~30 named types |
| Theming | **font family and size only** | ~175 lines of theme mapping |
| Dark mode | **broken for unstyled graphs** | follows automatically |
| Invalid input | console error, empty div | styled in-app error with `role="alert"` |
| Bundle | 576 KB gzipped chunk | ~61 KB gzipped for a flowchart |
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
- Parameters are `body` and `width` only — no `height`, no `key`, no
  `on_select`, all explicitly out of scope in the spec.
- **Every diagram type in mermaid 11.17.2 is present**, including flowchart,
  sequence, class, state, ER, gantt, pie, journey, gitgraph, mindmap, timeline,
  quadrant, sankey, xychart, block, packet, architecture, treemap, radar, plus
  kanban, requirement, venn, and the grammar diagrams. **Two documented
  exclusions:** C4 renders incorrectly because it needs `foreignObject` HTML
  labels that our strict config disables, and ZenUML is not bundled.
- **Security is layered:** `securityLevel: "strict"`, `htmlLabels: false`, an
  *extended* locked-key list that blocks `%%{init}%%` from re-enabling
  `htmlLabels` or injecting `themeCSS`, and display inside a **blob-URL `<img>`**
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

### Events and selections: four of twelve

| Supports events | Display-only |
|---|---|
| `st.plotly_chart` (`points`/`box`/`lasso`) | the four simple charts |
| `st.altair_chart` (named params) | `st.map` |
| `st.vega_lite_chart` (named params) | `st.echarts_chart` (follow-up committed) |
| `st.pydeck_chart` (`single-object`/`multi-object`) | `st.pyplot` |
| | `st.graphviz_chart` |
| | `st.mermaid_chart` |

Note the three event-capable commands each use a **different mental model** for
enabling selection: Plotly takes a `selection_mode` enum, Vega-Lite requires you
to *define named params in the spec*, and pydeck takes a single-value
`selection_mode` string. ECharts will add a fourth — enabling selection in the
spec via `selectedMode`/`brush`. This inconsistency is worth calling out
explicitly in docs rather than hoping users infer it.

### Theming: two commands are broken in dark mode, and only one is fixable

| Theming quality | Commands |
|---|---|
| Full, automatic | simple charts, `st.altair_chart`, `st.vega_lite_chart`, `st.echarts_chart`, `st.mermaid_chart` |
| Full with caveats | `st.plotly_chart` (global template leak, forced bold titles, 10 trace types themed) |
| Partial | `st.map` and `st.pydeck_chart` (basemap follows theme; layer colors are the user's) |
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

### Accessibility: one clear outlier

| Accessibility affordance | Commands |
|---|---|
| Per-mark ARIA + `description` encoding | `st.altair_chart`, `st.vega_lite_chart`, simple charts (SVG renderer, so marks are real DOM nodes) |
| Auto-generated chart description | `st.echarts_chart` (`aria.enabled: true` is forced on regardless of `theme`) |
| Extracted `accTitle` / `accDescr`, typed alt text per diagram | `st.mermaid_chart` |
| Varies by trace, not a headline feature | `st.plotly_chart` |
| Canvas with no text alternative | `st.map`, `st.pydeck_chart` |
| **`<img alt="0">`, no author override** | `st.pyplot` |

`st.pyplot` is the outlier: the alt text is the element's array index
(`ImageList.tsx:108,229`) and there is no `caption` or `alt` parameter, so an
author who wants to describe the figure has no way to do it. Adding a caption
parameter would be a cheap fix and is the most defensible single argument for
deprioritizing the command.

### Server vs. browser render cost

`st.pyplot` is the only command that rasterizes in the Python process; the other
eleven serialize a spec or a string and let the browser draw. That makes its
per-rerun cost server CPU rather than client CPU, which is the scarce resource in
a multi-user deployment. See the measured table in
[Part 4](#part-4--the-legacy-escape-hatch-stpyplot): ~45 ms versus 0.4 ms for
`st.plotly_chart` at 1,000 rows.

The same benchmark surfaced a second finding: `st.echarts_chart` is the *most*
expensive command at 100k rows (85 ms) because of its JSON-record transport,
which reinforces the Arrow follow-up below.

### Data transport: only Vega uses Arrow

`st.altair_chart`, `st.vega_lite_chart`, and the four simple charts ship
columnar Arrow IPC on dedicated proto fields. Everything else inlines data as
JSON in a single string field: Plotly (mitigated by plotly.py ≥6 base64 typed
arrays), ECharts (verbose records, one key per row per column), and both deck.gl
commands. For the same dataframe, `st.echarts_chart` and `st.pydeck_chart` are
materially heavier on the wire than `st.altair_chart`.

## Positioning for docs and skills

### The one-paragraph version

> Streamlit's chart commands fall into a few groups. For a quick chart from a
> dataframe, reach for **`st.line_chart`**, **`st.bar_chart`**,
> **`st.area_chart`**, or **`st.scatter_chart`** — they are themed and sized for
> you. When you need more control, graduate to one of the three general-purpose
> integrations: **`st.altair_chart`** for statistical and exploratory work
> (aggregation, small multiples, linked selections), **`st.plotly_chart`** for
> scientific and 3D charts and tile-based maps, and **`st.echarts_chart`** for
> relationship and hierarchy diagrams, business chart types, and dashboards that
> want built-in zoom sliders and toolbars. For geospatial data use **`st.map`**
> for quick point maps and **`st.pydeck_chart`** for everything else. For
> hand-authored diagrams — flowcharts, sequence diagrams, ER models — use
> **`st.mermaid_chart`**. **`st.pyplot`** renders a matplotlib figure as a static
> image; prefer one of the charting commands above for new work, since a pyplot
> chart is not interactive, does not follow your app's theme, and is rendered on
> the server.

### Decision table

| If you need… | Use | Because |
|---|---|---|
| A quick chart from a dataframe | `st.line_chart` / `st.bar_chart` / `st.area_chart` / `st.scatter_chart` | Themed, sized, and Arrow-backed with no spec to write |
| Aggregation, binning, regression, or density | `st.altair_chart` | These are in-spec transforms; the other two want you to precompute |
| Small multiples / faceting | `st.altair_chart` | `facet` and `repeat` generate panels from a data field |
| Linked brushing across several views | `st.altair_chart` | One spec, no host code; `on_select` returns the selection |
| A chart title, custom tooltip, dual axis, or log scale | `st.altair_chart` | None of these are exposed on the simple charts |
| 3D surfaces, meshes, or volumetrics | `st.plotly_chart` | The only 3D *charting* route in Streamlit |
| Violin, ECDF, marginal, or ternary plots | `st.plotly_chart` | First-class traces |
| Network graph, tree, sankey, or chord | `st.echarts_chart` | Native series with the layout included |
| Gauge, calendar heatmap, or candlestick | `st.echarts_chart` | First-class series; the others compose or lack them |
| A zoom slider, in-chart toolbar, or filtering color legend | `st.echarts_chart` | `dataZoom`, `toolbox`, `visualMap` are option config |
| Many dense charts on one page | `st.echarts_chart` | One 2D canvas per chart; no WebGL context ceiling |
| Points on a map, fast | `st.map` | One call; Carto basemap follows your theme, no token needed |
| Polygons, arcs, heatmaps, 3D geography, tooltips, or map selections | `st.pydeck_chart` | `st.map` is a single `ScatterplotLayer` with no tooltip |
| A street/tile basemap under a *chart* | `st.plotly_chart` | MapLibre traces; ECharts geo is not supported |
| A flowchart, sequence diagram, ER model, or Gantt chart | `st.mermaid_chart` | Themed, dark-mode aware, ~9× lighter than graphviz, real error messages |
| A Graphviz layout engine (`neato`/`fdp`/`circo`/`twopi`) or clusters | `st.graphviz_chart` | Its one durable advantage; set colors yourself or it will be unreadable on a dark theme |
| Selections / click events today | `st.plotly_chart`, `st.altair_chart`, or `st.pydeck_chart` | The other commands are display-only |
| To display a matplotlib or seaborn figure you **already have** | `st.pyplot` | The only route; accepts any object with `savefig`. Theme it yourself and expect no interactivity |
| A *new* chart, when the data is in a dataframe | anything **but** `st.pyplot` | pyplot is legacy: server-rendered, unthemed, non-interactive, and inaccessible |

### Graduation paths — say these explicitly

- `st.line_chart` / `st.bar_chart` / `st.area_chart` / `st.scatter_chart` →
  **`st.altair_chart`**. Same engine, full grammar. Trigger words: title,
  tooltip, dual axis, log scale, facet, layer, aggregate, selection.
- `st.map` → **`st.pydeck_chart`**. Same engine, full layer catalog. Trigger
  words: polygon, arc, heatmap, hexagon, 3D, tooltip, multiple layers,
  selection, basemap.
- `st.pyplot` → **`st.plotly_chart`** if the user wants the *same figure* to be
  interactive (`mpl_to_plotly`), or `st.altair_chart` if they are willing to
  rewrite.

### Anti-patterns — what not to say

1. **Do not position ECharts as the statistical or scientific option.** Steering
   a histogram or box plot to `st.echarts_chart` means telling the user to
   precompute bins and quartiles. Violin, KDE, regression, and LOESS are absent.
2. **Do not claim `st.echarts_chart` is the animation option** while `notMerge`
   stands. Entry animations and `timeline` work; morphing does not.
3. **Do not repeat the Altair 5,000-row limit** as a Streamlit constraint.
4. **Do not describe `st.echarts_chart` as a general ECharts wrapper.** Maps,
   3D, `custom` series, and every JS callback are rejected. Point users at
   string-template formatters up front, because a large share of gallery
   examples use `formatter` functions and will not port.
5. **Do not present `st.pyplot` as a peer of the other chart commands.** Treat
   it as legacy. It is the correct answer only for displaying a figure the user
   already has; it should not appear in "how do I chart this dataframe?"
   guidance, examples, or tutorials, and it should never be the first suggestion
   for a new chart. When it is mentioned, say why: no interactivity, no theming,
   server-rendered, no text alternative.
6. **Do not recommend `st.graphviz_chart` for diagrams by default** — prefer
   `st.mermaid_chart`, which is themed, dark-mode aware, an order of magnitude
   lighter, and shows real error messages. Reserve graphviz for cases needing
   its layout engines or cluster support.
7. **Do not present the general-purpose three as ranked.** The overlap is the 2D
   statistical core; the long tails serve different users. (This is a
   *within-category* statement — it does not extend to pyplot or graphviz, both
   of which do carry a preference.)

### Guidance that changes when the planned follow-ups land

**When ECharts `on_select` ships** (per
`specs/2026-07-06-echarts-chart/product-spec.md`: `selectedMode` →
`selectchanged`, `brush` → `brushEnd`, no `selection_mode` parameter):

- Delete the "selections today" row and anti-pattern 2's interactivity half.
- ECharts becomes the strongest option for **click-through on hierarchy and
  relationship charts** — selecting a sankey link or graph node is something no
  other command can do.
- Document that ECharts selection is enabled **in the spec**, not by a Streamlit
  parameter. That will now be the fourth distinct selection-enabling model
  across four commands, so the docs should compare them in one place.
- The interaction-state reset under `notMerge` becomes user-visible; the spec
  already designs private persistence for this.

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

1. **Two documentation bugs, both confirmed and both trivial.**
   - The four simple-chart docstrings reference a nonexistent config option
     `theme.chartCategoryColors`; the real name is
     `theme.chartCategoricalColors` (7 occurrences in `vega_charts.py`).
   - `st.graphviz_chart`'s docstring claims dagre-d3; it is d3-graphviz +
     Graphviz WASM (`graphviz_chart.py:53`).
2. **Reposition `st.pyplot` as legacy in the docs, docstring, and skill.** The
   product stance is settled; the written guidance is not. Concretely: soften the
   docstring's framing to "display an existing figure", add the
   no-interactivity / server-rendered caveats, state the theming limitation as
   **permanent** rather than pending, remove it from dataframe-charting
   examples, and add a "prefer a Vega-based chart" pointer. Scope the
   discouragement to new dataframe charts so the matplotlib-only ecosystem is
   not stranded. The skill already leans this way and can be the model.
3. **An `alt` parameter for `st.pyplot`.** Today the image is `<img alt="0">`
   with no author override, so an author who wants to describe the figure
   cannot. This is the one `st.pyplot` gap that *is* worth closing: it is cheap,
   it is the only accessibility regression in the chart family, and unlike
   theming it does not fight the architecture — alt text is semantic data the
   backend legitimately owns and passes to the frontend. Doing it does not
   contradict the legacy stance; a legacy command should still be accessible.
4. **Dark-mode theming for `st.graphviz_chart`.** The frontend holds both the
   DOT and the active theme, so it could inject `bgcolor`/`fontcolor`/`color`
   defaults before `renderDot`, the way we inject `grid` and `aria` defaults into
   ECharts options. Users cannot work around it themselves because backend code
   cannot read theme options, which makes this a bug rather than a limitation.

   **Explicitly not on this list: theming for `st.pyplot`.** It is structurally
   unfixable — see [Part 4](#part-4--the-legacy-escape-hatch-stpyplot). The most
   we should do is publish a user-side matplotlib style-sheet recipe and state
   the limitation plainly in the docstring.
5. **Arrow transport for `st.echarts_chart`.** `dataset.source` currently ships
   verbose JSON records, which makes it the most expensive command at 100k rows
   (85 ms, measured). The Vega integration's Arrow path is a proven pattern in
   the same codebase.
6. **Merge control / `universalTransition`.** Low-cost, high-visibility: the
   feature is already registered in the bundle and the option key already passes
   through. Only `notMerge` stands in the way.
7. **`st.map` inconsistencies.** Named colors rejected while the simple charts
   accept them; a `latitude`/`longitude` typo silently falls back to default
   column names; a `size` typo passes through verbatim while `color` raises.
8. **Register `@deck.gl/extensions`**, or drop it from `package.json`. It is
   installed and shipped-adjacent but unreachable, which is the worst of both.
9. **Document the Vega canvas-renderer escape hatch.** Undocumented today and
   the single best fix for dense Altair scatters.
10. **`st.pyplot` HiDPI trap.** `width=<int>` downsamples the raster to exactly
    that many pixels, forfeiting the dpi=200 sharpness. At minimum a docstring
    note.
11. **`pio.templates.default` leakage.** A figure built after `import streamlit`
    and rendered outside Streamlit paints sentinel colors.
12. **Plotly `scroll_zoom` docstring** is wrong for cartesian subplots.
13. **`st.pydeck_chart` input validation** — a dict raises a bare
    `AttributeError`; `views` is silently dropped; the `pickable` all-or-nothing
    rule is an easy silent failure.
14. **Bundle topojson for offline Plotly geo**, or document the CDN dependency
    for air-gapped deployments.
15. **`st.graphviz_chart` web worker.** Layout currently blocks the main thread
    and logs a console warning on every render because no matching script tag
    exists.
16. **`st.mermaid_chart` telemetry gap.** The spec claims markdown-based mermaid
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
`specs/2026-05-02-mermaid-chart/product-spec.md`
