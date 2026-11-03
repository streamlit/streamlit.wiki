# Chart rendering performance in the browser: `st.plotly_chart` vs `st.echarts_chart` vs `st.altair_chart`

> **Agent-generated benchmark (2026-10-30), not human-reviewed.** Numbers come from one Apple M4 laptop shared with other agent sessions, in headless Chromium. Treat them as orders of magnitude and relative rankings, not absolute promises. The full harness (app, instrumentation, driver, analysis) and the per-config summary with min/max across repetitions are in the companion [harness reference](2026-10-30-chart-rendering-performance-harness.md).

This is the browser-side companion to [Charting in Streamlit](2026-09-04-charting-libraries-in-streamlit.md), which compares capabilities and measures only the Python call. Here the same line, scatter, and bar charts are drawn by Plotly, ECharts, and Altair from the same DataFrame at 1k to 2M rows. Each load is measured in a real browser from navigation to a quiet main thread, and so is the "Update" rerun that replaces the data. Each library runs once with the code a typical user writes and once with its obvious large-data setting.

## TL;DR

> **Update 2026-11-03: ECharts defaults re-measured on `develop` (`28ca9ca64c`).** Since #17788, Streamlit sets ECharts' `large` mode (scatter > 20k points, bar > 2k bars) and `showSymbol: false` (lines > 2k points on a value or time axis) when the option is unset. The ECharts default rows were re-run with the same harness, flags, and 3 repetitions on a fresh production build from `develop` (51 loads, no failures; page baseline unchanged at 189 ms). They appear as **"ECharts default on develop"** in the tables. All other rows, including "ECharts default (66731a35c6)" and the tuned ECharts rows, come from the original `66731a35c6` build. Altair and the native Vega charts also changed on `develop` (canvas and ARIA defaults in #17788, in-place data swaps in #17793), but they were not re-measured.

Time to settled / long-task total, median of 3 cold page loads (fresh browser context each time). *Settled* = chart painted and no long task for 1 s afterwards. Baseline page without a chart: 189 ms, no long tasks.

| Chart | Library / variant | 10k rows | 100k rows | 1M rows |
|---|---|---:|---:|---:|
| **Line** (datetime x) | Plotly px default (WebGL from 1k rows) | 0.74 s / 0.52 s | 0.94 s / 0.51 s | 2.7 s / 2.1 s |
| | ECharts default (66731a35c6) | 0.33 s / 0.09 s | 2.3 s / 2.0 s | 9.7 s / 9.3 s |
| | ECharts `sampling: "lttb"` | 0.29 s / 0 | 0.38 s / 0.15 s | 1.5 s / 1.0 s |
| | **ECharts default on develop** (auto large-data settings, #17788) | 0.57 s / 0.13 s | 0.44 s / 0.17 s | 1.7 s / 1.2 s |
| | Altair default (SVG) | 0.32 s / 0.12 s | 1.1 s / 0.84 s | 9.5 s / 9.0 s |
| | Altair canvas | 0.39 s / 0.14 s | 1.3 s / 0.87 s | 11 s / 10 s |
| **Scatter** | Plotly px default (WebGL) | 0.58 s / 0.38 s | 0.83 s / 0.49 s | 2.0 s / 1.4 s |
| | Plotly `render_mode="svg"` | 0.94 s / 0.62 s | 4.3 s / 3.9 s | 41 s / 40 s (2 runs) |
| | ECharts default (66731a35c6) | 0.33 s / 0 | 7.8 s / 0.94 s ¹ | timeout at 500k ¹ |
| | ECharts `large: True` | 0.27 s / 0 | 0.35 s / 0 | 0.66 s / 0.28 s |
| | **ECharts default on develop** | 0.33 s / 0 | 0.33 s / 0 | 0.75 s / 0.33 s |
| | Altair default (SVG) | 0.41 s / 0.15 s | 1.8 s / 1.4 s | timeout (painted at 25 s) |
| | Altair canvas | 0.36 s / 0.13 s | 1.2 s / 0.97 s | 10 s / 9.9 s |
| **Bar** (quantitative x) | Plotly px default (SVG; no WebGL bars) | 1.1 s / 0.84 s | **59 s / 59 s** ² | timeout at 500k |
| | ECharts default (66731a35c6) | 0.36 s / 0.07 s | 0.64 s / 0.41 s | 5.0 s / 4.6 s |
| | ECharts `large: True` | 0.24 s / 0 | 0.29 s / 0 | 0.71 s / 0.33 s |
| | **ECharts default on develop** | 0.35 s / 0 | 0.42 s / 0.05 s | 0.83 s / 0.35 s |
| | Altair default (SVG) | 0.41 s / 0.16 s | 1.7 s / 1.4 s | timeout (painted at 26 s) |
| | Altair canvas | 0.36 s / 0.13 s | 1.4 s / 1.0 s | 19 s / 19 s |

¹ ECharts' non-`large` scatter renders progressively, 400 points per frame, and the per-frame cost grows with the number of points already drawn. At 100k it keeps the page janky for ~8 s in many medium frames. Only ~1 s of that is long tasks; the rest shows up as long animation frames. At 500k the main thread stays pegged until the 120 s timeout.
² Quadratic in plotly.js: `getZeroBarDir` scans every bar for every bar when all values have the same sign (details below).

**Practical ceilings** (largest tested size that settles within ~2 s / ~10 s on this machine):

| | Line | Scatter | Bar |
|---|---|---|---|
| Plotly default | 500k / 1M | 1M / 2M | 10k / 10k |
| ECharts default (66731a35c6) | 10k / 1M (2M crashes the renderer) | 10k / 100k | 100k / 1M |
| ECharts tuned (`lttb` / `large`) | **1M / 2M** | **2M / 2M** | **1M / 1M** (max tested) |
| ECharts default on develop (auto `large` / `showSymbol`) | 1M / 2M | 2M / 2M | 1M / 1M (max tested) |
| Altair SVG (default) | 100k / 1M | 100k / 100k | 100k / 500k |
| Altair canvas | 100k / 500k | 100k / 1M | 100k / 500k |

Eleven things worth knowing:

1. **ECharts is the fastest stack only with its large-data settings, and the slowest with the original defaults.** On `develop`, Streamlit now applies those settings itself (#17788): the default ECharts chart settles in 0.44 s (line), 0.33 s (scatter), and 0.42 s (bar) at 100k rows, and 0.75–1.7 s at 1M. At 1M, default line memory drops from 1.7 GB to 186 MB, and 2M lines no longer crash. That is within ~10–25% of the hand-tuned settings (part of the gap is the cold-load overhead in point 11). Default line draws one symbol per point on time/value axes (1.7 GB JS heap at 1M rows, renderer crash at 2M). Default scatter uses progressive rendering, which never finishes at 500k. With `sampling: "lttb"` (line) or `large: True` (scatter, bar), ECharts settles in 0.7–1.5 s at 1M points, uses 125–180 MB of JS heap, and updates in 0.4–1.2 s.
2. **Plotly's `render_mode="auto"` WebGL switch is the reason Plotly scales for line and scatter.** It costs a fixed ~300 ms long task on every cold page load (evaluating the 4.7 MB plotly.js chunk), so Plotly is the slowest at 1k–10k rows and among the fastest from 100k on. Forced SVG Plotly scatter is unusable from ~100k (4.3 s), and so is Plotly *bar* (no WebGL mode) from ~30k.
3. **`px.bar` has an O(n²) bug in plotly.js 4.1.2:** 10k bars 1.1 s, 30k 3.4 s, 100k 59 s. Only data whose values all have the same sign (the common case: counts, revenue) is affected.
4. **Altair is bound by Vega's dataflow, not by SVG.** Canvas barely helps line charts (one `<path>` either way) and helps scatter and bar only from ~100k. At 1M rows, the canvas still takes 10–19 s, almost all inside one long task. In CPU profiles at 100k rows, about two-thirds of Vega's JS self time is spent in `vega-interpreter`, the CSP-safe expression interpreter that Streamlit always enables (`ast: true, expr: expressionInterpreter`).
5. **SVG with ≥100k marks is unusable even after it renders.** Pointer moves over an Altair SVG scatter take 0.4 s each at 10k marks and 1.5 s at 100k. At 500k marks the page keeps producing 70–100 ms frames for tens of seconds after painting, and 1M never goes idle. Plotly SVG scatter: 55 ms per move at 100k, 0.7 s at 1M.
6. **Updates are not cheaper than first renders**, except for Plotly WebGL and ECharts. On `66731a35c6`, an Altair update that changes the data costs about as much as its first render (line 1M: 10 s), and Plotly bar 100k takes 66 s. Reruns that leave a chart's data unchanged cost nothing for any library. On `develop`, #17793 swaps Altair data into the existing view; the update-path experiment below puts that at 25–40% cheaper (not re-measured on `develop`). The default ECharts update at 1M is 0.4–0.5 s for scatter and bar and 2.4 s for line.
7. **Payload is not the bottleneck at these sizes.** The Arrow transport costs 16 bytes per row (16 MB at 1M rows) and 40–60 ms of Python for ECharts and Altair. Plotly's JSON is 27 MB for scatter and 33 MB for line at 1M rows (datetimes become ISO strings), and `px` + serialization takes ~200–270 ms. The browser side is 5–100× larger.
8. **Accessibility mode multiplies Vega SVG cost**: with renderer accessibility on, an Altair SVG scatter or bar chart at 10k marks goes from 0.4 s to 7 s. Plotly SVG (no per-mark ARIA) and every canvas renderer are barely affected. On macOS, any assistive-technology client can switch Chrome into this mode.
9. **Vega-Lite `config.aria=False`** (no per-mark ARIA description expression) saves 10–30% for Altair at 100k–500k rows. Combined with canvas, it gives the fastest Altair configuration.
10. **Animations and progressive rendering hide behind "fast" numbers.** ECharts' ~1 s entry animation (series with < 2,000 points after sampling) and progressive rendering keep drawing after the main thread is quiet. The *final* column below tracks that separately from *settled*.
11. **`develop` regression: every ECharts chart now loads the dataframe grid.** `EChartsChart.tsx` statically imports `ReadOnlyGrid` for its "Show data" table (#17708), the same way `ArrowVegaLiteChart.tsx` always has. Every page with an ECharts chart therefore downloads the DataFrame chunk and, through it, the chunk that holds Vega: 3.7 MB of lazy JS instead of 2.2 MB, and Altair pages carry 1.5 MB of grid code they only need on click. Lazy-loading the grid (prototype in the side experiments) removes the extra 1.5 MB for both. On this M4 over localhost the saving is small: 2–3 MB of JS heap, up to ~80 ms of renderer CPU, first paint within noise. The first develop rerun showed up to +0.35 s at 1k rows, but a clean before/after pair didn't reproduce that. The download and compile cost is larger on slow networks and devices.

## Setup

| Item | Value |
|---|---|
| Streamlit | `develop` at `66731a35c6` (1.66.1 dev); production frontend build served from `lib/streamlit/static` (no Vite dev server) |
| Server flags | `--server.headless=true --global.developmentMode=false --server.maxMessageSize=1000 --browser.gatherUsageStats=false --server.fileWatcherType=none --server.runOnSave=false`. Websocket compression is off (Streamlit default), so message bytes equal the wire payload |
| Python side | Python 3.13.14, plotly 7.1.0, altair 6.3.0, pandas 3.1.0, numpy 2.4.6, pyarrow 23.0.1 |
| Frontend libraries (bundled) | plotly.js 4.1.2 (react-plotly.js 4.1.0), echarts 6.1.0 / zrender 6.1.0, vega 6.4.0 / vega-lite 6.5.0 / vega-embed 7.3.0, apache-arrow 21.2.0 |
| Browser | Playwright 1.64.1 with `chromium-headless-shell` 156.0.8078.4, flags `--use-angle=metal --ignore-gpu-blocklist --no-proxy-server --disable-renderer-accessibility --disable-renderer-backgrounding --disable-background-timer-throttling --disable-backgrounding-occluded-windows` |
| WebGL | `ANGLE (Apple, ANGLE Metal Renderer: Apple M4, Unspecified Version)`: hardware Metal, not SwiftShader. Checked at every browser launch (Playwright's default headless shell without `--use-angle=metal` reports SwiftShader) |
| Viewport | 1400 × 900 CSS px, `deviceScaleFactor` 2, light color scheme, default `centered` layout: each chart is ≈ 704 × 400 CSS px (1408 × 800 device px) |
| Rerun build (ECharts default only) | `develop` at `28ca9ca64c` (2026-11-03), fresh `make frontend-fast` production build, same chart library versions (echarts 6.1.0, plotly.js 4.1.2, vega 6.4.0), same browser and flags |
| Machine | Apple M4 (4 performance + 6 efficiency cores), 32 GB, macOS 26.6.2. Shared with other agent sessions; the 1-minute load average is stored with every run |

## Methodology

### The app

One Streamlit script (`perf_app.py`) reads `lib`, `type`, `n`, `variant`, and `seed` from `st.query_params`. Data comes from an `@st.cache_resource` function, and a warm-up page generates every dataset (all sizes, seeds 0 and 1) and renders one small chart per library right after each server start, so neither data generation nor first-call imports are measured. Only the chart command is wrapped in `time.perf_counter()` (`backend_ms`); the result is printed in an `st.text` marker after the chart. An `st.button("Update")` bumps the seed by one, which reruns the script with a same-size dataset that is already cached. A `lib=none` config renders only the button and marker (baseline).

The three chart types use the same pandas DataFrame for all libraries:

- **line**: `x` = `pd.date_range("2020-01-01", periods=n, freq="min")`, `y` = random-walk float64. Datetime x on purpose: it is the typical time-series case and it exercises each stack's datetime path.
- **scatter**: `x`, `y` = standard normal float64.
- **bar**: `x` = `np.arange(n)` (quantitative axis), `y` = uniform float64.

All charts use `height=400` (so every library draws the same pixel area; Plotly would otherwise default to 450 px) and the default `theme="streamlit"` and `width="stretch"`.

| Library | Default code (what a typical user writes) | Variants |
|---|---|---|
| Plotly | `st.plotly_chart(px.line(df, x="x", y="y"), height=400)`; `px.scatter`; `px.bar` | px `render_mode="auto"` switches `scatter`/`line` to WebGL (`scattergl`) above 1,000 rows, so *default* is SVG at 1k and WebGL from 10k. Forced `render_mode="webgl"` at 1k and `render_mode="svg"` above 1k show the other mode. `px.bar` has no WebGL mode (no variant) |
| ECharts | `st.echarts_chart({"dataset": {"source": df}, "xAxis": {"type": "time"/"value"}, "yAxis": {"type": "value"}, "series": [{"type": t, "encode": {"x": "x", "y": "y"}}]}, height=400)` — dataframe in `dataset.source` (Arrow transport), ECharts defaults otherwise | *tuned*: line `sampling: "lttb"`; scatter/bar `large: True`. Line also runs *nosym* = `showSymbol: False` (ECharts draws a symbol at every point on time/value axes by default) |
| Altair | `st.altair_chart(alt.Chart(df).mark_line().encode(x="x:T", y="y:Q"), height=400)`; `mark_point()` / `mark_bar()` with `x:Q` | *canvas*: `.properties(usermeta={"embedOptions": {"renderer": "canvas"}})`, verified by DOM node counts (≈ 270 nodes instead of one `<path>` per mark) and canvas draw calls |

Sizes are 1k, 10k, 100k, 500k, and 1M rows, plus 2M for line and scatter. 2M runs only for configs that passed 1M.

### What is measured (per load)

An init script (`instrument.js`) is injected into every page before any app code runs. All page times are `performance.now()` milliseconds since navigation start.

| Metric | Definition |
|---|---|
| `backend_ms` | Building the figure / option / `alt.Chart` plus the `st.*` call (`time.perf_counter()` in the app; data generation excluded). Excludes ForwardMsg serialization and transport |
| Message bytes | Size of every websocket message (one Streamlit ForwardMsg each), recorded by a `WebSocket` subclass; the largest one is the chart delta |
| **present** | Chart content exists and was painted: ECharts `[data-testid=stEChartsChart][aria-busy=false]` with a sized canvas and ≥1 canvas draw call; Plotly `.cartesianlayer g.trace` (SVG) or `canvas.gl-canvas` with ≥1 WebGL draw call; Vega `svg.marks g.mark-{line,symbol,rect} path` or `canvas.marks` with draw calls. The predicate is polled every 25 ms and the time is taken after a double `requestAnimationFrame` |
| **settled** | `max(present, end of the last long task or long animation frame)`, measured once the page has been quiet for ≥ 1 s (main-thread definition from the brief) |
| **final** | `max(settled, last frame with canvas/WebGL draw calls, last rAF gap > 50 ms)`. Differs from *settled* only when a chart keeps drawing in short frames: ECharts entry animations (~1 s, only when a series has < 2,000 points after sampling) and ECharts progressive rendering |
| **Long-task total / max** | Sum and maximum of `longtask` entry durations (PerformanceObserver, buffered) within the load window |
| **Busy** | Union of `longtask` and `long-animation-frame` intervals. LoAF also catches long rendering steps (style, layout, paint) that the longtask API does not always report |
| CDP metrics | `Performance.getMetrics` deltas over the load (ScriptDuration, LayoutDuration, RecalcStyleDuration, TaskDuration); JS heap (`JSHeapUsedSize`) and DOM `Nodes` after a forced GC (`HeapProfiler.collectGarbage`) |
| Process CPU | `SystemInfo.getProcessInfo` deltas for the page's renderer process and the GPU process (raster/compositing happens in the GPU process on macOS), plus renderer RSS |
| **Update** | Click "Update" → marker with the new seed painted → settled again. Reported as click → settled and long-task total inside that window. This is the warm path: the library chunk is already loaded and the element is reused |
| Pointer sweep | 20 `page.mouse.move` steps across the middle half of the chart. Each step resolves when the renderer acknowledges the input, so ms/move ≈ input latency (16–17 ms = one frame). Only Plotly has a default hover/tooltip among the three default configs |

Canvas and WebGL draw calls are detected by wrapping a handful of `CanvasRenderingContext2D` and `WebGL(2)RenderingContext` methods with a function that sets a flag and bumps a counter; a permanent rAF loop turns the flag into "a frame with draws happened". The wrappers did not change long-task totals measurably (ECharts tuned scatter 1M: 284/290 ms with hooks vs 331/298 ms without; ECharts default scatter 500k: 37.3 s vs 39.0 s of long tasks over 45 s).

### Run protocol

- Fresh browser context and page for every load: the HTTP cache is cold, so each library's lazy JS chunk is downloaded and compiled on every initial load. The Update measurement is the warm path.
- The server and browser restart every 30 loads, between repetitions, and after every timeout, crash, or error. A `?warm=1` page runs after each restart. Before every load the harness also checks in a scratch page that WebGL still reports the Metal renderer and restarts if not (see caveats).
- Rep 1 runs sizes in ascending order, with configs shuffled within each size. A failed load (timeout, crash, Streamlit error) is retried once on a fresh server and browser. If the retry also fails, larger sizes of that config are recorded as `skipped`. Reps 2 and 3 rerun every config that passed rep 1, fully shuffled with different seeds.
- 120 s timeout per phase (initial load and update). As agreed with the requester, a chart that needs a minute or more per load counts as unusable, so three such configs ran once and were not repeated: Plotly SVG scatter at 1M and 2M, and Plotly bar at 100k. The pointer sweep has a 40 s budget in rep 1 and 20 s in reps 2–3, which matters only where the budget was hit.
- Before each load the harness waits for the 1-minute load average to drop below 8, for at most 180 s in rep 1 and 45 s afterwards. Across the 293 loads, the load average had a median of 6.8, p10 5.0, p90 8.0, and a maximum of 38; the gate waited 64 minutes in total.
- The `develop` rerun repeated the same protocol for the ECharts default variant only: all three chart types, 1k–2M rows, 3 repetitions, 51 loads, no failures. A separate baseline page on that build measured 155–189 ms (unchanged). The machine load average was 4–13 (median ~7) during that run.
- Reported values are medians over the successful repetitions (3 unless marked). For the 91 configs with three successful runs, the median max/min ratio of *settled* is 1.25. 22 configs exceed 1.5×, mostly sub-second loads hit by background load spikes, plus the very large SVG and 2M-row cases, which vary by up to 7×.

### Two environment traps found while building the harness

1. **Proxy auto-detection**: a fresh Playwright context spent ~1.3 s in `domainLookup` on every navigation (macOS system proxy settings). `--no-proxy-server` removes it.
2. **macOS accessibility**: with full headless Chromium (`channel="chromium"`), something on this machine switched Chrome's global accessibility mode to *screen reader* (`native,web,text,extendedProperties,screenReader` in `chrome://accessibility`) at random points during a run. From then on, DOM-heavy SVG charts took 10–30× longer (Altair SVG bar 10k: 0.4 s → 7–11 s in a single long task, with unchanged script time). `--disable-renderer-accessibility` did not prevent it. `chromium-headless-shell` has no macOS accessibility bridge and never showed it, so the main run uses the shell. The cost of accessibility itself is measured separately below (`Accessibility.enable` over CDP), because it is real for users with assistive technology.

## Results

All values are medians over successful repetitions, in ms unless marked `s`. Each table has one row per library/variant and one column per row count; empty cells were not run (for example forced Plotly SVG at 1k, where px's default is already SVG).

### Failure / timeout matrix

`ok k/n` = successful loads out of attempts (two `webgl-lost` loads are excluded, see caveats); `timeout (painted X)` = the chart appeared at X but the main thread never went quiet within 120 s; `crash` = renderer process crashed (out of memory) on both attempts; `skip` = not run because a smaller size of the same config failed; `update timeout` = the load passed but the Update rerun did not settle within 120 s.

**Line**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---|---|---|---|---|---|
| Plotly (px default, auto) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Plotly render_mode=webgl | ok 3/3 |  |  |  |  |  |
| Plotly render_mode=svg |  | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts default (66731a35c6) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | crash |
| ECharts default, develop (auto large-data settings) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts showSymbol=False | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts tuned | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair default (SVG) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair canvas | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |

**Scatter**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---|---|---|---|---|---|
| Plotly (px default, auto) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Plotly render_mode=webgl | ok 2/2 |  |  |  |  |  |
| Plotly render_mode=svg |  | ok 3/3 | ok 3/3 | ok 3/3 | ok 2/2, update timeout | ok 1/1, update timeout |
| ECharts default (66731a35c6) | ok 3/3 | ok 3/3 | ok 3/3 | timeout (painted 444) | skip |  |
| ECharts default, develop (auto large-data settings) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts tuned | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair default (SVG) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | timeout (painted 25 s) | skip |
| Altair canvas | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |

**Bar**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---|---|---|---|---|
| Plotly (px default, auto) | ok 3/3 | ok 3/3 | ok 1/1 | timeout | skip |
| ECharts default (66731a35c6) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts default, develop (auto large-data settings) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| ECharts tuned | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |
| Altair default (SVG) | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | timeout (painted 26 s) |
| Altair canvas | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 | ok 3/3 |

### Lazily loaded chunks (decoded bytes, 1k runs)

altair: 2.57 MB, echarts: 2.20 MB, echarts (28ca9ca64c): 3.71 MB, none: 0.00 MB, plotly: 4.71 MB

### Baseline (no chart)

3 loads: nav→page ready (marker painted) median 189 ms, long tasks 0 ms, JS heap 6.0 MB, DOM nodes 200, update (rerun) 97 ms.

### Line chart

**Time to settled (nav → chart painted and no long task for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 596 | 739 | 935 | 2.0 s | 2.7 s | 27 s |
| Plotly render_mode=webgl | 617 |  |  |  |  |  |
| Plotly render_mode=svg |  | 543 | 753 | 1.7 s | 2.4 s | 20 s |
| ECharts default (66731a35c6) | 223 | 332 | 2.3 s | 6.0 s | 9.7 s | *crash* |
| ECharts default, develop (auto large-data settings) | 358 | 566 | 439 | 1.7 s | 1.7 s | 3.0 s |
| ECharts showSymbol=False | 273 | 242 | 358 | 1.3 s | 1.4 s | 2.6 s |
| ECharts tuned | 307 | 290 | 379 | 790 | 1.5 s | 2.6 s |
| Altair default (SVG) | 274 | 321 | 1.1 s | 5.4 s | 9.5 s | 27 s |
| Altair canvas | 256 | 388 | 1.3 s | 4.9 s | 11 s | 25 s |

**Long-task total during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 310 | 515 | 512 | 1.2 s | 2.1 s | 4.8 s |
| Plotly render_mode=webgl | 391 |  |  |  |  |  |
| Plotly render_mode=svg |  | 295 | 405 | 1.2 s | 1.7 s | 3.7 s |
| ECharts default (66731a35c6) | 0 | 91 | 2.0 s | 5.7 s | 9.3 s | *crash* |
| ECharts default, develop (auto large-data settings) | 52 | 129 | 170 | 1.1 s | 1.2 s | 2.5 s |
| ECharts showSymbol=False | 0 | 0 | 136 | 776 | 1.0 s | 2.1 s |
| ECharts tuned | 0 | 0 | 149 | 498 | 1.0 s | 2.1 s |
| Altair default (SVG) | 0 | 119 | 842 | 5.1 s | 9.0 s | 27 s |
| Altair canvas | 0 | 140 | 867 | 4.5 s | 10 s | 25 s |

**Longest single long task during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 310 | 379 | 306 | 425 | 779 | 1.7 s |
| Plotly render_mode=webgl | 299 |  |  |  |  |  |
| Plotly render_mode=svg |  | 295 | 311 | 508 | 630 | 1.2 s |
| ECharts default (66731a35c6) | 0 | 91 | 552 | 2.9 s | 6.2 s | *crash* |
| ECharts default, develop (auto large-data settings) | 52 | 74 | 90 | 653 | 756 | 1.5 s |
| ECharts showSymbol=False | 0 | 0 | 81 | 437 | 554 | 1.1 s |
| ECharts tuned | 0 | 0 | 94 | 275 | 561 | 1.1 s |
| Altair default (SVG) | 0 | 119 | 842 | 5.0 s | 9.0 s | 27 s |
| Altair canvas | 0 | 140 | 867 | 4.5 s | 10 s | 25 s |

**Main-thread busy during load: union of long tasks and long animation frames / longest busy stretch (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 311 / 311 | 517 / 380 | 515 / 307 | 1.3 s / 427 | 2.1 s / 1.1 s | 5.2 s / 1.7 s |
| Plotly render_mode=webgl | 410 / 313 |  |  |  |  |  |
| Plotly render_mode=svg |  | 308 / 308 | 413 / 312 | 1.3 s / 640 | 1.8 s / 878 | 4.1 s / 1.7 s |
| ECharts default (66731a35c6) | 0 / 0 | 114 / 114 | 2.0 s / 730 | 5.7 s / 4.1 s | 9.4 s / 8.8 s | *crash* |
| ECharts default, develop (auto large-data settings) | 66 / 65 | 156 / 90 | 224 / 92 | 1.1 s / 654 | 1.3 s / 757 | 2.6 s / 2.4 s |
| ECharts showSymbol=False | 0 / 0 | 0 / 0 | 138 / 82 | 891 / 438 | 1.0 s / 555 | 2.1 s / 1.1 s |
| ECharts tuned | 52 / 52 | 52 / 52 | 156 / 100 | 504 / 276 | 1.1 s / 562 | 2.2 s / 1.1 s |
| Altair default (SVG) | 0 / 0 | 120 / 120 | 844 / 844 | 5.1 s / 5.1 s | 9.1 s / 9.0 s | 27 s / 27 s |
| Altair canvas | 0 / 0 | 141 / 141 | 869 / 869 | 4.5 s / 4.5 s | 11 s / 10 s | 25 s / 25 s |

**Time to first chart content painted (nav → present + 2 rAF), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 596 | 739 | 935 | 1.7 s | 2.7 s | 6.1 s |
| Plotly render_mode=webgl | 617 |  |  |  |  |  |
| Plotly render_mode=svg |  | 543 | 753 | 1.7 s | 2.4 s | 4.5 s |
| ECharts default (66731a35c6) | 223 | 332 | 1.2 s | 6.0 s | 9.7 s | *crash* |
| ECharts default, develop (auto large-data settings) | 358 | 566 | 439 | 1.7 s | 1.7 s | 3.0 s |
| ECharts showSymbol=False | 273 | 242 | 358 | 1.3 s | 1.4 s | 2.6 s |
| ECharts tuned | 307 | 290 | 379 | 790 | 1.5 s | 2.6 s |
| Altair default (SVG) | 274 | 321 | 1.1 s | 5.4 s | 9.5 s | 27 s |
| Altair canvas | 256 | 388 | 1.3 s | 4.9 s | 11 s | 25 s |

**Time to visually final (settled and no canvas draws / frame gaps for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 596 | 739 | 935 | 2.0 s | 2.7 s | 27 s |
| Plotly render_mode=webgl | 617 |  |  |  |  |  |
| Plotly render_mode=svg |  | 543 | 753 | 1.7 s | 2.4 s | 20 s |
| ECharts default (66731a35c6) | 1.4 s | 1.5 s | 2.3 s | 6.0 s | 9.7 s | *crash* |
| ECharts default, develop (auto large-data settings) | 1.6 s | 566 | 439 | 1.7 s | 1.7 s | 3.0 s |
| ECharts showSymbol=False | 1.3 s | 242 | 358 | 1.3 s | 1.4 s | 2.6 s |
| ECharts tuned | 1.5 s | 1.5 s | 1.6 s | 2.0 s | 2.7 s | 3.8 s |
| Altair default (SVG) | 274 | 321 | 1.1 s | 5.4 s | 9.5 s | 27 s |
| Altair canvas | 256 | 388 | 1.3 s | 4.9 s | 11 s | 25 s |

**Frontend share: chart message arrival → settled (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 413 | 584 | 637 | 1.6 s | 2.3 s | 26 s |
| Plotly render_mode=webgl | 449 |  |  |  |  |  |
| Plotly render_mode=svg |  | 403 | 553 | 1.4 s | 2.0 s | 20 s |
| ECharts default (66731a35c6) | 103 | 198 | 2.1 s | 5.8 s | 9.5 s | *crash* |
| ECharts default, develop (auto large-data settings) | 173 | 252 | 284 | 1.3 s | 1.4 s | 2.8 s |
| ECharts showSymbol=False | 105 | 103 | 201 | 944 | 1.2 s | 2.3 s |
| ECharts tuned | 139 | 124 | 229 | 625 | 1.2 s | 2.3 s |
| Altair default (SVG) | 129 | 198 | 932 | 5.2 s | 9.2 s | 27 s |
| Altair canvas | 128 | 245 | 955 | 4.7 s | 11 s | 25 s |

**Update (click → settled) / long-task total during update, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 114 / 0 | 165 / 55 | 284 / 163 | 1.0 s / 817 | 2.2 s / 1.9 s | 18 s / 4.9 s |
| Plotly render_mode=webgl | 133 / 55 |  |  |  |  |  |
| Plotly render_mode=svg |  | 128 / 0 | 263 / 87 | 846 / 619 | 1.7 s / 1.4 s | 13 s / 3.9 s |
| ECharts default (66731a35c6) | 114 / 0 | 152 / 70 | 647 / 548 | 4.5 s / 4.2 s | 8.2 s / 8.0 s | *crash* |
| ECharts default, develop (auto large-data settings) | 180 / 0 | 130 / 0 | 247 / 185 | 1.2 s / 1.1 s | 2.4 s / 2.2 s | 5.4 s / 5.2 s |
| ECharts showSymbol=False | 114 / 0 | 128 / 0 | 245 / 169 | 1.1 s / 934 | 2.1 s / 1.9 s | 4.8 s / 4.5 s |
| ECharts tuned | 115 / 0 | 122 / 0 | 248 / 143 | 645 / 525 | 1.2 s / 1.0 s | 2.3 s / 2.1 s |
| Altair default (SVG) | 112 / 0 | 180 / 100 | 1.4 s / 1.3 s | 7.0 s / 6.8 s | 10 s / 10 s | 32 s / 32 s |
| Altair canvas | 128 / 0 | 180 / 98 | 1.3 s / 1.2 s | 7.4 s / 7.1 s | 10 s / 9.9 s | 30 s / 30 s |

**JS heap after GC (MB) / DOM nodes, after load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 15 / 0.4k | 19 / 0.4k | 41 / 0.4k | 141 / 0.4k | 266 / 0.4k | 519 / 0.4k |
| Plotly render_mode=webgl | 17 / 0.5k |  |  |  |  |  |
| Plotly render_mode=svg |  | 17 / 0.4k | 35 / 0.4k | 113 / 0.4k | 211 / 0.4k | 407 / 0.4k |
| ECharts default (66731a35c6) | 14 / 0.2k | 29 / 0.2k | 185 / 0.2k | 878 / 0.2k | 1,723 / 0.2k | *crash* |
| ECharts default, develop (auto large-data settings) | 17 / 0.3k | 16 / 0.3k | 31 / 0.3k | 100 / 0.3k | 186 / 0.3k | 362 / 0.3k |
| ECharts showSymbol=False | 12 / 0.2k | 13 / 0.2k | 28 / 0.2k | 94 / 0.2k | 179 / 0.2k | 351 / 0.2k |
| ECharts tuned | 14 / 0.2k | 16 / 0.2k | 31 / 0.2k | 97 / 0.2k | 182 / 0.2k | 353 / 0.2k |
| Altair default (SVG) | 14 / 0.4k | 20 / 0.4k | 81 / 0.4k | 339 / 0.4k | 662 / 0.4k | 1,306 / 0.4k |
| Altair canvas | 14 / 0.3k | 19 / 0.3k | 71 / 0.3k | 289 / 0.3k | 563 / 0.3k | 1,111 / 0.3k |

**CDP Performance.getMetrics deltas during load: Script / Layout+RecalcStyle / Task (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 380 / 12 / 457 | 457 / 16 / 635 | 417 / 14 / 672 | 609 / 15 / 1.4 s | 800 / 16 / 2.2 s | 1.7 s / 24 / 5.4 s |
| Plotly render_mode=webgl | 375 / 12 / 496 |  |  |  |  |  |
| Plotly render_mode=svg |  | 368 / 12 / 453 | 410 / 13 / 591 | 584 / 18 / 1.4 s | 725 / 16 / 1.8 s | 1.5 s / 15 / 4.1 s |
| ECharts default (66731a35c6) | 253 / 5 / 317 | 975 / 5 / 1.1 s | 2.0 s / 5 / 2.2 s | 5.7 s / 5 / 5.8 s | 9.4 s / 6 / 9.5 s | *crash* |
| ECharts default, develop (auto large-data settings) | 291 / 5 / 357 | 265 / 8 / 332 | 288 / 5 / 327 | 1.2 s / 8 / 1.3 s | 1.3 s / 6 / 1.4 s | 2.6 s / 6 / 2.7 s |
| ECharts showSymbol=False | 152 / 5 / 204 | 134 / 6 / 171 | 231 / 5 / 274 | 919 / 8 / 990 | 1.1 s / 6 / 1.2 s | 2.1 s / 5 / 2.2 s |
| ECharts tuned | 261 / 6 / 322 | 289 / 5 / 359 | 385 / 5 / 465 | 747 / 6 / 827 | 1.3 s / 6 / 1.4 s | 2.2 s / 6 / 2.4 s |
| Altair default (SVG) | 104 / 5 / 181 | 107 / 5 / 252 | 153 / 6 / 999 | 330 / 11 / 5.2 s | 469 / 16 / 9.2 s | 810 / 30 / 27 s |
| Altair canvas | 106 / 6 / 186 | 121 / 6 / 282 | 173 / 6 / 1.0 s | 319 / 6 / 4.7 s | 500 / 7 / 11 s | 818 / 6 / 25 s |

**Renderer CPU (ms) / GPU-process CPU (ms) / renderer RSS (MB), load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 652 / 24 / 200 | 921 / 77 / 209 | 961 / 66 / 254 | 1.8 s / 110 / 335 | 2.8 s / 121 / 487 | 5.7 s / 421 / 429 |
| Plotly render_mode=webgl | 712 / 47 / 204 |  |  |  |  |  |
| Plotly render_mode=svg |  | 645 / 23 / 207 | 876 / 28 / 237 | 1.9 s / 45 / 287 | 2.4 s / 53 / 558 | 4.5 s / 175 / 486 |
| ECharts default (66731a35c6) | 566 / 132 / 175 | 1.5 s / 446 / 213 | 3.1 s / 487 / 413 | 11 s / 955 / 1,227 | 20 s / 1.1 s / 2,170 | *crash* |
| ECharts default, develop (auto large-data settings) | 715 / 114 / 160 | 666 / 32 / 183 | 634 / 23 / 211 | 1.9 s / 58 / 301 | 2.1 s / 49 / 409 | 4.2 s / 94 / 600 |
| ECharts showSymbol=False | 403 / 65 / 166 | 338 / 21 / 171 | 495 / 22 / 198 | 1.4 s / 46 / 276 | 1.7 s / 34 / 426 | 3.8 s / 58 / 588 |
| ECharts tuned | 598 / 117 / 171 | 656 / 134 / 179 | 816 / 129 / 207 | 1.2 s / 143 / 306 | 2.2 s / 149 / 395 | 4.0 s / 166 / 583 |
| Altair default (SVG) | 381 / 17 / 168 | 532 / 18 / 179 | 1.5 s / 32 / 259 | 6.8 s / 129 / 588 | 14 s / 186 / 1,005 | 31 s / 410 / 1,918 |
| Altair canvas | 380 / 21 / 168 | 591 / 21 / 175 | 1.6 s / 45 / 234 | 6.3 s / 109 / 512 | 16 s / 240 / 942 | 29 s / 339 / 1,634 |

**Backend chart command (ms) / chart message size (MB), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 12 / 0.04 | 13 / 0.34 | 33 / 3.34 | 80 / 16.65 | 195 / 33.27 | 491 / 66.54 |
| Plotly render_mode=webgl | 9 / 0.04 |  |  |  |  |  |
| Plotly render_mode=svg |  | 10 / 0.34 | 33 / 3.34 | 84 / 16.65 | 203 / 33.27 | 286 / 66.54 |
| ECharts default (66731a35c6) | 1 / 0.02 | 3 / 0.16 | 5 / 1.60 | 20 / 8.00 | 40 / 16.00 | *crash* |
| ECharts default, develop (auto large-data settings) | 1 / 0.02 | 2 / 0.16 | 7 / 1.60 | 47 / 8.00 | 62 / 16.00 | 72 / 32.00 |
| ECharts showSymbol=False | 1 / 0.02 | 1 / 0.16 | 4 / 1.60 | 44 / 8.00 | 36 / 16.00 | 74 / 32.00 |
| ECharts tuned | 1 / 0.02 | 1 / 0.16 | 8 / 1.60 | 23 / 8.00 | 85 / 16.00 | 71 / 32.00 |
| Altair default (SVG) | 5 / 0.02 | 4 / 0.16 | 7 / 1.60 | 23 / 8.00 | 51 / 16.00 | 75 / 32.00 |
| Altair canvas | 4 / 0.02 | 6 / 0.16 | 17 / 1.60 | 56 / 8.00 | 112 / 16.00 | 77 / 32.00 |

**Pointer sweep: ms per mousemove ack / long-task total during 20 moves, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 16 / 0 | 16 / 0 | 16 / 0 | 39 / 506 | 1.6 s / 24 s | – / – |
| Plotly render_mode=webgl | 16 / 0 |  |  |  |  |  |
| Plotly render_mode=svg |  | 16 / 0 | 16 / 0 | 20 / 0 | 25 / 0 | 28 / 74 |
| ECharts default (66731a35c6) | 17 / 0 | 16 / 0 | 25 / 0 | 105 / 1.9 s | 227 / 4.4 s | *crash* |
| ECharts default, develop (auto large-data settings) | 17 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts showSymbol=False | 17 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts tuned | 18 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| Altair default (SVG) | 17 / 0 | 16 / 0 | 17 / 0 | 20 / 0 | 31 / 316 | 39 / 495 |
| Altair canvas | 16 / 0 | 16 / 0 | 17 / 0 | 86 / 1.5 s | 155 / 2.9 s | 306 / 5.9 s |

### Scatter chart

**Time to settled (nav → chart painted and no long task for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 572 | 578 | 825 | 1.6 s | 2.0 s | 10 s |
| Plotly render_mode=webgl | 776 |  |  |  |  |  |
| Plotly render_mode=svg |  | 938 | 4.3 s | 16 s | 41 s | 109 s |
| ECharts default (66731a35c6) | 276 | 326 | 7.8 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 618 | 326 | 326 | 526 | 746 | 1.2 s |
| ECharts tuned | 291 | 273 | 347 | 446 | 660 | 1.2 s |
| Altair default (SVG) | 275 | 409 | 1.8 s | 50 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 272 | 356 | 1.2 s | 5.2 s | 10 s | 20 s |

**Long-task total during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 359 | 382 | 489 | 955 | 1.4 s | 2.5 s |
| Plotly render_mode=webgl | 530 |  |  |  |  |  |
| Plotly render_mode=svg |  | 616 | 3.9 s | 15 s | 40 s | 107 s |
| ECharts default (66731a35c6) | 0 | 0 | 938 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 163 | 0 | 0 | 126 | 333 | 591 |
| ECharts tuned | 0 | 0 | 0 | 117 | 281 | 540 |
| Altair default (SVG) | 0 | 152 | 1.4 s | 7.6 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 0 | 128 | 973 | 4.9 s | 9.9 s | 20 s |

**Longest single long task during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 294 | 294 | 345 | 357 | 532 | 841 |
| Plotly render_mode=webgl | 345 |  |  |  |  |  |
| Plotly render_mode=svg |  | 311 | 2.8 s | 8.0 s | 20 s | 35 s |
| ECharts default (66731a35c6) | 0 | 0 | 55 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 74 | 0 | 0 | 125 | 231 | 378 |
| ECharts tuned | 0 | 0 | 0 | 117 | 193 | 361 |
| Altair default (SVG) | 0 | 152 | 1.1 s | 5.7 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 0 | 128 | 973 | 4.9 s | 9.9 s | 20 s |

**Main-thread busy during load: union of long tasks and long animation frames / longest busy stretch (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 367 / 300 | 397 / 306 | 501 / 356 | 965 / 357 | 1.5 s / 559 | 2.5 s / 942 |
| Plotly render_mode=webgl | 539 / 353 |  |  |  |  |  |
| Plotly render_mode=svg |  | 632 / 326 | 4.0 s / 3.0 s | 15 s / 11 s | 40 s / 25 s | 108 s / 52 s |
| ECharts default (66731a35c6) | 0 / 0 | 0 / 0 | 996 / 102 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 188 / 86 | 56 / 56 | 54 / 54 | 244 / 135 | 405 / 239 | 753 / 386 |
| ECharts tuned | 0 / 0 | 0 / 0 | 52 / 52 | 128 / 128 | 293 / 204 | 615 / 372 |
| Altair default (SVG) | 0 / 0 | 170 / 170 | 1.5 s / 1.1 s | 50 s / 42 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 0 / 0 | 132 / 132 | 974 / 974 | 4.9 s / 4.9 s | 9.9 s / 9.9 s | 20 s / 20 s |

**Time to first chart content painted (nav → present + 2 rAF), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 572 | 578 | 825 | 1.6 s | 2.0 s | 3.1 s |
| Plotly render_mode=webgl | 776 |  |  |  |  |  |
| Plotly render_mode=svg |  | 938 | 4.3 s | 15 s | 41 s | 90 s |
| ECharts default (66731a35c6) | 276 | 258 | 291 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 618 | 326 | 326 | 526 | 746 | 1.2 s |
| ECharts tuned | 291 | 273 | 347 | 446 | 660 | 1.2 s |
| Altair default (SVG) | 275 | 409 | 1.8 s | 50 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 272 | 356 | 1.2 s | 5.2 s | 10 s | 20 s |

**Time to visually final (settled and no canvas draws / frame gaps for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 572 | 578 | 825 | 1.6 s | 2.0 s | 10 s |
| Plotly render_mode=webgl | 776 |  |  |  |  |  |
| Plotly render_mode=svg |  | 938 | 4.3 s | 16 s | 41 s | 109 s |
| ECharts default (66731a35c6) | 1.3 s | 689 | 7.8 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 1.6 s | 690 | 404 | 890 | 1.6 s | 2.8 s |
| ECharts tuned | 1.3 s | 273 | 410 | 739 | 1.4 s | 2.8 s |
| Altair default (SVG) | 275 | 409 | 1.8 s | 52 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 272 | 356 | 1.2 s | 5.2 s | 10 s | 20 s |

**Frontend share: chart message arrival → settled (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 414 | 439 | 609 | 1.1 s | 1.6 s | 9.8 s |
| Plotly render_mode=webgl | 597 |  |  |  |  |  |
| Plotly render_mode=svg |  | 702 | 4.1 s | 16 s | 40 s | 109 s |
| ECharts default (66731a35c6) | 120 | 125 | 7.7 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 294 | 156 | 177 | 328 | 545 | 933 |
| ECharts tuned | 112 | 112 | 143 | 282 | 480 | 820 |
| Altair default (SVG) | 131 | 260 | 1.6 s | 50 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 137 | 214 | 1.1 s | 5.1 s | 10 s | 20 s |

**Update (click → settled) / long-task total during update, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 131 / 0 | 146 / 63 | 217 / 96 | 653 / 428 | 1.0 s / 709 | 2.9 s / 2.5 s |
| Plotly render_mode=webgl | 163 / 72 |  |  |  |  |  |
| Plotly render_mode=svg |  | 380 / 263 | 4.4 s / 3.9 s | 20 s / 20 s | – / – | – / – |
| ECharts default (66731a35c6) | 127 / 0 | 100 / 0 | 7.7 s / 924 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 99 / 0 | 101 / 0 | 116 / 0 | 234 / 95 | 432 / 239 | 1.1 s / 747 |
| ECharts tuned | 113 / 0 | 97 / 0 | 140 / 0 | 227 / 85 | 435 / 231 | 764 / 620 |
| Altair default (SVG) | 128 / 0 | 1.1 s / 219 | 2.1 s / 2.0 s | 29 s / 23 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 130 / 0 | 229 / 138 | 1.1 s / 999 | 5.3 s / 5.1 s | 11 s / 11 s | 25 s / 25 s |

**JS heap after GC (MB) / DOM nodes, after load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 15 / 1.4k | 18 / 0.4k | 31 / 0.4k | 90 / 0.4k | 163 / 0.4k | 305 / 0.4k |
| Plotly render_mode=webgl | 17 / 0.4k |  |  |  |  |  |
| Plotly render_mode=svg |  | 17 / 10.4k | 33 / 100.4k | 105 / 500.4k | 196 / 1,000.4k | 376 / 2,000.4k |
| ECharts default (66731a35c6) | 14 / 0.2k | 28 / 0.2k | 172 / 0.2k | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 17 / 0.3k | 31 / 0.3k | 27 / 0.3k | 78 / 0.3k | 142 / 0.3k | 274 / 0.3k |
| ECharts tuned | 13 / 0.2k | 13 / 0.2k | 24 / 0.2k | 73 / 0.2k | 135 / 0.2k | 263 / 0.2k |
| Altair default (SVG) | 14 / 1.4k | 24 / 10.4k | 130 / 100.4k | 588 / 500.4k | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 14 / 0.3k | 18 / 0.3k | 71 / 0.3k | 294 / 0.3k | 579 / 0.3k | 1,149 / 0.3k |

**CDP Performance.getMetrics deltas during load: Script / Layout+RecalcStyle / Task (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 364 / 16 / 466 | 361 / 12 / 492 | 440 / 13 / 628 | 559 / 17 / 1.1 s | 654 / 15 / 1.5 s | 842 / 14 / 2.7 s |
| Plotly render_mode=webgl | 421 / 12 / 642 |  |  |  |  |  |
| Plotly render_mode=svg |  | 395 / 54 / 762 | 626 / 557 / 4.3 s | 1.2 s / 2.5 s / 16 s | 2.4 s / 8.1 s / 42 s | 20 s / 21 s / 110 s |
| ECharts default (66731a35c6) | 258 / 5 / 317 | 250 / 4 / 306 | 7.2 s / 5 / 7.3 s | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 412 / 8 / 505 | 273 / 5 / 331 | 202 / 5 / 258 | 449 / 6 / 519 | 759 / 6 / 836 | 1.4 s / 7 / 1.5 s |
| ECharts tuned | 252 / 5 / 307 | 136 / 5 / 170 | 192 / 5 / 249 | 397 / 6 / 454 | 690 / 5 / 762 | 1.2 s / 6 / 1.3 s |
| Altair default (SVG) | 107 / 7 / 200 | 151 / 19 / 392 | 424 / 152 / 1.9 s | 2.3 s / 781 / 53 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 101 / 5 / 181 | 107 / 5 / 261 | 144 / 5 / 1.1 s | 265 / 5 / 5.1 s | 388 / 6 / 10 s | 666 / 6 / 20 s |

**Renderer CPU (ms) / GPU-process CPU (ms) / renderer RSS (MB), load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 654 / 23 / 206 | 709 / 48 / 208 | 926 / 56 / 244 | 1.6 s / 109 / 294 | 1.9 s / 120 / 405 | 2.8 s / 193 / 200 |
| Plotly render_mode=webgl | 797 / 53 / 203 |  |  |  |  |  |
| Plotly render_mode=svg |  | 1.1 s / 34 / 263 | 5.0 s / 211 / 692 | 19 s / 560 / 2,595 | 49 s / 1.5 s / 4,275 | 163 s / 3.0 s / 5,048 |
| ECharts default (66731a35c6) | 560 / 97 / 173 | 601 / 44 / 190 | 8.1 s / 283 / 350 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 1000 / 122 / 172 | 673 / 50 / 204 | 539 / 40 / 213 | 937 / 92 / 293 | 1.5 s / 162 / 377 | 2.3 s / 311 / 427 |
| ECharts tuned | 566 / 93 / 172 | 333 / 22 / 169 | 506 / 49 / 205 | 829 / 87 / 305 | 1.2 s / 165 / 329 | 2.2 s / 290 / 556 |
| Altair default (SVG) | 412 / 51 / 174 | 703 / 394 / 235 | 2.8 s / 1.3 s / 853 | 14 s / 980 / 3,077 | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 374 / 22 / 168 | 570 / 29 / 186 | 1.6 s / 97 / 272 | 6.6 s / 431 / 604 | 15 s / 789 / 1,026 | 24 s / 1.6 s / 1,841 |

**Backend chart command (ms) / chart message size (MB), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 10 / 0.03 | 10 / 0.28 | 49 / 2.73 | 90 / 13.61 | 270 / 27.20 | 266 / 54.40 |
| Plotly render_mode=webgl | 13 / 0.03 |  |  |  |  |  |
| Plotly render_mode=svg |  | 14 / 0.28 | 45 / 2.73 | 83 / 13.61 | 173 / 27.20 | 247 / 54.40 |
| ECharts default (66731a35c6) | 3 / 0.02 | 2 / 0.16 | 4 / 1.60 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 2 / 0.02 | 4 / 0.16 | 5 / 1.60 | 22 / 8.00 | 36 / 16.00 | 74 / 32.00 |
| ECharts tuned | 1 / 0.02 | 2 / 0.16 | 14 / 1.60 | 20 / 8.00 | 59 / 16.00 | 147 / 32.00 |
| Altair default (SVG) | 3 / 0.02 | 4 / 0.16 | 7 / 1.60 | 23 / 8.00 | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 4 / 0.02 | 5 / 0.16 | 7 / 1.60 | 22 / 8.00 | 41 / 16.00 | 75 / 32.00 |

**Pointer sweep: ms per mousemove ack / long-task total during 20 moves, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 18 / 0 | 22 / 54 |
| Plotly render_mode=webgl | 16 / 0 |  |  |  |  |  |
| Plotly render_mode=svg |  | 16 / 0 | 55 / 945 | 264 / 5.3 s | 699 / 14 s | 3.3 s / 54 s |
| ECharts default (66731a35c6) | 16 / 0 | 16 / 0 | 16 / 0 | *timeout (painted 444)* | *skip* |  |
| ECharts default, develop (auto large-data settings) | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts tuned | 16 / 0 | 17 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| Altair default (SVG) | 27 / 0 | 422 / 0 | 1.5 s / 20 s | 1.4 s / 16 s | *timeout (painted 25 s)* | *skip* |
| Altair canvas | 16 / 0 | 16 / 0 | 17 / 0 | 17 / 0 | 17 / 0 | 18 / 0 |

### Bar chart

**Time to settled (nav → chart painted and no long task for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 570 | 1.1 s | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 239 | 356 | 638 | 2.3 s | 5.0 s |
| ECharts default, develop (auto large-data settings) | 368 | 346 | 424 | 491 | 828 |
| ECharts tuned | 272 | 240 | 294 | 545 | 705 |
| Altair default (SVG) | 305 | 408 | 1.7 s | 9.8 s | *timeout (painted 26 s)* |
| Altair canvas | 289 | 356 | 1.4 s | 8.0 s | 19 s |

**Long-task total during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 359 | 838 | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 0 | 73 | 412 | 2.0 s | 4.6 s |
| ECharts default, develop (auto large-data settings) | 52 | 0 | 50 | 172 | 348 |
| ECharts tuned | 0 | 0 | 0 | 108 | 328 |
| Altair default (SVG) | 0 | 158 | 1.4 s | 9.1 s | *timeout (painted 26 s)* |
| Altair canvas | 0 | 131 | 1.0 s | 7.7 s | 19 s |

**Longest single long task during load (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 296 | 549 | 57 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 0 | 73 | 412 | 2.0 s | 4.5 s |
| ECharts default, develop (auto large-data settings) | 52 | 0 | 50 | 101 | 224 |
| ECharts tuned | 0 | 0 | 0 | 108 | 205 |
| Altair default (SVG) | 0 | 158 | 1.2 s | 8.3 s | *timeout (painted 26 s)* |
| Altair canvas | 0 | 131 | 1.0 s | 7.7 s | 19 s |

**Main-thread busy during load: union of long tasks and long animation frames / longest busy stretch (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 373 / 306 | 868 / 569 | 59 s / 58 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 0 / 0 | 76 / 76 | 416 / 416 | 2.0 s / 2.0 s | 4.6 s / 4.5 s |
| ECharts default, develop (auto large-data settings) | 107 / 63 | 56 / 56 | 107 / 57 | 241 / 107 | 495 / 354 |
| ECharts tuned | 0 / 0 | 0 / 0 | 0 / 0 | 115 / 115 | 348 / 210 |
| Altair default (SVG) | 0 / 0 | 174 / 174 | 1.4 s / 1.4 s | 9.5 s / 9.5 s | *timeout (painted 26 s)* |
| Altair canvas | 0 / 0 | 133 / 133 | 1.2 s / 1.0 s | 7.7 s / 7.7 s | 19 s / 19 s |

**Time to first chart content painted (nav → present + 2 rAF), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 570 | 1.1 s | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 239 | 356 | 638 | 2.3 s | 5.0 s |
| ECharts default, develop (auto large-data settings) | 368 | 346 | 424 | 491 | 828 |
| ECharts tuned | 272 | 240 | 294 | 545 | 705 |
| Altair default (SVG) | 305 | 408 | 1.7 s | 9.8 s | *timeout (painted 26 s)* |
| Altair canvas | 289 | 356 | 1.4 s | 8.0 s | 19 s |

**Time to visually final (settled and no canvas draws / frame gaps for 1 s), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 570 | 1.1 s | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 1.3 s | 356 | 638 | 2.3 s | 5.0 s |
| ECharts default, develop (auto large-data settings) | 1.4 s | 346 | 623 | 1.5 s | 3.3 s |
| ECharts tuned | 272 | 254 | 472 | 1.7 s | 3.4 s |
| Altair default (SVG) | 305 | 408 | 1.7 s | 9.8 s | *timeout (painted 26 s)* |
| Altair canvas | 289 | 356 | 1.4 s | 8.0 s | 19 s |

**Frontend share: chart message arrival → settled (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 413 | 922 | 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 100 | 151 | 493 | 2.1 s | 4.8 s |
| ECharts default, develop (auto large-data settings) | 168 | 144 | 214 | 328 | 592 |
| ECharts tuned | 113 | 108 | 130 | 281 | 510 |
| Altair default (SVG) | 147 | 257 | 1.5 s | 9.7 s | *timeout (painted 26 s)* |
| Altair canvas | 141 | 218 | 1.2 s | 7.8 s | 19 s |

**Update (click → settled) / long-task total during update, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 145 / 0 | 661 / 540 | 66 s / 65 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 98 / 0 | 130 / 56 | 496 / 374 | 2.4 s / 2.2 s | 5.0 s / 4.8 s |
| ECharts default, develop (auto large-data settings) | 148 / 0 | 98 / 0 | 140 / 0 | 276 / 156 | 484 / 327 |
| ECharts tuned | 98 / 0 | 112 / 0 | 118 / 0 | 282 / 143 | 461 / 310 |
| Altair default (SVG) | 129 / 0 | 270 / 144 | 1.6 s / 1.5 s | 15 s / 13 s | *timeout (painted 26 s)* |
| Altair canvas | 113 / 0 | 178 / 103 | 1.2 s / 1.2 s | 8.3 s / 8.2 s | 25 s / 25 s |

**JS heap after GC (MB) / DOM nodes, after load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 15 / 2.4k | 18 / 20.4k | 44 / 200.4k | *timeout* | *skip* |
| ECharts default (66731a35c6) | 13 / 0.2k | 21 / 0.2k | 109 / 0.2k | 500 / 0.2k | 992 / 0.2k |
| ECharts default, develop (auto large-data settings) | 16 / 0.3k | 15 / 0.3k | 26 / 0.3k | 72 / 0.3k | 131 / 0.3k |
| ECharts tuned | 11 / 0.2k | 12 / 0.2k | 23 / 0.2k | 67 / 0.2k | 124 / 0.2k |
| Altair default (SVG) | 14 / 1.4k | 22 / 10.4k | 108 / 100.4k | 475 / 500.4k | *timeout (painted 26 s)* |
| Altair canvas | 14 / 0.3k | 19 / 0.3k | 77 / 0.3k | 321 / 0.3k | 633 / 0.3k |

**CDP Performance.getMetrics deltas during load: Script / Layout+RecalcStyle / Task (ms), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 369 / 17 / 467 | 440 / 68 / 1.0 s | 1.1 s / 1.4 s / 59 s | *timeout* | *skip* |
| ECharts default (66731a35c6) | 207 / 5 / 256 | 176 / 6 / 221 | 516 / 5 / 557 | 2.1 s / 6 / 2.2 s | 4.7 s / 6 / 4.8 s |
| ECharts default, develop (auto large-data settings) | 258 / 6 / 315 | 150 / 6 / 192 | 202 / 6 / 264 | 381 / 6 / 480 | 696 / 6 / 829 |
| ECharts tuned | 124 / 5 / 160 | 131 / 5 / 172 | 167 / 5 / 211 | 367 / 6 / 449 | 640 / 5 / 752 |
| Altair default (SVG) | 108 / 7 / 193 | 141 / 18 / 340 | 482 / 124 / 1.9 s | 1.4 s / 620 / 11 s | *timeout (painted 26 s)* |
| Altair canvas | 104 / 5 / 179 | 109 / 5 / 268 | 145 / 5 / 1.3 s | 257 / 6 / 7.9 s | 395 / 6 / 19 s |

**Renderer CPU (ms) / GPU-process CPU (ms) / renderer RSS (MB), load, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 648 / 21 / 206 | 1.4 s / 33 / 268 | 61 s / 1.5 s / 712 | *timeout* | *skip* |
| ECharts default (66731a35c6) | 475 / 81 / 171 | 463 / 25 / 185 | 1.0 s / 51 / 313 | 3.6 s / 178 / 772 | 8.2 s / 300 / 1,340 |
| ECharts default, develop (auto large-data settings) | 591 / 79 / 183 | 399 / 24 / 158 | 577 / 44 / 209 | 851 / 97 / 322 | 1.5 s / 219 / 343 |
| ECharts tuned | 312 / 21 / 162 | 342 / 28 / 171 | 452 / 34 / 193 | 801 / 132 / 286 | 1.3 s / 240 / 410 |
| Altair default (SVG) | 384 / 22 / 170 | 644 / 26 / 212 | 2.9 s / 77 / 613 | 14 s / 409 / 2,204 | *timeout (painted 26 s)* |
| Altair canvas | 365 / 17 / 166 | 564 / 26 / 182 | 1.7 s / 71 / 287 | 9.4 s / 338 / 644 | 23 s / 679 / 954 |

**Backend chart command (ms) / chart message size (MB), median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 10 / 0.02 | 12 / 0.17 | 62 / 1.90 | *timeout* | *skip* |
| ECharts default (66731a35c6) | 2 / 0.02 | 4 / 0.16 | 4 / 1.60 | 21 / 8.00 | 37 / 16.00 |
| ECharts default, develop (auto large-data settings) | 3 / 0.02 | 5 / 0.16 | 9 / 1.60 | 19 / 8.00 | 43 / 16.00 |
| ECharts tuned | 2 / 0.02 | 1 / 0.16 | 8 / 1.60 | 43 / 8.00 | 38 / 16.00 |
| Altair default (SVG) | 5 / 0.02 | 5 / 0.16 | 9 / 1.60 | 23 / 8.00 | *timeout (painted 26 s)* |
| Altair canvas | 4 / 0.02 | 8 / 0.16 | 7 / 1.60 | 28 / 8.00 | 58 / 16.00 |

**Pointer sweep: ms per mousemove ack / long-task total during 20 moves, median**

| Library / variant | 1k | 10k | 100k | 500k | 1M |
|---|---:|---:|---:|---:|---:|
| Plotly (px default, auto) | 16 / 0 | 16 / 0 | 29 / 0 | *timeout* | *skip* |
| ECharts default (66731a35c6) | 16 / 0 | 16 / 0 | 16 / 0 | 22 / 0 | 45 / 204 |
| ECharts default, develop (auto large-data settings) | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| ECharts tuned | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 |
| Altair default (SVG) | 16 / 0 | 17 / 0 | 34 / 146 | 226 / 3.9 s | *timeout (painted 26 s)* |
| Altair canvas | 17 / 0 | 16 / 0 | 16 / 0 | 26 / 0 | 37 / 0 |

## Where the cost goes

### Timeline of one load

Every load follows the same steps: the page boots (≈190 ms on the baseline page), the script runs, the chart delta arrives over the websocket, and then the library renders. The *frontend share* tables below (chart message arrival → settled) show that the browser dominates from 10k rows on for every stack. For Plotly at 1k–10k, the fixed part is the cold plotly.js chunk: the 4.7 MB module evaluates in a ~300 ms long task on every fresh page. That is visible as a ~0.3 s long-task floor even at 1k rows, and it disappears in the warm Update path (114 ms at 1k). ECharts (2.2 MB of lazy chunks) and Altair (2.6 MB, Vega plus the shared Arrow and DataFrame chunks) show no long task at 1k.

### CPU profiles at 100k rows

These are V8 sampling profiles of one load each (headless shell, same flags), as self time per bundle in ms. `(native)` is V8 "program" plus GC, which mostly means Blink rendering work triggered from JS. Idle time is excluded. The EChartsChart chunk also contains Streamlit's ECharts glue, including the Arrow → `dataset.source` hydration.

| Config (100k rows) | settled (ms) | plotly.js | echarts/zrender | vega | apache-arrow | Streamlit/React | native |
|---|---:|---:|---:|---:|---:|---:|---:|
| Plotly line, default (WebGL) | 638 | 350 | | | | 50 | 99 |
| Plotly scatter, default (WebGL) | 541 | 286 | | | | 51 | 67 |
| Plotly scatter, SVG | 3,273 | 2,628 | | | | 52 | 527 |
| ECharts line, default | 2,477 | | 1,180 | | 13 | 61 | 830 |
| ECharts line, `lttb` | 391 | | 234 | | 13 | 54 | 138 |
| ECharts scatter, default | 8,049 | | 7,290 | | 10 | 58 | 229 |
| ECharts scatter, `large` | 294 | | 75 | | 7 | 54 | 74 |
| ECharts bar, default | 641 | | 369 | | 8 | 56 | 115 |
| ECharts bar, `large` | 259 | | 60 | | 7 | 55 | 67 |
| Altair line, SVG | 1,099 | | | 652 | 42 | 190 | 124 |
| Altair scatter, SVG | 1,932 | | | 907 | 37 | 192 | 1,065 |
| Altair scatter, canvas | 1,423 | | | 884 | 37 | 176 | 237 |
| Altair bar, SVG | 1,742 | | | 979 | 37 | 241 | 656 |
| Altair bar, canvas | 1,526 | | | 918 | 38 | 225 | 204 |

What the profiles say:

- **Arrow decoding is never the bottleneck**: 7–42 ms at 100k rows for both ECharts and Altair.
- **ECharts default line**: per-symbol drawing dominates (`fill`, `setTransform`, `_updateAndAddDisplayable` are the top functions), plus heavy GC from one zrender displayable per point.
- **ECharts default scatter**: 7.3 s inside echarts/zrender for a 0.3 s first paint. The progressive scheduler re-walks the growing display list on each frame.
- **Vega**: about two-thirds of Vega's self time is in `vega-interpreter` (65% scatter canvas, 66% bar canvas, 68% line SVG), measured by attributing samples to the interpreter's code range in the Vega chunk. The interpreter walks the expression AST per datum and allocates a function table per call (`OU` → `o.fn = Object.create(...)`). SVG adds ~0.4–0.8 s of native (DOM) time at 100k for scatter and bar, not for line.
- **Plotly SVG scatter**: one `<path>` per point; 2.6 s of plotly.js plus 0.5 s native at 100k.
- **Plotly line**: ISO datetime strings cost `dateTime2ms` ~50 ms at 100k on the client, on top of the larger payload.

### The plotly.js bar bug

A 30k-bar profile (3.4 s long task) has 2.6 s of self time in one function. It is `getZeroBarDir` in `src/traces/bar/plot.js` (plotly.js 4.1.2), called from `appendBarText` once per bar:

```js
function getZeroBarDir(cd, isHorizontal, xa, ya) {
    var hasPositive = false;
    var hasNegative = false;
    for (var i = 0; i < cd.length; i++) {   // scans *all* bars
        var s = cd[i].s;
        if (s > 0) { hasPositive = true; } else if (s < 0) { hasNegative = true; }
        if (hasPositive && hasNegative) { return 0; }   // early exit only for mixed signs
    }
    ...
}
```

`appendBarText` calls it before it checks whether the bar has any text, so every bar chart pays the cost. When all values share a sign, which covers most real bar charts, the scan never exits early and the draw is O(n²): 10k bars 1.1 s, 30k 3.4 s, 100k 59 s (66 s for the update). Mixed-sign data would exit almost immediately. The fix is to compute the direction once per trace, which belongs upstream; Streamlit could also carry it as a `yarn patch` of plotly.js. The regression came with plotly/plotly.js#7872 (v4.0.0), and v3.7.0 draws 60k bars in 0.3 s versus 3.7 s in v4.2.0. It is reported upstream as [plotly/plotly.js#8157](https://github.com/plotly/plotly.js/issues/8157).

## Side experiments

### Renderer accessibility on (CDP `Accessibility.enable`)

This is one repetition per config, in the same headless shell, compared with the main-run median. Accessibility here is what a screen reader, or any macOS app that queries the accessibility APIs, turns on.

| Chart | Library / variant | rows | settled, AX off | settled, AX on | ratio | long tasks AX off → on |
|---|---|---:|---:|---:|---:|---:|
| bar | altair canvas | 10,000 | 356 | 408 | 1.1× | 131 → 141 |
| bar | altair canvas | 100,000 | 1.4 s | 1.6 s | 1.1× | 1.0 s → 1.2 s |
| bar | altair default | 10,000 | 408 | 7.2 s | 17.6× | 158 → 7.0 s |
| bar | altair default | 100,000 | 1.7 s | 1.9 s | 1.2× | 1.4 s → 1.5 s |
| bar | echarts default | 10,000 | 356 | 273 | 0.8× | 73 → 69 |
| bar | echarts default | 100,000 | 638 | 1.0 s | 1.6× | 412 → 574 |
| bar | echarts tuned | 10,000 | 240 | 239 | 1.0× | 0 → 0 |
| bar | echarts tuned | 100,000 | 294 | 379 | 1.3× | 0 → 0 |
| bar | plotly default | 10,000 | 1.1 s | 1.2 s | 1.1× | 838 → 918 |
| bar | plotly default | 100,000 | 59.0 s | 34.7 s | 0.6× | 58.6 s → 34.5 s |
| line | altair canvas | 10,000 | 388 | 371 | 1.0× | 140 → 127 |
| line | altair canvas | 100,000 | 1.3 s | 1.2 s | 0.9× | 867 → 885 |
| line | altair default | 10,000 | 321 | 355 | 1.1× | 119 → 124 |
| line | altair default | 100,000 | 1.1 s | 3.0 s | 2.8× | 842 → 1.5 s |
| line | echarts default | 10,000 | 332 | 330 | 1.0× | 91 → 88 |
| line | echarts default | 100,000 | 2.3 s | 2.3 s | 1.0× | 2.0 s → 1.9 s |
| line | echarts nosym | 10,000 | 242 | 322 | 1.3× | 0 → 0 |
| line | echarts nosym | 100,000 | 358 | 388 | 1.1× | 136 → 146 |
| line | echarts tuned | 10,000 | 290 | 359 | 1.2× | 0 → 50 |
| line | echarts tuned | 100,000 | 379 | 375 | 1.0× | 149 → 148 |
| line | plotly default | 10,000 | 739 | 660 | 0.9× | 515 → 396 |
| line | plotly default | 100,000 | 935 | 849 | 0.9× | 512 → 505 |
| line | plotly svg | 10,000 | 543 | 589 | 1.1× | 295 → 354 |
| line | plotly svg | 100,000 | 753 | 761 | 1.0× | 405 → 389 |
| scatter | altair canvas | 10,000 | 356 | 422 | 1.2× | 128 → 144 |
| scatter | altair canvas | 100,000 | 1.2 s | 2.5 s | 2.0× | 973 → 1.5 s |
| scatter | altair default | 10,000 | 409 | 7.1 s | 17.5× | 152 → 6.9 s |
| scatter | altair default | 100,000 | 1.8 s | 14.7 s | 8.3× | 1.4 s → 2.1 s |
| scatter | echarts default | 10,000 | 326 | 311 | 1.0× | 0 → 0 |
| scatter | echarts default | 100,000 | 7.8 s | 6.5 s | 0.8× | 938 → 178 |
| scatter | echarts tuned | 10,000 | 273 | 238 | 0.9× | 0 → 0 |
| scatter | echarts tuned | 100,000 | 347 | 664 | 1.9× | 0 → 112 |
| scatter | plotly default | 10,000 | 578 | 638 | 1.1× | 382 → 410 |
| scatter | plotly default | 100,000 | 825 | 705 | 0.9× | 489 → 446 |
| scatter | plotly svg | 10,000 | 938 | 994 | 1.1× | 616 → 620 |
| scatter | plotly svg | 100,000 | 4.3 s | 8.7 s | 2.0× | 3.9 s → 6.6 s |

Vega SVG is the outlier: 17–18× at 10k marks for scatter and bar, and 8× for scatter at 100k. Vega-Lite gives every mark `role="graphics-symbol"` plus an `aria-label` description, so each mark becomes an accessibility node. Plotly's SVG marks carry no ARIA, and canvas renderers expose a single element, so they stay within noise (1.0–2.0×, with one repetition). Two oddities are unexplained: the Altair SVG bar chart at 100k was barely affected (1.2×) while 10k was 18× slower, and Plotly bar 100k was faster with accessibility on (59 s → 35 s), which is within that config's huge variance.

### Vega-Lite `config.aria = False`

`chart.configure(aria=False)` stops Vega-Lite from generating the per-mark description encoding, which is also an interpreted per-datum expression. Values are time to settled / long-task total, median of 2 repetitions:

| Chart | rows | default (SVG) | noaria (SVG) | canvas | canvas_noaria |
|---|---:|---:|---:|---:|---:|
| bar | 10,000 | 408 / 148 | 543 / 120 | 400 / 134 | 373 / 114 |
| bar | 100,000 | 2.0 s / 1.7 s | 1.4 s / 1.1 s | 1.4 s / 1.1 s | 1.3 s / 906 |
| bar | 500,000 | 10.0 s / 9.2 s | 8.6 s / 7.8 s | 8.0 s / 7.7 s | 7.0 s / 6.7 s |
| line | 10,000 | 348 / 122 | 379 / 106 | 416 / 126 | 383 / 108 |
| line | 100,000 | 1.1 s / 861 | 981 / 700 | 1.2 s / 880 | 973 / 666 |
| line | 500,000 | 4.8 s / 4.5 s | 3.9 s / 3.5 s | 4.6 s / 4.2 s | 3.7 s / 3.3 s |
| scatter | 10,000 | 772 / 158 | 812 / 128 | 382 / 132 | 384 / 110 |
| scatter | 100,000 | 1.9 s / 1.4 s | 1.8 s / 1.3 s | 1.3 s / 1.0 s | 1.0 s / 774 |
| scatter | 500,000 | 60.3 s / 7.9 s | 56.7 s / 7.4 s | 5.7 s / 5.3 s | 4.4 s / 4.1 s |

Expect 10–30% at 100k–500k; canvas without aria is the fastest Altair setup (scatter 500k: 5.7 s → 4.4 s). At 500k, the SVG scatter's post-paint jank dominates whatever aria does.

### Altair update path: rebuild vs. data swap (and a stale-chart bug)

> **Status:** #17793 (on `develop`) redraws same-shape Vega data and swaps Altair data into the existing view. The measurements below are from `66731a35c6`, before that change.

An Altair rerun with new data takes about as long as the first render, because the chart rebuilds from scratch. Streamlit names each Altair dataset by a hash of its contents (`_to_arrow_dataset` in `vega_charts.py`). New data therefore changes `data.name` in the spec, which changes the frontend's structural spec key (`baseSpecKey`), and `createView` rebuilds the Vega view. The cheaper `updateView` path, which swaps rows into the existing view with `view.data(...)`, is only reachable when the spec stays the same. That happens with `st.vega_lite_chart(df, spec)`, where the frame travels as the unnamed default dataset.

**Bug: that swap path skips same-shape data.** `updateData` (in `useVegaEmbed.ts`) compares `Quiver.hash`, and `Quiver.hash` (in `Quiver.ts`) only combines dimensions, byte size, and column names, not values. A rerun with new values of the same shape and byte size, such as a new random seed or a different day's numbers, never reaches `view.data(...)`, and the chart keeps showing the old data. A minimal app reproduces it (same-shape `st.vega_lite_chart` data after a widget change; before/after screenshots identical). It is the `stale_vega_repro_app.py` / `stale_vega_repro_verify.py` pair in the harness reference.

**What the swap would save.** To time the swap path despite the bug, the `vldata_shape*` variants drop one row on Update, so the Quiver key changes. Values are click → settled / long-task total, median of 2 repetitions:

| Chart | rows | Re-embed, SVG | Data swap, SVG | Re-embed, canvas | Data swap, canvas |
|---|---:|---:|---:|---:|---:|
| line | 10,000 | 0.18 s / 0.10 s | 0.13 s / 0.07 s | 0.17 s / 0.10 s | 0.14 s / 0.06 s |
| line | 100,000 | 1.39 s / 1.28 s | 0.96 s / 0.88 s | 1.33 s / 1.21 s | 0.95 s / 0.87 s |
| line | 500,000 | 6.40 s / 6.27 s | 4.61 s / 4.46 s | 6.38 s / 6.27 s | 4.48 s / 4.37 s |
| scatter | 10,000 | 1.22 s / 0.17 s | 1.17 s / 0.14 s | 0.25 s / 0.16 s | 0.16 s / 0.10 s |
| scatter | 100,000 | 9.55 s / 9.40 s | 8.59 s / 8.44 s | 1.05 s / 0.96 s | 0.66 s / 0.58 s |
| scatter | 500,000 | 45.53 s / 38.92 s | 19.95 s / 17.40 s | 5.42 s / 5.31 s | 3.41 s / 3.31 s |
| bar | 10,000 | 0.21 s / 0.12 s | 0.18 s / 0.09 s | 0.20 s / 0.11 s | 0.15 s / 0.07 s |
| bar | 100,000 | 1.64 s / 1.48 s | 1.30 s / 1.15 s | 1.23 s / 1.15 s | 0.86 s / 0.79 s |
| bar | 500,000 | 16.53 s / 13.64 s | 12.52 s / 10.03 s | 8.65 s / 8.53 s | 5.88 s / 5.76 s |

Swapping data saves 25–40%. The rest is Vega re-running its dataflow over every row through `vega-interpreter`, so the larger lever for updates is the same as for first renders: compiled expressions where CSP allows, which the #17788 spike measured at 2–4×.

**Reruns that don't change the data are free.** In those reruns the spec and the data key stay the same, so the view is kept and `updateData` skips the swap. Measured at 100k rows (median of 3, `unrelated_rerun.py`): a rerun from an unrelated button produced no long tasks and no redraw for Altair line, scatter, and bar, ECharts, and Plotly. A data-changing Update on the same pages took 1.0–1.3 s for Altair and 0.3–0.75 s for ECharts and Plotly. The update-cost advice therefore only applies to charts whose data changes often.

### Lazy-loading the "Show data" grid (prototype on `develop`)

`ReadOnlyGrid` (and through it the DataFrame chunk and its dependencies) is imported statically by both chart components but rendered only after "Show data" is clicked. A local prototype replaced both imports with `React.lazy(() => import(".../ReadOnlyGrid"))` and wrapped the grid in `<Suspense fallback={null}>`. Cold loads, default variants, 3 repetitions each, same `develop` build with and without the change:

| Config | lazy JS (MB) | present (ms) | settled (ms) | long tasks (ms) |
|---|---:|---:|---:|---:|
| altair bar 1,000 | 2.57 → 1.06 | 291 → 534 | 291 → 534 | 0 → 0 |
| altair bar 10,000 | 2.57 → 1.06 | 322 → 288 | 322 → 288 | 110 → 108 |
| altair line 1,000 | 2.57 → 1.06 | 289 → 308 | 289 → 308 | 0 → 0 |
| altair line 10,000 | 2.57 → 1.06 | 321 → 358 | 321 → 358 | 102 → 115 |
| altair scatter 1,000 | 2.57 → 1.06 | 324 → 255 | 324 → 255 | 0 → 0 |
| altair scatter 10,000 | 2.57 → 1.06 | 339 → 324 | 339 → 324 | 110 → 110 |
| echarts bar 1,000 | 3.71 → 2.21 | 345 → 264 | 345 → 264 | 0 → 0 |
| echarts bar 10,000 | 3.71 → 2.21 | 289 → 239 | 289 → 239 | 0 → 0 |
| echarts line 1,000 | 3.71 → 2.21 | 291 → 255 | 291 → 255 | 0 → 0 |
| echarts line 10,000 | 3.71 → 2.21 | 289 → 355 | 289 → 355 | 0 → 0 |
| echarts scatter 1,000 | 3.71 → 2.21 | 290 → 257 | 290 → 257 | 0 → 0 |
| echarts scatter 10,000 | 3.71 → 2.21 | 323 → 258 | 323 → 258 | 0 → 0 |

The bytes are the solid result: 1.5 MB less JS per cold chart page for both libraries, plus 2–3 MB less JS heap, 10–20 ms less script time, and up to ~80 ms less renderer CPU (`compare_builds.py` and the raw data have the details). First-paint differences are within noise on this machine. "Show data" still opened the grid and "Show chart" returned to the chart for both (`show_data_check.py`); the grid chunk was requested only on that click.

### Is the permanent rAF loop to blame for huge-SVG jank?

The harness keeps a `requestAnimationFrame` loop running, so the browser renders a frame every vsync. Rerunning the large Altair SVG configs with the loop replaced by a 50 ms timer (`--noraf`) changed nothing qualitatively. Scatter 500k painted at 57 s with 8 s of long tasks, and scatter and bar at 1M still kept the main thread busy (108–116 s of long tasks in 120 s) after painting at ~25 s. The post-paint frames cost 70–100 ms each because of the size of the SVG, not because of the instrumentation.

## Suggestions for Streamlit

Ordered by expected impact per effort. None are implemented; each needs its own verification.

1. **plotly.js bar: fix the O(n²) `getZeroBarDir` call** (upstream PR; optionally a `yarn patch` in `frontend/`). It turns 100k-bar charts from 59 s into what should be ~1 s of SVG work. Until then, docs should not suggest `px.bar` above a few thousand bars.
2. **(Implemented in #17788, thresholds adjusted: scatter > 20k, bar > 2k.) ECharts: large-data defaults in the frontend option preprocessing**, applied only when the author did not set the option:
   - Scatter and bar series with a `dataset.source` (or `data`) above ECharts' `largeThreshold`: set `large: true`. Measured: scatter 100k 7.8 s → 0.35 s, bar 1M 5.0 s → 0.7 s, and default scatter ≥ 500k from "never" to < 1 s. `large` mode drops per-item styles and labels, so skip it when `series.data` items carry `itemStyle`/`label`, or when the chart has selections enabled (needs checking).
   - Line series above ~2,000 points on a time/value axis: `showSymbol: false`, extending what ECharts' own `showAllSymbol: "auto"` does for category axes. Measured: line 100k 2.3 s → 0.36 s, line 1M 9.7 s → 1.4 s, heap 1.7 GB → 180 MB, and 2M no longer crashes. `sampling: "lttb"` gives the same speed but changes the drawn data, so it is better documented than defaulted.
   - The `developing-with-streamlit` skill and the `st.echarts_chart` docstring could recommend both settings for data above ~10k points.
3. **Altair/Vega: evaluate compiled expressions where CSP allows.** Two-thirds of Vega's self time at 100k rows goes to `vega-interpreter`. A config option, or a runtime check for `unsafe-eval`, could switch to Vega's default code generation. The speedup is unmeasured because it needs a frontend build; it is the biggest lever for Altair at 100k+.
4. **(Implemented in #17788: canvas above 2,000 per-row marks, `config.mark.aria = false` above 5,000 rows.) Altair: renderer and ARIA defaults for large data.** Switching to the canvas renderer above ~10k marks (`usermeta.embedOptions.renderer` is already plumbed through) avoids the SVG pointer-move latency (0.4 s per move at 10k scatter points, 1.5 s at 100k) and the 17× accessibility multiplier. Setting `config.aria = false` above some mark count saves another 10–30%; the chart-level `alt` text still names the chart. Both change output (crisp SVG export, per-mark ARIA), so they need product sign-off.
5. **Guidance: ceilings in docs and skills.** "Altair ≲ 100k rows, Plotly WebGL ≲ 1M (line/scatter), Plotly bar ≲ 10k, ECharts with `large`/`lttb` ≲ 2M" is a rule of thumb this data supports. It also says *why* pre-aggregation wins: at 1M rows every stack spends seconds in the browser, while the Python side is milliseconds.
6. **Plotly payload: datetime x as ISO strings** (33 MB at 1M rows vs 16 MB of Arrow). plotly.py base64-encodes numeric arrays but not datetimes. Converting datetime64 columns to epoch-ms typed arrays on the date axis would halve the payload and remove the client's `dateTime2ms` parsing. This is low priority, because transport is not the bottleneck on localhost.
7. **Plotly hover at 1M+ WebGL points** costs 1.6 s per pointer move on a line chart (hover search). Docs could mention `hovermode=False` or aggregation for very large WebGL traces.
8. **ECharts Arrow hydration** (row objects plus ISO strings for datetimes) costs only ~10–60 ms at 100k rows, so it is not worth optimizing before the defaults above.
9. **Lazy-load the chart "Show data" grid.** Both `EChartsChart.tsx` (since #17708) and `ArrowVegaLiteChart.tsx` import `ReadOnlyGrid` statically, although it only renders after a click. A `React.lazy` + `Suspense` prototype cut the lazy JS of a cold chart page by 1.5 MB (ECharts 3.71 → 2.21 MB, Altair 2.57 → 1.06 MB), with "Show data" still working; see the side experiment below.

## Automatic large-data defaults vs. developer choice

> **Status:** #17788 shipped the ECharts and Vega defaults from this section, with thresholds adjusted after new measurements: ECharts `large` above 20k scatter points / 2k bars, `showSymbol: false` above 2k line points, Vega canvas above 2k per-row marks, and `config.mark.aria = false` above 5k rows. The "ECharts default on develop" rows in the results measure that implementation.

The suggestions above raise a policy question: which optimizations should Streamlit switch on by itself at some data size, and which should stay with the app author?

**Rule of thumb.** Apply an optimization automatically only when all three of these hold:

1. **The author left the option unset.** An explicit setting always wins, and doubles as the opt-out.
2. **The output is visually equivalent at that density.** The chart shows the same data and looks the same, so no data is dropped, resampled, or restyled.
3. **The trigger sits where the default is already unusable or visually meaningless.** Small charts keep today's behavior exactly.

Implement these in the frontend: the row count is known there from the Arrow dataset, and presentation logic belongs there anyway. Document each one in the command's docstring and guard it with e2e snapshots.

**Worth applying automatically** (when the author hasn't set the option):

| Change | Trigger | Measured gain | Why it is safe / what to check |
|---|---|---|---|
| ECharts `large: true` on scatter and bar series | Always set it; ECharts only switches to large mode above its own `largeThreshold` (2,000 scatter, 400 bar), so small charts are unchanged | Scatter 100k: 7.8 s → 0.35 s; scatter 500k: never settles → 0.45 s; bar 1M: 5.0 s → 0.7 s | Symbols keep their shape, size, and color. Large mode drops per-item styles, labels, and per-item emphasis, so skip it when `series.data` items carry `itemStyle` / `label`. Interaction with `selectedMode` and brush selections still needs checking |
| ECharts `showSymbol: false` on line series | > ~2,000 points on a time or value axis (matches ECharts' `animationThreshold`) | Line 100k: 2.3 s → 0.36 s; 1M: 9.7 s → 1.4 s, heap 1.7 GB → 180 MB; 2M: renderer crash → 2.6 s | At that density the symbols are an overlapping band, not readable markers. ECharts already hides them automatically on category axes (`showAllSymbol: "auto"`) |
| Altair/Vega canvas renderer for point, rect/bar, tick, and similar per-datum marks | > ~5k marks. Not needed for line and area, which draw one path either way | Pointer move: 0.4 s → 16 ms at 10k points, 1.5 s → 17 ms at 100k; avoids the ~17× accessibility-mode slowdown; load time −10–30% from ~100k | Output becomes raster: the export is no longer vector, and per-mark ARIA labels disappear. Needs product sign-off |
| Vega-Lite `config.aria = false` (per-mark descriptions) | > ~1–5k marks | −10–30% at 100k–500k rows | Thousands of per-point screen-reader labels are noise. The chart-level `alt` text still names the chart |

**Not tied to a row count, but worth doing:**

- **Patch the plotly.js bar bug** (`getZeroBarDir` called per bar). Send the fix upstream and carry it as a `yarn patch` meanwhile. 100k bars should go from 59 s to about a second.
- **Let Vega compile expressions when the page's CSP allows `unsafe-eval`**, keeping the interpreter as the fallback. This is likely the largest Altair win at 100k+ rows (two-thirds of Vega's JS time), but it is unmeasured and needs a security review.

**Leave to the developer, and document instead:**

- **ECharts `sampling: "lttb"`** changes which points are drawn and which ones tooltips snap to; `showSymbol: false` captures most of the gain without that.
- **Aggregation, binning, and row caps** silently change or drop data.
- **Disabling Plotly hover on huge WebGL traces** would remove behavior people rely on, even though a hover move costs 1.6 s per mouse event at 1M line points.
- **Switching libraries** (for example `px.bar` at 100k bars to ECharts or pre-aggregated data) belongs in docs and the embedded `developing-with-streamlit` skill. Rough ceilings from this benchmark: Altair ≲ 100k rows, Plotly WebGL ≲ 1M (line and scatter), Plotly bar ≲ 10k, ECharts with `large` / `lttb` ≲ 2M.

The thresholds above come from one noisy machine. Re-measure them on the implementation PRs; the four row-triggered defaults are independent, small frontend changes.

## Learnings about measuring this

- **Long tasks miss rendering stalls.** For SVG-heavy charts, multi-second frames show up as long animation frames (LoAF) and rAF gaps but not as `longtask` entries. The *settled* time therefore uses the end of the last long task or LoAF, and the *busy* metric is their union. Reporting only long-task totals would understate Vega SVG and ECharts progressive costs.
- **"Main thread quiet" is not "chart done".** ECharts entry animations (~1 s) and progressive rendering keep drawing in short frames. The harness detects draw calls by wrapping a few canvas/WebGL methods behind a flag, with no measurable overhead, and reports *final* separately.
- **Environment traps**: macOS proxy auto-detection (+1.3 s per fresh context; `--no-proxy-server`), macOS assistive-tech clients switching full Chromium into screen-reader accessibility mode mid-run (use `chromium-headless-shell`), SwiftShader as the default headless WebGL (`--use-angle=metal`), and the GPU process occasionally losing WebGL after very heavy pages (probe before each load and restart the browser).
- **A shared machine needs a load gate and a retry.** One transient WebGL failure and one 7 s accessibility stall would otherwise have been reported as library ceilings.
- **Profiles explain the outliers that timings only show**: both the plotly.js bar bug and the Vega interpreter share came out of 30 s of CPU profiling, not from more timing runs.

## Caveats

- **Two builds.** The "ECharts default on develop" rows were measured on 2026-11-03 against a newer build. Everything else, including the ECharts tuned rows used for comparison, comes from `66731a35c6` on 2026-10-30. Chart library versions and the harness are identical, but machine load differed between the two days.
- **One machine, shared.** Apple M4 with other agent sessions running: median load average 6.8, spikes to 38. Medians of three randomized repetitions absorb most of it, but sub-second numbers can be off by ±30%, and 22 of 91 configs varied by more than 1.5× between repetitions. Absolute times on a quiet desktop are probably lower; rankings and growth curves are what to trust.
- **Headless shell, not Chrome.** `chromium-headless-shell` 156 with hardware Metal WebGL runs the same Blink/V8/cc/viz code as Chrome but has no browser UI and no macOS accessibility bridge. Frame production is 60 Hz (measured 45–60 fps including long frames), so ECharts' progressive rendering, which is frame-bound, would finish sooner on a 120 Hz display.
- **Cold page loads.** Every initial load downloads and compiles the library chunk (Plotly 4.7 MB, ECharts 2.2 MB, Altair 2.6 MB of lazy JS). A second chart of the same library on a page, or a rerun, does not pay that again; the Update columns show the warm cost.
- **Localhost transport.** Message sizes are reported, but the network is effectively free here. On a real network, Plotly's 1.7–2× larger payloads would matter more.
- **What "settled" and "final" cannot see.** Both are based on main-thread signals and canvas/WebGL draw calls. GPU raster and compositor work that never blocks the main thread is not measured, beyond GPU-process CPU time.
- **Hover is only a proxy.** The pointer sweep measures input acknowledgement latency and long tasks for 20 moves. It does not check tooltip contents, and only Plotly shows a tooltip by default. ECharts would need `tooltip`, Altair a `tooltip` encoding. Wheel-zoom frame times were not measured: none of the three default configs zooms on the wheel (Plotly `scrollZoom` is off; no ECharts `dataZoom`; Altair is not `.interactive()`).
- **WebGL loss.** Chromium's GPU process sometimes lost WebGL after very heavy pages: a scratch page then reported `no webgl`, and a Plotly WebGL chart drew nothing while the main thread sat idle. Two loads hit this before the harness started probing WebGL before every load. They are labeled `webgl-lost` and excluded from the statistics: Plotly line 500k in rep 1 (it passed on retry) and Plotly WebGL scatter 1k in rep 2 (so that config has 2 runs). Real dashboards with many WebGL charts can hit the same browser limit; that was not measured.
- **Accessibility and aria experiments are small**: one repetition (accessibility) and two repetitions (aria) per config.
- **Data shape matters**: two numeric columns (one datetime for line). Wider frames, categorical colors, or many series change every number, and the plotly.js bar bug disappears for mixed-sign data.
- **Not measured**: Firefox/Safari, multiple charts per page, `st.line_chart`-style convenience commands, pyecharts, or memory of the GPU process.

## Files

- [2026-10-30-chart-rendering-performance-harness.md](2026-10-30-chart-rendering-performance-harness.md): every script used here, embedded verbatim, plus `summary.csv` (medians with min/max per config). The wiki only accepts Markdown under `references/`, so the code is inlined there. Copy the scripts into `work-tmp/chart-perf/` of a Streamlit checkout to rerun.
- The raw per-load JSON lines (293 main-run loads plus the side experiments, with the raw long-task and LoAF lists), `runs.csv`, `summary.csv`, `side-experiments.csv`, the figure, and the scripts as plain files are in [`pull-requests/17769/chart-rendering-benchmark/`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/chart-rendering-benchmark/README.md). `analyze.py` regenerates every table in this document from the raw files.

Reproduce (from a Streamlit checkout with a production frontend build in `lib/streamlit/static`, run from the repo root):

```bash
uv run python work-tmp/chart-perf/harness.py --reps 3 --out work-tmp/chart-perf/results/raw.jsonl   # main matrix (~3 h on a busy M4)
uv run python work-tmp/chart-perf/harness.py --ax --sizes 10000 100000 --reps 1 --no-hover --out work-tmp/chart-perf/results/ax.jsonl
uv run python work-tmp/chart-perf/harness.py --libs altair --variants default noaria canvas canvas_noaria --sizes 10000 100000 500000 --reps 2 --no-hover --out work-tmp/chart-perf/results/aria.jsonl
uv run python work-tmp/chart-perf/analyze.py work-tmp/chart-perf/results/raw.jsonl
uv run python work-tmp/chart-perf/run_profiles.py 100000
```
