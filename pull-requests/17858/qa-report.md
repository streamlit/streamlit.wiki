# QA Report: ECharts hides overlapping axis labels by default

## Summary
- **Date:** 2026-11-03
- **Branch:** `fix/echarts-hide-overlapping-axis-labels` (1e2aee3f43, one commit on origin/develop)
- **Browser:** Chromium (Playwright), `make debug`, canvas renderer unless noted, TZ=UTC
- **Total cases:** 14. **Passed:** 13 (F1 with observations). **Failed:** 1 (F3). **Blocked:** 0

## Overall status
**PASS with one Medium trade-off.** The fix does what it claims: in every chart measured, no
`hideOverlap: true` axis drew overlapping labels. User overrides, theme switches, resizes, and
dataZoom all work. Narrow time axes, though, often **drop the bold boundary labels**
(day/month/year/minute) and keep plain ticks instead, so the axis loses its date context. The cause
is an inverted sort in ECharts 6.1 `hideOverlap` (details under Issue 1). Flipping that single term
fixes it.

## Method
- QA app `work-tmp/qa/test_app.py` (`?only=<section>`, `?layout=wide`). Runner `work-tmp/qa/qa_test.py`,
  raw data `work-tmp/qa/results_all.json`.
- Labels come from the live ECharts instance (Vite deps import + `getInstanceByDom`), via
  `work-tmp/qa/measure.js`. It walks each axis view for ZRText `anid=label_*`. A hidden label has
  `ignore=true`, and labels using the `{primary|…}` rich style count as boundary labels. Overlap is a
  separating-axis test on the transformed rectangles, so rotated labels are measured correctly.
- A/B in the same build: each chart is paired with a `*_off` copy that sets
  `axisLabel.hideOverlap: False`. That equals develop, because the theme flag is the branch's only
  runtime change.
- Upstream experiment: `work-tmp/qa/probe_patched.py` serves the Vite `echarts.js` dep through
  `page.route` with one comparator term flipped. This changes the browser only, not the disk.

## Test results

### Passed
| ID | Scenario | Evidence |
|----|----------|----------|
| F1 | Dashboard `st.columns(3)`, centered (224px) and wide (469px): daily/6mo, hourly/30h, per-second/3min | 0 overlaps everywhere. Centered: `Feb, Apr, May, Jun` / `12:00, 20:00, 08:00` / `13:58:40, 13:59:40, 14:00:40`. Develop: hourly 4 overlapping pairs, seconds 15. Hovering with the axis tooltip doesn't re-show hidden labels. **Observations:** spacing is uneven, and the boundary labels and the readable `2026`/`Mar` are lost (Issues 1, 2). `f1_dashboard_centered.png` vs `f1_dashboard_centered_off.png`, `f1_dashboard_wide.png` |
| F2 | Sidebar (260px) | daily `2026…Jun` (6 labels), hourly `12:00, 20:00, 4, 08:00`, 0 overlaps. `f2_sidebar.png` |
| F4 | User `hideOverlap: False` | Resolves `false`: 12/13 labels drawn, 6 overlapping pairs (same as develop). Default draws 5/13 |
| F5 | User `formatter: "{HH}:{mm}"` | Resolved `hideOverlap: true` is kept. Every label matches `HH:mm`, no bold day labels, 0 overlaps (fmt_off: 10 overlapping pairs). `f4_f6_user_fmt.png` |
| F6 | User `rotate: 45` / `90` | Hourly 45° and 90° keep 12/13 labels (no thinning, the same as off). Minute data at 45° keeps 7/16 evenly (13:28…13:52), while off has 13 overlapping rotated pairs. Every hidden label collides with a kept one (3px margins), so the thinning isn't excessive. `f4_f6_user_options.png` |
| F7 | Horizontal value axis, bar, narrow column (224px) | Billions: `1,000,000,000, 3,000,000,000` (off: 12 overlapping pairs). Small values: `0, 40,000, 80,000` (off: 3). `f7_f8_value_log.png` (top row branch, bottom row off) |
| F8 | Log x (224px), log y (320px) | Log x `1, 10, 1,000, 100,000`, 0 overlaps but uneven (off: 5 overlapping pairs). Log y keeps all 8 labels, unchanged |
| F9 | `theme=None` | `hideOverlap` unresolved. 14 labels, 13 overlapping pairs: plain ECharts behavior, as expected. `f9_theme_none.png` |
| V1 | `st.container(width=…)` stretch/600/400/250/160, chart `width=250`, SVG at 400 | 0 overlaps. Label counts 12/12/6/3/2, never a lone label. Canvas and SVG at 400px give identical label sets (`2, 12:00, 3, 12:00, 4, 12:00`). 250px shows `12:00, 06:00, 06:00` with no day context (Issue 1). `v1_widths.png` |
| I1 | Light → Dark → Light (main menu) | Identical label sets in all 3 states for default/fmt/rotate/off. Fill `#808495` → `#e6eaf1` → `#808495`. `i1_dark_user_rotate.png` |
| I2 | Resize 1600 → 760 → 1600 (wide layout) | 469 → 232 → 469px. Hourly `7 labels → 12:00, 20:00, 08:00 → same 7`. Seconds `7 → 3 → 7`. Restored exactly, 0 overlaps. Stretch chart 704 → 488 → 704 also fine. `i2_resize_*.png` |
| I3 | dataZoom slider + inside on a 2-year daily axis | Dispatch zoom to 5%: `2024, Apr…` becomes `2024, 5, 9, …, 29, 2, 5`. Slider drag (5–46.9%): `Mar, May, Jul, Aug, Oct, Dec`. Wheel (26.2–72.8%): `Aug … 2025 … Jun`. 0 overlaps throughout. **But** the zoomed 704px chart hides `Feb` and keeps `2` (Issue 1). `i3_zoom_*.png` |
| I4 | Logs | Backend: no errors. Frontend and console: only the known "Cannot send rerun backMessage when disconnected" noise |

### Failed
| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| F3 | Boundary ticks at 300px (4 of 5 cases) | Bold boundary labels hidden in favor of plain ticks: `Nov`; `2/3/4` (days); `2024/2025/2026`; `13:59/14:00/14:01` | `f3_boundary_months_year.png`, `f3_boundary_hours_day.png` (left branch, right develop) |

F3 results (branch vs develop at 300px):

| Case | Branch shown | Develop shown |
|---|---|---|
| days → month | `21 25 29 2 5 9 13 17` (no `Nov`) | `… 29 Nov 2 …` (1 overlapping pair) |
| hours → day | `12:00 06:00 18:00 06:00 18:00` | `2 06:00 12:00 18:00 3 …` (6 overlapping pairs) |
| months → year | `Jul Apr Oct Apr Oct` (no year at all) | `Apr Jul Oct 2025 … 2026 …` (4 overlapping pairs) |
| seconds → minute | `13:58:40 13:59:20 14:00:20 14:01:20` | `… 13:59 … 14:00 … 14:01 …` (8 overlapping pairs) |
| daily 6 months | `2026 Feb Mar Apr May Jun` | same |

## Issues found

### Issue 1: Boundary time labels lose to ordinary ticks (inverted priority in ECharts hideOverlap)
- **Severity:** Medium. Nothing is broken, but narrow time charts lose their date context. Before
  the change the labels overlapped but the context was there.
- **Test IDs:** F3, F1, V1, I3
- **Description:** ECharts gives boundary ticks a higher priority (`z2 = 10 + level`), so they
  should survive `hideOverlap`. They don't, because of how the two layout passes interact:
  - Grid outer-bounds layout runs two passes: an estimate pass, then the final pass. This happens
    with Streamlit's `grid.outerBoundsMode: "same"` and also with ECharts' own default `"auto"`.
  - In the final pass, `AxisBuilder.updateAxisLabelChangableProps` sets
    `suggestIgnore = <hidden in the estimate pass>`.
  - `labelLayoutHelper.hideOverlap` then sorts with
    `(b.suggestIgnore?1:0) - (a.suggestIgnore?1:0) || b.priority - a.priority`. That puts the
    previously **hidden** labels first, although the upstream comment says suggestIgnore means "the
    lowest priority".
  - So the final pass roughly inverts the estimate pass, and the high-priority boundary labels lose.
  - apache/echarts master has the same code. I found no upstream issue for it.
- **Proof that this is the cause:**
  - `grid.outerBoundsMode: "none"` (single pass) keeps the boundary labels, in both the Streamlit
    theme and `theme=None` + `hideOverlap: true` (`probe_prio.png`). That isn't a usable
    workaround in Streamlit: with Streamlit's small grid margins, the labels get clipped.
  - With the comparator flipped in-browser, the boundary labels survive and the spacing evens out:
    - months/year: `Apr 2025 Jul 2026 Jul`
    - hours/day: `06:00 3 12:00 4 12:00`
    - seconds: `13:59 14:00 14:01`
    - days/month: `… 29 Nov 5 …`
    - 3-column hourly: `08:00 16:00 4 08:00`
    - zoomed 704px chart keeps `Feb`

    Screenshots: `x_patched_bound_*.png`, `x_patched_dash_*.png`, `x_patched_zoomed_zoom_wide.png`
    vs `x_unpatched_zoomed_zoom_wide.png`.
- **Minimal repro:**
  ```python
  import pandas as pd
  import streamlit as st

  df = pd.DataFrame({"t": pd.date_range("2024-01-01", periods=36, freq="MS"), "v": range(36)})
  with st.container(width=300):
      st.echarts_chart({
          "dataset": {"source": df},
          "xAxis": {"type": "time"},
          "yAxis": {"type": "value"},
          "series": [{"type": "line", "encode": {"x": "t", "y": "v"}}],
      })
  ```
- **Expected:** the bold `2025`/`2026` year labels are kept. **Actual:** `Jul Apr Oct Apr Oct`,
  with no year shown.
- **Options:**
  - Accept it and document it as a trade-off. Users can opt out with `hideOverlap: False`, or use a
    formatter that includes the date.
  - File the one-term fix upstream.
  - Add a `yarn patch` for `echarts/lib/label/labelLayoutHelper.js`. The repo already patches
    `color2k` and `glide-data-grid`. A theme-level setting can't fix this.

### Issue 2: Legible labels 4–6px apart are now hidden, including the first (year) label
- **Severity:** Low
- **Test ID:** F1 (centered 3-column daily chart, 224px)
- **Description:** `hideOverlap` counts ECharts' default `axisLabel.textMargin: [0, 3]`, so labels
  less than about 6px apart count as colliding. With the flag set, the min/max check uses the same
  margins (as the research found for `max: 104`).
  - Develop draws `2026 Feb Mar Apr May Jun` with 4.7–7.9px gaps and no overlap.
  - The branch draws `Feb · Apr May Jun`: `Mar` and the year label `2026` are gone, and the
    spacing is uneven.
  - At 232px all 6 labels survive, so the result is sensitive to small width changes.
- **Probe:** `axisLabel.textMargin: [0, 1]` brings back all 6 labels. It also allows 2px gaps
  elsewhere (`x_unpatched_tm_*.png`), so it's an optional tuning knob, not a clear win.

### Observation: uneven thinning on value, log, and time axes
- Greedy hiding with equal priority gives uneven sequences: log `1, 10, 1,000, 100,000`, a panned
  daily axis `Mar May Jul Aug Oct Dec`, and the hourly axis `12:00, 20:00, 08:00`.
- Most of the time-axis unevenness goes away with the comparator flip.

## Recommendations
- Before merging, decide on Issue 1: either a yarn patch plus an upstream issue/PR, or a known
  trade-off in the PR description. The patch is one term and makes the selection follow ECharts'
  documented priority. A patched build should re-run `test_narrow_time_axis_hides_overlapping_labels`
  (only the chosen labels change, from 13:28… to 13:26…) and the snapshot e2e tests.
- Optional: an e2e or unit assertion that a day-boundary label survives on a narrow hourly axis, if
  the patch lands.

## Notes
- Chromium only, by design. The e2e test already covers chromium/firefox/webkit, and the cause is
  algorithmic, not about fonts.
- Hidden labels hide their major ticks too (known from the research). The axis tooltip
  (`trigger: "axis"`) hover didn't re-show hidden labels. ECharts marks hidden labels "show on
  emphasis", see apache/echarts#20744.
- Related upstream issues: #18974 (a time axis always adds the 1st of a new month as a tick, which
  causes the `Feb`/`2` collision) and #21181 (feature request for label priority).
- Artifacts: `work-tmp/qa/test-plan.md`, `test_app.py`, `qa_test.py`, `qa_lib.py`, `measure.js`,
  `probe.py`, `probe_patched.py`, `results_all.json`, and screenshots in `work-tmp/qa/`. The debug
  server is stopped and no tracked files were changed.
