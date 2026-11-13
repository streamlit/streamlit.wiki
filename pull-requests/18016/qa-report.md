# QA Report: ECharts label number formats (#17888)

## Summary
- **Date:** 2026-11-13
- **Branch:** feature/echarts-label-number-formats (uncommitted working tree)
- **Environment:** `make debug` on 3001/8501 (verified from the startup output), Chromium. Baseline: `streamlit-nightly==1.67.1.dev20261112` on port 8693 with the same app.
- **Scenarios:** 49 charts across 14 sections, plus 11 interaction checks
- **Passed:** all but the items below. **Failed:** 1 (Medium). **Low or UX notes:** 3. **Not branch issues:** 1.

## Overall status
PASS with one Medium issue: the series-label value heuristic picks the wrong dimension when a numeric category column comes after the value column.

## Test results

### Passed
| ID | Scenario | Evidence (rendered label text) |
|----|----------|------------------|
| F1 | Horizontal bars | dataset: x `0, 500K … 2.5M`, labels `$1,234,567 / $845,000 / $2,310,400 / $512,250`; data: `12,000.4 / 45,000.6 / 30,000.0` |
| F2a | 3 bar series, default dataset encode | `43 86 94 / 83 73 55 / 86 65 83` (each series' own column) |
| F2b | `encode.tooltip` adds a later numeric dim (`margin`) | labels `1.2M 845K 2.3M 512K` (the tooltip dim is not picked; ECharts keeps it out of `params.encode`) |
| F2c | Time line from a dataset, label + endLabel | `1.2K … 5.2K`, endLabel `5,200 sess` |
| F2d | Scatter [x, y, size] | `10.1 / 20.5 / 30.8` (the y value) |
| F2e | `seriesLayoutBy: "row"` | `10.50 20.50 30.50 40.50` |
| F2f | null / `"-"` / negative values | labels `25%`, `-10%`. Missing values get no label, axis `-10% … 25%` |
| F3 | Pie | data `50% 30% 20%`; dataset `1.2M 845K 2.3M 512K`; template `{b}: {d}%` → `X: 75%` (still a string) |
| F4 | Stacked | `120K 200K 150K / 220K 182K 191K`; dataset percent stack `40% 55% / 60% 45%`, axis `0%–100%` |
| F5 | Log axis compact | `1 10 100 1K 10K 100K 1M 10M 100M` |
| F6 | Dual y arrays | `$0…$80,000` + `0%…100%`; mixed `0 kg…` (template) + `0.0 s…` (printf) |
| F7 | Category axis + `"percent"` | `Mon Tue Wed` kept; numeric names `0.25, 0.5, Total` → `25%, 50%, Total` (as documented) |
| F8 | Time axis | default, `{MM}/{dd}` template, and y-pointer charts render the same tick text as nightly |
| F9 | Axis pointer | value x + `percent` (`show: true`): pointer label and axis-tooltip header both `50%` (`X_pointer_value_x.png`); cross y + `dollar` → `$1,828.66`; time chart y pointer `compact` → `4.9K`, with the date tooltip header `2026-01-05` intact |
| F10 | polar / parallel / single | `0 50K … 300K`; `$0…$5,000` + `0%…80%`; `0.0 s … 4.0 s` |
| F11 | Timeline + media | baseOption `percent` → `10% 20%`; tick 2's `%.2f` override → `0.30 0.40`; media `compact` replaces base `{value} u` → `1K 1.5K 2K` |
| F12 | Rerun formatter change | percent → template → removed → printf → dollar → percent → removed → percent. Each step shows the right text, and removing the key restores raw `0.25`/`0.5` with no stale function (`rerun_log.json`, `I1_rerun_formatter_change.png`) |
| F13 | Tooltips | axis tooltip with `valueFormatter "%,.0f"` shows `1,234,567` (not the `$`/`1.2M` label formats); item tooltip shows raw `0.25` |
| F13b | Show data | table shows raw `1234567 / 0.21`, and Show chart restores the formatted labels (`I4_show_data_table.png`) |
| E1 | Literals and warnings | `%q`, `100%`, `5% off`, `50%%`, `km` print literally, `{value}%` templates, `""` shows no labels. Backend warns exactly for `yAxis.axisLabel` `%q`, `100%`, `5% off`, `series.label` `%.2q`, `series.endLabel` `%z`. No warning for `50%%`, `km`, `{value}%`, `""` |
| E2 | Nightly A/B | 28 of 49 charts differ from nightly, all of them charts that use number formats. Every template, literal, time-axis, and default chart matches nightly |
| E3 | Unrelated rerun (`r` ×3) | 0 extra `setOption` calls, labels stay formatted |
| V1 | SVG vs canvas | identical label text on all 49 charts (`explore_canvas_streamlit_light.json`) |
| V2 | Light vs dark | identical text; dark labels readable (`explore_svg_streamlit_dark_dataset.png`) |
| V3 | theme=None | conversion identical. Only Streamlit-theme extras (time axis pointer formatter, tick density) differ |
| V4 | hideOverlap with long printf labels | labels still thinned (`X_hide_overlap.png`) |
| Unit | pytest `echarts_chart_test.py` | 226 passed |
| Unit | vitest `tooltipFormatters` + `EChartsChart` | 184 passed |
| E2E | previous run `work-tmp/bug-17888/e2e.log` | `test_tooltip_formatting_without_javascript` passed. The 5 teardown errors are missing darwin snapshots only; the linux baselines exist |

Console: only the known "Cannot send rerun backMessage" noise, with no page errors. Backend: no exceptions.

### Failed
| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| F2g | Dataset `[sales, year]` with `encode {x: "year", y: "sales"}`, label `"dollar"` | Labels show the year (`$2,024`) instead of sales (`$1,500`) | `explore_svg_streamlit_dark_dataset.png` (5th vs 6th chart) |

## Issues found

### Issue 1: Series label picks the category value when a numeric category dimension comes after the value
- **Severity:** Medium (the chart silently shows wrong numbers; it needs a specific column order)
- **Test ID:** F2g (`bar_numeric_category_after_value` in `test_app.py`)
- **Description:** `readSeriesLabelValue` takes the last finite number among the `params.encode` dims. A numeric category column (for example an int `year` on a category axis) is a finite number, so it wins when it comes after the value column. ECharts' own default label skips ordinal dims and shows the sales value.
- **Steps to reproduce:**
  1. `df = pd.DataFrame({"sales": [1500.0, 2500.0, 3500.0], "year": [2024, 2025, 2026]})`
  2. `st.echarts_chart({"dataset": {"source": df}, "xAxis": {"type": "category"}, "yAxis": {"type": "value"}, "series": [{"type": "bar", "encode": {"x": "year", "y": "sales"}, "label": {"show": True, "formatter": "dollar"}}]})`
- **Expected:** `$1,500 $2,500 $3,500` (the control chart without a formatter shows `1500 2500 3500`)
- **Actual:** `$2,024 $2,025 $2,026`
- **Same root cause:** a horizontal bar with data pairs `[[value, 2024], ...]` on a numeric category y axis.
- **Suggested fix:** when converting a series, resolve its axes from the spec (`xAxisIndex`/`yAxisIndex` → `type`; a cartesian x axis defaults to category) and skip encode keys that map to a category or time axis. Alternatively, prefer the dim of the value axis. Otherwise, document the limitation next to the existing ".astype(str) for numeric categories" skill guidance. The skill already tells users to cast years to strings, which avoids the bug.

### Issue 2 (Low): `"%s …"` / `"%d …"` affixes are dropped for non-numeric category names
- `xAxis.axisLabel.formatter: "%s items"` on `["Mon", "Tue"]` renders `Mon`, `Tue`, not `Mon items`. The non-numeric fallback returns `String(value)` and ignores the format. Before this change the axis printed `%s items` literally on every tick, so this is no regression. A user who reaches for printf on a category axis may still expect the suffix. Consider documenting it, or applying `sprintf` with `%s` to strings.

### Issue 3 (Low, UX): `"dollar"` ticks mix precisions
- `dollar` on a 0–2.5 axis renders `$0, $0.50, $1, $1.50, $2, $2.50`, because the whole-amount `.00` stripping (#17999) works per value. Ticks are easier to read with one precision. The behavior is shared with tooltips and `st.metric`, so it is optional.

### Issue 4 (Low, UX): `"5% off"` and similar literal text warn
- A deliberate literal label with a `%` followed by text (`"5% off"`) triggers the "neither a number format nor an ECharts template" warning, and the rendered output is unchanged. Rare. The warning also omits the array index for list axes (`yAxis.axisLabel.formatter`, not `yAxis[1]...`).

### Not a branch issue: timeline label overrides persist when you return to an earlier tick
- After going from tick 2 (with `%.2f`) back to tick 1, labels stay `0.10/0.20`. The same happens with plain templates (`{c} tick` persists, `timeline_template_ab`), because ECharts merges timeline options. This is pre-existing ECharts behavior.

## Recommendations
- Fix or document Issue 1 before merge. It is the only case found where the output is wrong rather than merely unformatted.
- Optional: add a unit test for the numeric-category-after-value shape, alongside the existing SSR "matches ECharts' default label" checks.
- Issues 2–4 can be doc notes or follow-ups.

## Notes
- Not covered: other named formats (`bytes`, `accounting`, `scientific`, `engineering`, `localized`) in the browser. They go through the same shared `formatNumber` path as tooltips. Firefox and WebKit were not run.
- The unrelated-rerun check used the `r` shortcut; a rerun indicator was not asserted separately.
- Artifacts: `work-tmp/qa/bug-17888/` (`test_app.py`, `qa_lib.py`, `explore.py`, `qa_test.py`, `qa_extra.py`, `qa_rerun_setoption.py`, `compare.py`, `explore_*.json` / `*.png`, `rerun_log.json`, `qa_results.json`). The `I1`, `I4`, `I5`, and `I10` FAIL lines in `qa_results.json` are test-script false negatives. I1 used wrong expected strings: `{value}` in a series label and `$0.20` decimals. I4 used the wrong cell locator. I5 is missing `label.show`. I10 is the timeline merge described above. Each was re-verified manually (see the table above).
