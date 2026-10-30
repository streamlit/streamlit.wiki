# ECharts dashboard templates: verification notes

Follow-up to the guidance in PR #17769 ("For operational dashboards, prefer
`st.echarts_chart` for every chart on the page"). Three templates under
`lib/streamlit/.agents/skills/developing-with-streamlit/assets/templates/apps/`
moved from `st.altair_chart` to `st.echarts_chart`; the other four stay on
Altair.

Screenshots are full-page captures at 1400 px width. Light and dark come from
the browser's `prefers-color-scheme` (the templates don't pin a theme). The
"before" captures used a copy of the templates from `develop` at `66731a35c6`.

## Templates

| Template | Engine | Why |
| --- | --- | --- |
| `dashboard-metrics` | ECharts | KPI row plus four monitoring cards driven by time-range and line filters |
| `dashboard-compute` | ECharts | Resource monitoring; three cards with shared filter patterns and a line/bar toggle |
| `dashboard-stock-peers` | ECharts | Ticker and horizon filters drive up to ~15 time-series charts; uses no Altair-only features (no aggregation, faceting, or brushing) |
| `dashboard-seattle-weather` | Altair (unchanged) | Analytical/exploratory |
| `dashboard-companies` | Unchanged | Dataframe with sparkline columns |
| `dashboard-feature-usage` | Altair (unchanged) | Analytical (normalization, rolling averages) |
| `dashboard-background-report` | Unchanged | Simple charts |

## Screenshots

| Template | Before (Altair) | After (ECharts) |
| --- | --- | --- |
| dashboard-metrics | [light](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/before-metrics-light.png), [dark](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/before-metrics-dark.png) | [light](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/after-metrics-light.png), [dark](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/after-metrics-dark.png) |
| dashboard-compute | [light](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/before-compute-light.png), [dark](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/before-compute-dark.png) | [light](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/after-compute-light.png), [dark](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/after-compute-dark.png) |
| dashboard-stock-peers | [light](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/before-stock-peers-light.png), [dark](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/before-stock-peers-dark.png) | [light](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/after-stock-peers-light.png), [dark](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/after-stock-peers-dark.png) |

Interaction captures (tooltips and toggles):

- [Compute: line tooltip](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/compute-hover-line-light.png)
- [Compute: account card after 1Y + Trial + Bar](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/compute-acct-bar-dark.png)
- [Compute: region "Show %" stacked shares](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/compute-region-pct-dark.png)
- [Metrics: weekly bar tooltip](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/metrics-hover-bar-light.png)
- [Metrics: users card after the 6M filter](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/metrics-users-6m-dark.png)
- [Stock peers: main chart tooltip](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/stock-hover-main-light.png)
- [Stock peers: ticker vs peer average tooltip](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17769/echarts-templates/stock-hover-peer-dark.png)

## How the charts are written

- Each chart passes a dataframe in `dataset.source` and maps columns with
  `series[].encode`. No series uses inline `data`. The agent API shows every
  chart's data as a table (for example `columns: [ds, Paying, Trial]`).
- Long-format data (`dashboard-compute`) is pivoted to one column per category.
  `dashboard-stock-peers` resets the date index into a column and drops the
  exchange timezone so points stay on their trading day.
- Tooltips use `valueFormatter` with `st.metric` formats (`"%,.0f"`, `"%.2f"`,
  `"%+.2f"`, `"%.1f%%"`). The percent axis uses `axisLabel.formatter: "{value}%"`
  on shares precomputed as 0-100, since label templates can't scale values.
- Time series use `dataZoom: [inside, slider]`, except the 14 small per-ticker
  charts in stock peers (no zoom, matching the static Altair version).
- Colors come from the default `theme="streamlit"`. The stock template's
  hardcoded red/gray for ticker vs. peer average became a dashed peer line.
- Every chart has a data-derived `alt` (date range, change, leader).

## Behavior changes

- `dashboard-metrics`: the Altair area and bar charts stacked "Daily" on
  "7-day MA" (Vega-Lite's default stack; `xOffset` was dropped because x was
  continuous), which doubled the values. ECharts areas now overlap and weekly
  bars are grouped. `CHART_HEIGHT` went from 300 to 350 to fit the legend plus
  zoom slider.
- `dashboard-compute`: Altair's `.interactive()` (x/y wheel zoom and pan) is
  replaced by x-axis `dataZoom` (wheel, pinch, slider). There is no y-axis zoom.
  `universalTransition` morphs the line/bar toggle. The redundant "Credits"
  y-axis title was dropped.
- `dashboard-stock-peers`: the y-axis title "Normalized price" was dropped.

None of the three templates used chart selections, so no `on_select` behavior
needed porting.

## Verification

- `MYPYPATH=lib uv run mypy <template>/streamlit_app.py`: clean for all three.
  `make check` passed (ruff, ty, per-template mypy, pre-commit).
- `lib/tests/streamlit/web/skills_test.py`: 264 passed.
- AppTest: each template ran headless with no exceptions through its widget
  paths: time ranges, line pills (including the empty-selection fallback),
  chart-type and percent toggles, table views, and 0/1/2/7 tickers for stock
  peers (yfinance live). The checks also asserted that every chart has a
  `dataset`, no inline `series.data`, and an `alt`.
- Agent API (`--server.enableAgentApi=true`, `POST /_stcore/agent/interact`):
  the same widget paths returned `status: ready` with no exceptions. The server
  logs had no Streamlit or ECharts warnings, only pre-existing pandas 3
  deprecations (`dayofweek` in the synthetic data generators, `inplace` inside
  yfinance).
- Browser: after a filter change, every chart kept its DOM node and canvas.
  The `st.skeleton` + fragment rerun doesn't remount it, so ECharts animates
  from the old values to the new ones.
- `make debug` (Vite dev build, where ECharts' own development warnings are
  active): ran each template in light and dark mode and repeated the
  filter/toggle interactions. The console had no ECharts warnings, every
  chart rendered (no "ECharts chart error" alert in any capture), and no
  `stException` appeared. The only console error
  was "Cannot send rerun backMessage when disconnected from server", once per
  page load. A one-line `st.write` control app logs the same error in dev
  mode, and the production build doesn't log it. The `st.metric` sparklines
  (Vega) log "Infinite extent" warnings, which `develop` already does.

## Are ECharts frontend errors logged to the console?

Not all of them (checked in `frontend/lib/src/components/elements/EChartsChart/`):

- **Shown only in the chart, not logged:** errors from spec JSON parsing or
  Arrow dataset hydration, `echarts.init`, `setOption`, `setTheme`, and
  `resize`. `EChartsChart.tsx` catches them and renders them as an in-chart
  alert (`data-testid="stEChartsChartError"`, "ECharts chart error: ...")
  without calling `LOG`.
- **Logged with `LOG.warn` / `LOG.error`:** an ignored tooltip `valueFormatter`
  (`tooltipFormatters.ts`), selection or brush restore failures
  (`useEChartsSelections.ts`), and a failed PNG/SVG download.
- **ECharts' own warnings** (unknown series or component types, bad option
  values) go through `echarts/lib/util/log.js`. They run only when
  `process.env.NODE_ENV !== "production"`, so they appear under `make debug`
  but not in the released wheel.
- Errors that ECharts throws later, from its own event or animation loop
  (hover, tooltip), aren't caught by these handlers. They surface as uncaught
  errors in the console.

### Update: commit `00d14db8b5` on this PR

- Every caught failure now also goes to the console through `LOG.error`:
  invalid spec, init, option, theme, and resize. Each message names the chart
  by its `alt` and includes the error stack, for example
  `ECharts chart "Missing y axis" failed to render its option: yAxis "0" not found`.
  A message is logged once while it's unresolved. A bad option also fails on
  every resize, so this keeps it from repeating.
- Series types that ECharts doesn't know are logged too, in every build:
  `ECharts chart "…" has series with an unknown type, which ECharts doesn't draw: "doughnut"`.
  ECharts skips those series and reports them only in development builds, so
  before this change a release showed a blank chart with no error.
- Fixed a recovery bug found while checking this. When building the option
  model throws (for example `yAxis "0" not found`), ECharts never resets its
  update-cycle flag. The instance then ignored every later `setOption`,
  `setTheme`, and `resize`. Fixing the spec cleared the error alert but left
  the chart blank, and every resize logged "`resize` should not be called
  during main process" in development. The next new option now gets a fresh
  instance, and the failed instance is no longer resized or re-themed.
  Checked in the browser: the chart now draws after the fix, and resizes log
  nothing.
- Healthy templates under `make debug`: no ECharts console messages across
  five viewport resizes.

## Known limitations

- On a `"type": "time"` axis whose span is under about five months (the stock
  template's default 6M horizon, or the 1M/6M/QTD filters), ECharts writes the
  axis tooltip header as `YYYY-MM-DD 00:00:00`. Longer spans show `YYYY-MM-DD`.
  ECharts derives the header precision from the tick interval
  (`TimeScale.getLabel`). A JSON-only option can't change that without
  replacing the whole tooltip with a template. A possible follow-up is a theme
  default in the frontend that drops a midnight time.
- Small multiples can't share a zoom range across separate `st.echarts_chart`
  elements (ECharts `connect` needs one page-level JS call).
