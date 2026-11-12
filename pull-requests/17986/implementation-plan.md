# ECharts theme defaults: marks, heatmap gaps, legend fonts, area fills

User report (no GitHub issue): four tweaks to the Streamlit ECharts theme from building a BI dashboard
(feature-demos/bi-dashboard, theme font Geist from Google Fonts).

## Findings (verified in `work-tmp/debug/echarts_defaults.py`, ECharts 6.1.0)

1. **markLine / markArea take the series color.** `MarkLineView` fills the end symbols with
   `markLine.itemStyle.color ?? series color`, the line stroke falls back to the symbol fill, and the
   label inherits the stroke. `MarkAreaView` fills with `itemStyle.color ?? modifyAlpha(series color, 0.4)`,
   and the label inherits the opaque fill. A 0.4-alpha series-colored band hides the line under it.
   A theme default (`markLine.itemStyle.color`, `markArea.itemStyle.color`) is merged into every marker
   model and would win over the series color, so the skill's documented pattern (an empty series
   with an explicit `itemStyle.color`) would silently turn neutral. That pattern must keep its color.
2. **Heatmap cells have no gaps.** Confirmed. Heatmap only gets the select style. Calendar cells
   already get gaps from the calendar grid.
3. **Legend items overlap and clip.** Not a gap problem. With `itemGap: 10` and fonts loaded, the
   legend is fine. Reproduced with `theme.font = Geist (Google Fonts)`: the chart lays out before
   Geist loads, so the canvas draws the fallback ("Source Sans"). zrender caches text widths per font
   string in a module-level LRU (`zrender/lib/contain/text.js`), so every later repaint (hover, resize)
   draws Geist into the fallback widths: "Median forecast" runs into the "Above target" swatch and
   "Above target" is clipped at the right edge, which matches the report. A larger `itemGap` only hides it.
4. **Area fill 0.7.** `LineView` uses `defaults(areaStyle, {opacity: 0.7})`. The theme can't set
   `line.areaStyle`: `LineView` treats any non-empty `areaStyle` model as an area chart, so a theme value
   would turn every line into an area. It must be an option default.

## Plan

- `CustomTheme.ts`
  - Theme: `markLine.itemStyle.color = gray70` (line, symbols and label follow it), keeping the dashed
    line. `markArea.itemStyle.color = faint bodyText` (the label inherits opaque bodyText).
  - Theme: `heatmap.itemStyle = { borderColor: bgColor, borderWidth: 1 }` (keep select style).
  - Option default `withSeriesColoredMarkers`: a series with an explicit `itemStyle.color` copies it
    into its markLine/markArea `itemStyle.color` (markArea at ECharts' 0.4 alpha via
    `echarts.color.modifyAlpha`), which keeps the current look for that case.
  - Option default `withSoftAreaFill`: unstacked line series with a plain `areaStyle` that sets neither
    `color` nor `opacity` get `opacity: 0.2`. Stacked areas keep ECharts' fill, because there the fill
    tells the bands apart. (st.area_chart uses 0.7 for every multi-series area, stacked or not, so an
    unstacked ECharts area now looks softer than `st.area_chart(stack=False)`; that is the requested
    look, not parity.) A user color (often a gradient with its own alpha) is left alone.
  - Option values must not depend on light/dark (the option isn't rebuilt on a color-only theme change),
    so colors live in the theme and the option only carries user colors and opacities.
- `EChartsChart.tsx` + new `useChartFontsReady.ts`: don't create the instance until the theme body
  and heading fonts are loaded (`document.fonts.check` first, so there's no delay when they are already
  loaded). Cap the wait (3s) so a blocked font CDN doesn't leave the chart blank. One-way latch, so a later
  font change never tears down the instance.
- Skill docs `charts.md`: marks are neutral by default; put them on the data series and set
  `itemStyle.color` on the mark for a colored one. No extra series needed.
- Not changed: legend `itemGap` and `roundRect` icons. Line icons show the series type in combo charts,
  and the overlap came from the font.

## Tests

- `CustomTheme.test.ts`: theme keys (markLine/markArea/heatmap), `withSeriesColoredMarkers` (copies
  series color, keeps a mark's own color, skips series without color), area opacity rules
  (unstacked, stacked, user color/opacity, `areaStyle` absent, timeline/media variants via mapOptionSeries).
- `useChartFontsReady` unit tests: already loaded, waits for load, timeout, no `document.fonts`.
- E2E: add one themed snapshot to `e2e_playwright/st_echarts_chart` with marks + area + heatmap
  (append at the end of the app script so earlier snapshots don't shift).
- Re-run the repro with Geist: legend must not overlap after a resize.

## QA

User-visible chart styling, so take light/dark screenshots of the repro app before and after.
