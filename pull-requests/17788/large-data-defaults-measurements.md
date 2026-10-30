# Large-data chart defaults: measurements and threshold choices

> Agent-generated (2026-10-30), not human-reviewed. Companion to [Chart rendering performance in the browser](../../references/2026-10-30-chart-rendering-performance.md). Same harness ([source](../../references/2026-10-30-chart-rendering-performance-harness.md)), same machine (Apple M4, shared with other agent sessions, load gate 8), `chromium-headless-shell` 156 with Metal WebGL, production frontend build. Medians of 2 cold loads per config. Sub-second numbers are noisy by about ±30%.

## What changed

Applied in the frontend, only when the author did not set the option:

| Library | Default | Trigger |
|---|---|---|
| ECharts scatter | `large: true` | > 20,000 points |
| ECharts bar | `large: true` | > 2,000 bars (ECharts' default `animationThreshold`) |
| ECharts line | `showSymbol: false` | > 2,000 points on value/time axes |
| Vega-Lite | `usermeta.embedOptions.renderer = "canvas"` | > 2,000 per-datum marks (point, circle, square, bar, rect, tick, rule, text) |
| Vega-Lite | `config.mark.aria = false` | marks draw > 5,000 rows (lines and areas included) |

Skip conditions are in the code comments. In short: ECharts skips selections, `visualMap`, decals, per-item styles, labels, gradient fills, `emphasis`/`select`/`blur`, polar or bordered/rounded bars, small/rotated/image/hollow scatter symbols, and (lines) item tooltips, `dataZoom` or a toolbox zoom, `sampling`, an explicit `symbol` or `symbolSize`, and empty values without `connectNulls` (a point between two gaps is drawn only as a symbol). Vega-Lite counts only views whose rows are known and row-preserving (no aggregate, filter, sample, density, …).

## Threshold choices (and where they differ from the brief)

### ECharts scatter: more than 20,000, not ECharts' 2,000

Large mode draws up to 10,000 points as **one path**. Overlapping semi-transparent symbols (ECharts' default `opacity: 0.8`) then no longer darken each other, so the dense core of a point cloud gets lighter. Screenshot diffs, default vs `large: true`, same data:

| points | pixels changed | pixels changed > 32 levels | mean diff |
|---:|---:|---:|---:|
| 2,000 | 14.2% | 7.3% | 3.91 |
| 5,000 | 21.2% | 14.3% | 6.39 |
| 10,000 | 21.3% | 0.64% | 1.95 |
| 20,000 | 18.5% | 0.24% | 0.79 |
| 50,000 | 6.1% | 0.04% | 0.25 |
| 100,000 | 6.1% | 0.76% | 1.18 |

Side by side, default on the left and `large: true` on the right, center crops: [5k points](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17788/echarts-scatter-5k-default-vs-large.png), [20k points](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17788/echarts-scatter-20k-default-vs-large.png). For lines, default vs. `showSymbol: false` at [5k points](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17788/echarts-line-5k-default-vs-no-symbols.png).

From 10,000 points large mode renders progressively and starts a new path every 10,000 points, so from 20,000 the overlaps darken again across paths. Below 20,000 there is little to gain anyway. With the default, the chart only finishes drawing ("final") after 0.62 s at 10k, 1.0 s at 20k, 2.5 s at 50k, and 7.2 s at 100k. With large mode it finishes in 0.26–0.34 s at all of those sizes.

### ECharts bar: more than 2,000, not ECharts' 400

At 400–2,000 bars, large mode only removed ECharts' entry animation ("final" 1.27 s → 0.25 s), with no gain in settled time (≈ 250–280 ms either way). ECharts already turns animation off above `animationThreshold` (2,000 by default), so bars wait for that count. The bar rows at 400–2,000 in the table below were measured with an earlier 400 threshold. With the final threshold, those charts are pixel-identical to before.

### Vega-Lite canvas: more than 2,000, not 5,000

SVG pointer-move latency for an Altair scatter of overlapping points (ms per mousemove acknowledgment; 16 ms is one frame):

| points | SVG | canvas |
|---:|---:|---:|
| 1,000 | 26 | – |
| 2,000 | 69 | 16 |
| 5,000 | 230 | 16 |
| 10,000 | 436 | 16 |
| 100,000 | 944 | 17 |

The Update rerun is 2–5× faster on canvas from 2,000 marks (5k: 595 → 138 ms; 10k: 1.1 s → 173 ms). Bars of SVG rects stay at 16 ms per move up to 10k, but they share the accessibility-mode cost (17× at 10k, from the main report), so one threshold covers both. Canvas output matches SVG: mean pixel diff 0.25 for a 5k scatter (anti-aliasing), 0.00 for a 5k bar.

### Vega-Lite ARIA: `config.mark.aria = false`, not `config.aria = false`

`config.aria = false` also hides axes and legends from assistive technology. `config.mark.aria = false` drops only the per-mark descriptions, which is where the cost is (Vega-Lite's `aria()` encoder returns early for marks with `aria: false`, so no per-datum description expression is built). An author's mark-level `aria`, a `description` channel, or `config.aria` / `config.mark.aria` keep the default off. At 10k rows the saving is 10–25% of long-task time (bar 136 → 109 ms, line 115 → 98 ms), so the threshold stays at 5,000. The `aria-label` from `alt` / `description` is set by vega-view on the container and is unaffected; the e2e test checks it.

## Before → after (default code, nothing set by the author)

Settled = chart painted and main thread quiet for 1 s. Final = also no canvas draws or long frames for 1 s (ECharts progressive rendering and animations). "–" = not measured in this session; values marked † are from the main report (timeouts/crashes there).

**ECharts**

| chart | rows | settled before → after | final before → after | heap MB | update |
|---|---:|---|---|---|---|
| line | 10k | 442 → 271 ms | 1.6 s → 271 ms | 32 → 16 | 122 → 97 ms |
| line | 100k | 2.4 s → 379 ms | 2.4 s → 379 ms | 189 → 31 | 621 → 221 ms |
| line | 1M | 8.7 s → 1.4 s | 8.7 s → 1.4 s | 1,730 → 186 | 7.1 → 2.0 s |
| line | 2M | crash † → 2.6 s | crash † → 2.6 s | – → 362 | – → 4.6 s |
| scatter | 20k | 257 → 257 ms | 1.0 s → 263 ms | 47 → 17 | 105 → 103 ms |
| scatter | 100k | 308 → 286 ms | 7.2 s → 337 ms | 175 → 27 | 7.5 s → 119 ms |
| scatter | 500k | timeout † → 423 ms | timeout † → 788 ms | – → 78 | – → 223 ms |
| scatter | 2M | – → 1.2 s | – → 2.7 s | – → 274 | – → 751 ms |
| bar | 10k | 297 → 238 ms | 297 → 254 ms | 24 → 15 | 120 → 96 ms |
| bar | 100k | 630 → 280 ms | 630 → 488 ms | 113 → 26 | 445 → 132 ms |
| bar | 1M | 4.5 s → 661 ms | 4.5 s → 2.5 s | 999 → 131 | 4.4 s → 401 ms |

**Altair (`st.altair_chart`)**

| chart | rows | settled before → after | ms per pointer move | heap MB | update |
|---|---:|---|---|---|---|
| scatter | 5k | 322 → 297 ms | 230 → 16 | 17 → 16 | 595 → 138 ms |
| scatter | 10k | 357 → 296 ms | 436 → 18 | 24 → 17 | 1.1 s → 173 ms |
| scatter | 100k | 1.7 s → 1.0 s | 944 → 17 | 130 → 61 | 1.9 s → 855 ms |
| scatter | 500k | 50 s † → 4.0 s | 1.4 s † → 16 | 588 † → 246 | 29 s † → 4.5 s |
| scatter | 1M | timeout † → 7.6 s | – → 16 | – → 483 | – → 8.8 s |
| bar | 100k | 1.6 s → 1.0 s | 32 → 17 | 108 → 71 | 1.5 s → 963 ms |
| bar | 500k | 9.8 s † → 5.8 s | 226 † → 23 | 475 † → 291 | 15 s † → 7.4 s |
| line | 100k | 1.0 s → 855 ms | 17 → 17 | 81 → 73 | 1.3 → 1.0 s |
| line | 500k | 5.4 s † → 3.6 s | – | 339 † → 301 | 7.0 s † → 5.2 s |

All 89 loads of the after run settled; no timeouts or crashes. Configs below the thresholds (ECharts scatter ≤ 10k, bars ≤ 2k, lines ≤ 2k; Altair ≤ 2k marks) are unchanged; their differences are run-to-run noise. Screenshots of ECharts scatter 1k/2k/5k/10k, bar 400/2k, and line ≤ 2k are pixel-identical before and after. Above the thresholds, every default chart is pixel-identical to the same chart with the option set explicitly (`large: true`, `showSymbol: false`, `renderer: "canvas"`).

## Interaction checks

- ECharts `large` + `on_select`: large mode stores point positions in one typed array and never sets per-item layouts. Brush hit-testing (`brushSelector` → `getItemLayout`) and select-state rendering need those, so selections would break. The default is skipped for any chart with `selectedMode`, a `brush`/toolbox brush, or `on_select`.
- ECharts line without symbols: with `tooltip.trigger: "axis"`, hovering still shows the tooltip and ECharts draws a temporary symbol at the hovered point (e2e: `test_large_data_defaults`). With an item tooltip, nothing would be hoverable, so the default is skipped.

## Spike: compiled Vega expressions instead of `vega-interpreter`

A local build without `ast: true, expr: expressionInterpreter` (Vega's default codegen through `new Function`), with the new defaults in both builds. Settled / long-task total / update:

| chart | rows | interpreter | codegen | speedup |
|---|---:|---|---|---:|
| scatter (canvas) | 100k | 1.0 s / 781 ms / 828 ms | 563 / 346 / 427 ms | 1.8× |
| scatter (canvas) | 1M | 7.8 s / 7.3 s / 8.9 s | 3.5 s / 3.1 s / 4.4 s | 2.2× |
| bar (canvas) | 100k | 1.1 s / 803 ms / 997 ms | 505 / 298 / 389 ms | 2.2× |
| bar (canvas) | 1M | 15.1 s / 14.7 s / 20.1 s | 3.9 s / 3.5 s / 4.5 s | 3.9× |
| line (SVG) | 100k | 873 / 656 ms / 1.1 s | 456 / 242 / 422 ms | 1.9× |
| line (SVG) | 1M | 7.1 s / 6.5 s / 7.7 s | 3.0 s / 2.5 s / 3.6 s | 2.4× |

The gain is large: the biggest remaining lever for Altair at 100k+ rows. It is not implemented. Points for the security review:

- `vega-interpreter` is a security boundary as well as a CSP workaround. Codegen compiles spec expressions into JavaScript with `new Function`, guarded by an identifier allowlist. The interpreter never creates code. Vega has had expression-related XSS advisories before, so going back to codegen widens the attack surface for apps that put user input into Altair expressions (`transform_calculate`, `transform_filter`, `alt.expr`).
- Feature detection with `try { new Function("") }` throws `EvalError` under a CSP without `unsafe-eval`, but it also fires a `securitypolicyviolation` event and sends a report wherever `report-uri`/`report-to` is configured, on every page load that draws a chart. A server-side config option (or reading the CSP the server itself sends) avoids that noise.
- Embedded or hosted environments that set a strict CSP (for example Snowflake) keep the interpreter either way.

## Caveats

- 2 repetitions on a shared, noisy machine (load average 3–8). Treat sub-second differences under ~30% as noise.
- One data shape per chart type (the main report's frames), 60 Hz headless frames, localhost transport.
- The ECharts bar rows at 400–2,000 bars in the "after" run used an earlier 400 threshold (see above).
