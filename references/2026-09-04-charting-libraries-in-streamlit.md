# Charting in Streamlit: Plotly vs. Altair/Vega-Lite vs. ECharts

A comparison of the three charting stacks Streamlit exposes as first-party
commands, scoped deliberately to **what is actually reachable through our Python
API** rather than what the upstream libraries can do standalone. The two differ
more than any of the upstream documentation suggests, in both directions: our
Vega integration is *better* at large data than Altair is by default, and our
ECharts integration cannot reach ECharts' headline animation feature at all.

The second half proposes **positioning copy** for `docs/` and the
`developing-with-streamlit` skill, so we can answer "which chart command should
I use?" consistently.

## Bottom line

Scoped to Streamlit, the three commands divide up cleanly and are **not
substitutes**:

| Command | The job it wins | The reason |
|---|---|---|
| `st.altair_chart` / `st.vega_lite_chart` / simple charts | Statistical exploration, small multiples, linked multi-view analysis | Transforms, faceting, and cross-filtering are language features, and our Arrow transport removes Altair's usual data-size ceiling |
| `st.plotly_chart` | 3D, scientific, and tile-map charts; fastest path from a dataframe | We ship the **full** plotly.js, so every trace type works — including the 3D suite nothing else here has |
| `st.echarts_chart` | Relationship, hierarchy, and flow diagrams; dashboard chrome; dense canvas rendering | Native force-directed graphs, trees, chord, sankey, gauges, plus `dataZoom`/`toolbox`/`visualMap` without host code |

The single most important product finding: **`st.echarts_chart` is display-only
today and cannot animate across updates**, so the two capabilities most often
cited as ECharts' differentiators (interactivity and `universalTransition`
morphing) are the two that v1 does not deliver. Selections are a planned
follow-up per the product spec; merge control is not yet scheduled. Positioning
should therefore lead with **chart-type coverage** (which is real and large),
not with interactivity or animation.

## Methodology / evidence base

This reconciles **four independent library comparisons** (Opus 5, Grok, Grok
4.6, GPT) against a direct audit of the Streamlit codebase. The four agreed on
the upstream library facts and **all four were wrong about Streamlit** in the
same places, because they reasoned from upstream docs (see
[Corrections](#corrections-five-things-that-are-true-upstream-but-not-in-streamlit)).

- **Upstream capability** was taken from each project's type registry rather
  than its gallery, because the galleries are curated and inconsistent:
  plotly.js `plot-schema.json` (47 trace types), ECharts 6
  `src/export/charts.ts` (23 core series), and the Vega-Lite mark/transform
  reference plus all 202 titled gallery examples.
- **Streamlit behavior** was audited end to end across
  `lib/streamlit/elements/{plotly_chart,vega_charts,echarts_chart}.py`, the
  corresponding frontend components, and the protobuf definitions. Several
  claims were verified empirically (a 50k-row Altair chart, `to_json` output for
  NumPy-backed figures).
- **Bundle sizes** were measured with `gzip -9` against `dist/*.min.js` in
  `frontend/node_modules`, not quoted from third-party posts.

**Versions as audited** (branch `feature/echarts-chart-v1`, Sep 2026):
plotly.js 3.7 / plotly.py `>=4.0.0`, vega 6.4 + vega-lite 6.4.3 + vega-embed 7.1
/ altair `>=5.0.0,<7`, echarts 6.1.0.

**Caveats.** `st.echarts_chart` is unreleased and described from branch state.
Performance ceilings below are orders of magnitude synthesized from each
project's own performance guidance, not lab benchmarks on Streamlit's transport.
The `compose` vs. "not available" boundary in the coverage matrix is a judgment
call.

## Corrections: five things that are true upstream but not in Streamlit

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
`carpet`, `scattersmith`, and `parcats`. It is lazily code-split behind
`React.lazy`, so apps without a Plotly chart never download it.

Two adjacent gotchas that *are* real:

- **Geo traces fetch topojson from `cdn.plot.ly/un/` at runtime.** We never
  override `topojsonURL` and do not bundle `plotly-geo-assets.js`, so
  `scattergeo` / `choropleth` break in air-gapped deployments.
- **Mapbox-family traces need a user-supplied access token**; we set none.

### 5. ECharts' `universalTransition` cannot fire in Streamlit

The most-cited ECharts differentiator — morphing marks across *different* series
types on update — does not work today. The frontend calls
`setOption(option, { notMerge: true })` unconditionally, and
`universalTransition` depends on ECharts diffing the previous option model
against the new one. Full replacement discards that model.

This is deliberate. The product spec lists merge control as out of scope for v1:
*"v1 uses deterministic full replacement (`notMerge`); smooth cross-update
transitions can be added later."* The `UniversalTransition` feature **is**
registered by the full bundle and the option key passes through our JSON
pipeline untouched, so this will start working if and when merge control lands —
no other change required.

What *does* work: entry animations on first render, `timeline` autoplay, and any
option-level `animation` config. And because unrelated reruns are skipped
entirely by an identity check on the memoized option, the common "another widget
reran the app" case is animation-free rather than janky.

## What the three integrations actually are

| | `st.plotly_chart` | `st.altair_chart` / `st.vega_lite_chart` | `st.echarts_chart` |
|---|---|---|---|
| Bundle shipped | **Full** plotly.js 3.7 (1,429 KB gz) | vega 6.4 + vega-lite 6.4.3 + vega-embed (272 KB gz total) | **Full** echarts 6.1 (359 KB gz) |
| Code-split | Yes (`React.lazy`) | No | Yes (`React.lazy`) |
| Renderer | SVG + WebGL layers | **SVG** (canvas via `usermeta`) | Canvas (default) or SVG, via `renderer=` |
| Data transport | Inlined in one JSON spec string | **Arrow IPC on separate proto fields** | Inlined as JSON records in the spec string |
| Typed-array path | Yes — plotly.py ≥6 `bdata`/`dtype` base64 passes through end to end | Arrow is columnar by construction | None; JSON objects, one key per row per column |
| Python authoring | Best: `plotly.express` one-liners | Excellent: Altair grammar | Option dict, JSON string, or duck-typed pyecharts |
| Events to Python | `on_select`: points, box, lasso | `on_select` on named params | **None yet** (planned follow-up) |
| JS callbacks | N/A (figure is data) | N/A (spec is data) | **Rejected** — string templates only |
| Theming | Global `pio.templates.default` + frontend color substitution | Frontend Vega config | Frontend ECharts theme object |

On wire cost: for the same dataframe, `st.echarts_chart` is materially heavier
than `st.altair_chart`, because ECharts gets verbose JSON records while Vega
gets columnar Arrow. Worth stating in guidance for large `dataset.source`
payloads.

## Chart type availability *in Streamlit*

`native` = first-class type; `compose` = buildable from primitives;
`blocked` = rejected by our Python API with an error; `—` = not available.

### Core and business charts

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Line, bar, area, scatter, pie, heatmap, box plot | native | native | native | All three are strong; prefer simple charts (`st.line_chart` etc.) for the trivial cases |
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
| Word cloud, liquid fill | — | — | **blocked** | `echarts-wordcloud` / `echarts-liquidfill` not bundled |

### Statistical charts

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

### Hierarchy, flow, and relationship charts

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

### Geospatial

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Point / bubble maps | native | native | **blocked** | |
| Choropleth (bundled geometries) | native | compose | **blocked** | Plotly fetches topojson from a CDN; Vega-Lite needs your TopoJSON |
| Tile basemap | native | — | **blocked** | Plotly MapLibre; needs a token for Mapbox styles |
| Cartographic projections | native | native | **blocked** | Plotly ~40; Vega-Lite exposes the d3-geo set |
| Animated flow / great-circle lines | compose | compose | **blocked** | |

All map and geo specs are rejected in `st.echarts_chart` because they require
`registerMap`, which we do not expose. Note this removes several of ECharts'
most-demoed examples (migration maps, geo ripples) from the sales floor.

### 3D and volumetric

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| 3D scatter, line, surface, mesh | native | — | **blocked** | `echarts-gl` is not bundled |
| Volume, isosurface | native | — | — | Plotly-only |
| Vector fields (cone, streamtube) | native | — | — | Plotly-only |
| 3D globe | — | — | **blocked** | |

**`st.plotly_chart` is the only route to 3D in a Streamlit app today.** If the
ECharts GL extension ships, this changes for spectacle 3D (globes, 3D bars,
surfaces) but not for scientific volumetrics, which ECharts-GL does not cover.

### Composition and misc

| Chart | Plotly | Vega-Lite | ECharts | Notes |
|---|---|---|---|---|
| Data table as a plot element | native | compose | — | Plotly `table` trace works inside subplots |
| Image / raster marks | native | native | compose | |
| LaTeX in labels | native | — | compose | ECharts has rich text, not TeX |
| Carpet plot, Smith chart | native | — | — | Plotly-only |
| Arbitrary charts in matrix cells | — | compose | native | ECharts 6 `matrix` coordinate system |
| Custom render callback | — | — | **blocked** | `custom` series needs a JS `renderItem` |

## Per-command capability reference

### `st.plotly_chart`

**Works.** Every trace type including the 3D suite. `plotly.figure_factory`
figures (they are plain `go.Figure`). matplotlib figures via `mpl_to_plotly`.
Dicts, lists of traces, and bare trace objects. Animation: `frames` are
serialized by `plotly.io.to_json` and passed through to `Plotly.react`, so
`px.scatter(animation_frame=...)` play buttons and sliders work. WebGL traces.
plotly.py ≥6 base64 typed arrays.

**Selections.** `on_select` with `"points"`, `"box"`, `"lasso"`. There is no
trace-type validation anywhere, so the restrictions are emergent: we subscribe
to `plotly_selected`, which plotly.js only emits for subplot types that support
box/lasso. **3D, map, and polar traces silently return empty selections.**
Treemap and sunburst are special-cased through `plotly_click`.

**Gotchas worth documenting.**

- `theme="streamlit"` is installed as a **process-wide**
  `pio.templates.default` at import time. A figure built after `import
  streamlit` and then rendered outside Streamlit (`fig.write_image()`,
  `fig.show()`) paints literal sentinel colors (`#000001`…) unless the user
  passes `template=`.
- Chart titles are **force-bolded** by wrapping the text in `<b>`.
- Trace-level theming covers only 10 trace types; everything else gets
  layout-level styling only.
- Our modebar defaults (hidden Plotly logo, hidden lasso/box on read-only
  charts) are **silently skipped** if the user passes their own
  `config={"modeBarButtonsToRemove": [...]}`.
- Zoom/pan state survives a rerun only when the figure serializes
  byte-identically, because the spec feeds the element-ID hash. `key=` does not
  pin identity (`key_as_main_identity=False`).
- The docstring's claim that "by default, Plotly charts have scroll zoom
  enabled" is inaccurate for cartesian subplots — plotly's default flaglist is
  `'gl3d+geo+map'`. Worth fixing.

### `st.altair_chart` / `st.vega_lite_chart` / simple charts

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
  the swap behind a module-level lock. Relevant to anyone touching this code.

### `st.echarts_chart`

**Works.** Every core ECharts 6 series and component, because the frontend does
`import * as echarts from "echarts"` — the full self-registering build. That
includes `MatrixComponent`, `ThumbnailComponent`, `AxisBreak`, `ScatterJitter`,
`DataZoom`, `Toolbox`, `VisualMap`, `Brush`, `Timeline`, and `Dataset` +
`Transform`. **String-template formatters are fully supported** and are the
documented alternative to callbacks: `{"formatter": "{b}: {c}"}`,
`{"formatter": "{value}%"}`, and ECharts' `#{...}` rich-text styles are plain
strings. Dataframes are accepted at `dataset.source` (anything
`dataframe_util.is_dataframe_like` accepts — pandas, Polars, PyArrow, NumPy,
Spark, …) with `dataset.dimensions` auto-filled to preserve column order.
Timeline and responsive `media` variants are validated and themed too.

**Blocked, with a specific error each.** GL series and `geo3D`/`globe`/`grid3D`
components; `custom` series; map/geo coordinate systems; `wordCloud` and
`liquidFill`; any JavaScript callback. Note these are **policy, not capability**
— `CustomChart`, `MapChart`, and `GeoComponent` are all in the bundle. We reject
in Python because ECharts otherwise renders an empty chart with only a console
message (GL) or raises an internal `TypeError` (geo).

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

**Rerun semantics** (worth a docs note, because it is better than users will
assume):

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

## The four differentiators, re-scored for Streamlit

### Large data

| | Practical ceiling in Streamlit | Why |
|---|---|---|
| Vega-Lite | Serialization is solved; **rendering** is the limit | Arrow transport removes the 5k cap, but the SVG renderer creates a DOM node per mark. Switch to canvas via `usermeta` for dense scatters, and pre-aggregate for heavy transforms since there is no VegaFusion |
| Plotly | ~1M points with WebGL, but **4–8 WebGL figures per page** | `render_mode="webgl"` auto-engages above 1,000 rows. Browsers cap WebGL contexts at 8–16 per document; our own docstring already warns about this |
| ECharts | Highest raw ceiling — `large`, `progressive`, `sampling: "lttb"`, `dataZoom` all work | But the **wire cost is the worst of the three** (JSON records, no Arrow), and `appendData` streaming is unreachable without an imperative API |

The WebGL context cap deserves emphasis in guidance: it is the constraint most
likely to bite a real Streamlit dashboard, which routinely puts many charts on
one page. ECharts uses one ordinary 2D canvas per chart and has no equivalent
ceiling.

### Animation

Re-scored, this inverts the upstream ranking:

- **Plotly is currently the best animation story in Streamlit.** `frames` reach
  `Plotly.react`, so `animation_frame` playback works. Upstream caveats still
  apply — Plotly's own docs state smooth inter-frame transitions are *"today
  only possible for `scatter` and `bar`"*, everything else needs a full redraw,
  and axis ranges must be fixed manually or scales jump.
- **ECharts loses its headline feature** to `notMerge: true` (correction 5).
  Entry animations and `timeline` autoplay work; cross-update morphing does not.
- **Vega-Lite has no animation** upstream or here (vega-lite#4060 open since
  2018).

### Chart controls

ECharts wins this decisively and it survives the Streamlit scoping intact,
because the toolbox is pure option config. `toolbox.magicType` — letting the end
user flip between line, bar, and stacked in-chart — has no equivalent in either
other command. So does `visualMap`, a color legend that doubles as a filter.

The caveat is a product one rather than a capability one: ECharts' chrome
overlaps Streamlit's own (download, fullscreen, theme menu), and none of it
reports back to Python. A user who brushes a region gets a visual result and no
`st.session_state` change — which will read as a bug until selections land.

Vega-Lite's `param` + `bind` is the only declarative widget generator of the
three, and it works fully in Streamlit.

### Combined and composite charts

- **Vega-Lite** for data-driven composition: `facet`/`repeat` generate panels
  from a field, and `resolve` controls scale sharing. Nothing else here does
  this.
- **Plotly** for mixed-type figures: `make_subplots(specs=...)` puts cartesian,
  polar, 3D, geo, and domain traces in one figure; `secondary_y` for dual axes;
  `px` faceting.
- **ECharts** for spatial dashboard mashups: multiple series in one `grid` is
  the default, extra axes give dual axes with no ceremony, multiple `grid`s plus
  `axisPointer.link` tie panels together, and the v6 `matrix` coordinate system
  places whole coordinate systems into table cells. No faceting.

## Proposed positioning for docs and skills

### The one-paragraph version

> Streamlit ships three general-purpose charting integrations, and they are
> complementary rather than interchangeable. Use **`st.altair_chart`** (or the
> simple charts built on it) for statistical and exploratory work — it has the
> best story for aggregation, small multiples, and linked selections across
> views. Use **`st.plotly_chart`** for scientific and 3D charts, tile-based
> maps, and when you want a chart from a dataframe in one line via Plotly
> Express. Use **`st.echarts_chart`** for relationship and hierarchy diagrams
> (network graphs, trees, sankey, chord), business chart types (gauges,
> candlesticks, calendar heatmaps), and dashboards that need built-in zoom
> sliders, toolbars, or filtering color legends.

### Decision table

| If you need… | Use | Because |
|---|---|---|
| A quick chart from a dataframe | `st.line_chart` / `st.bar_chart` / `st.area_chart` / `st.scatter_chart` | Themed, sized, and Arrow-backed with no spec to write |
| Aggregation, binning, regression, or density | `st.altair_chart` | These are in-spec transforms; the other two want you to precompute |
| Small multiples / faceting | `st.altair_chart` | `facet` and `repeat` generate panels from a data field |
| Linked brushing across several views | `st.altair_chart` | One spec, no host code; `on_select` returns the selection |
| 3D surfaces, meshes, or volumetrics | `st.plotly_chart` | The only 3D route in Streamlit today |
| A street/tile basemap | `st.plotly_chart` | MapLibre traces; ECharts geo is not supported |
| Violin, ECDF, marginal, or ternary plots | `st.plotly_chart` | First-class traces |
| Network graph, tree, sankey, or chord | `st.echarts_chart` | Native series with the layout included |
| Gauge, calendar heatmap, or candlestick | `st.echarts_chart` | First-class series; the others compose or lack them |
| A zoom slider, in-chart toolbar, or filtering color legend | `st.echarts_chart` | `dataZoom`, `toolbox`, `visualMap` are option config |
| Many dense charts on one page | `st.echarts_chart` | One 2D canvas per chart; no WebGL context ceiling |
| Selections / click events today | `st.plotly_chart` or `st.altair_chart` | `st.echarts_chart` is display-only for now |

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
5. **Do not present these as ranked.** The overlap is the 2D statistical core;
   the long tails serve different users.

### Guidance that changes when the planned follow-ups land

Since selections are committed and the GL extension is under consideration, the
copy above is written to survive both. What specifically shifts:

**When ECharts `on_select` ships** (per `specs/2026-07-06-echarts-chart/product-spec.md`:
`selectedMode` → `selectchanged`, `brush` → `brushEnd`, no `selection_mode`
parameter):

- Delete the "selections today" row and anti-pattern 2's interactivity half.
- ECharts becomes the strongest option for **click-through on hierarchy and
  relationship charts** — selecting a sankey link or graph node is something
  neither other command can do.
- Add guidance that ECharts selection is enabled **in the spec**, not by a
  Streamlit parameter — a genuine divergence from `st.plotly_chart`'s
  `selection_mode` that will confuse users otherwise.
- The interaction-state reset under `notMerge` becomes user-visible; the spec
  already designs private persistence for this.

**If the GL extension ships:**

- ECharts gains spectacle 3D (globe, `bar3D`, `surface`, `scatter3D`) but
  **not** scientific volumetrics (`volume`, `isosurface`, `cone`,
  `streamtube`), which ECharts-GL does not cover. Keep pointing volumetrics and
  vector fields at Plotly.
- The WebGL context cap then applies to ECharts GL charts too, so the
  "many dense charts on one page" row would need to be qualified to core
  (non-GL) ECharts.
- Bundle impact needs its own decision: GL is a separate package on top of the
  359 KB gzipped core.

## Open questions and suggested follow-ups

1. **Arrow transport for `st.echarts_chart`.** `dataset.source` currently ships
   verbose JSON records. The Vega integration's Arrow path is a proven pattern
   in the same codebase and would materially cut wire cost for large datasets.
2. **Merge control / `universalTransition`.** Low-cost, high-visibility: the
   feature is already registered in the bundle and the option key already
   passes through. Only `notMerge` stands in the way.
3. **Document the Vega canvas-renderer escape hatch.** Undocumented today and
   the single best fix for dense Altair scatters.
4. **`pio.templates.default` leakage.** A figure built after `import streamlit`
   and rendered outside Streamlit paints sentinel colors. Worth at least a
   docstring note.
5. **Plotly `scroll_zoom` docstring is wrong** for cartesian subplots.
6. **Bundle topojson for offline Plotly geo**, or document the CDN dependency
   for air-gapped deployments.
7. **Consider `ecStat` for ECharts regression/histogram** if we want to narrow
   the statistical gap — though the better answer is probably to keep steering
   statistics to Altair.

## Sources

**Upstream:** [ECharts examples](https://echarts.apache.org/examples/en/index.html) ·
[ECharts 6 features](https://echarts.apache.org/handbook/en/basics/release-note/v6-feature/) ·
[Plotly Python](https://plotly.com/python/) ·
[Plotly performance](https://plotly.com/python/performance/) ·
[Plotly animations](https://plotly.com/python/animations/) ·
[Altair gallery](https://altair-viz.github.io/gallery/index.html) ·
[Altair large datasets](https://altair-viz.github.io/user_guide/large_datasets) ·
[Vega-Lite gallery](https://vega.github.io/vega-lite/examples/) ·
[vega-lite#4060 (animation)](https://github.com/vega/vega-lite/issues/4060)

**In-repo:** `lib/streamlit/elements/{plotly_chart,vega_charts,echarts_chart}.py` ·
`lib/streamlit/elements/lib/{built_in_chart_utils,streamlit_plotly_theme}.py` ·
`frontend/lib/src/components/elements/{PlotlyChart,ArrowVegaLiteChart,EChartsChart}/` ·
`proto/streamlit/proto/{PlotlyChart,VegaLiteChart,EChartsChart}.proto` ·
`specs/2026-07-06-echarts-chart/product-spec.md`
