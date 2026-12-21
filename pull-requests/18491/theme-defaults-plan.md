# Plan: `st.echarts_chart` theme defaults (handoff changes 1, 2, 4)

Phase 1 output: research, reproduction, and plan. Nothing in `frontend/`, `lib/`,
`e2e_playwright/`, or `specs/` was edited. Source handoff:
`.claude/worktrees/synthetic-popping-mitten/work-tmp/dashboards/echarts-theme-defaults.md`.

All paths below are relative to the worktree root
(`.claude/worktrees/serene-kindling-lemon`). Evidence lives in `work-tmp/research-theme-a/`.

## Verdicts

| # | Change | Verdict |
| --- | --- | --- |
| 1 | Selection outlines on treemap, sunburst, and pie; 2px on separated types | **Implement with modifications.** Treemap needs `strokeColor`/`strokeWidth`, not `borderColor`. |
| 2a | Background gaps between pie slices | **Implement.** One theme key. |
| 2b | Background gaps between stacked bar segments | **Drop as a default.** Document an opt-in instead. |
| 4 | Sankey ramp contrast floor (3:1, keep at least 2) | **Implement with modifications.** The numbers in the handoff are wrong, and the "keep two" rule needs defining. |

All three changes that hold up are theme-object changes. None needs a new option pass.

## What the handoff got wrong

1. **Treemap select outline.** The handoff's "verified" probe P6 only checked that
   `treemap.select.itemStyle.borderColor` resolves on the series model. ECharts draws a leaf
   tile's border by filling a background rect with `borderColor` and insetting the tile by the
   *normal* `borderWidth` (default 0). The select state's `borderWidth` doesn't change the
   layout, so a selected tile with `borderColor` + `borderWidth: 2` still shows nothing.
   - Probe T1 in `probe.py`: the background rect turns `#ff00ff`, and the tile covers it.
   - Screenshots `shots/sel_treemap-{light,dark}.png`, middle column.
   - Only the tile's own stroke keys `select.itemStyle.strokeColor`/`strokeWidth` draw
     (probe T2, right column). `TreemapView.js` reads them, but they aren't in ECharts'
     typings or docs.
   - The portfolio terminal's "2px white treemap select border" was 1px. It came from its
     `levels[1].itemStyle.borderWidth: 1`, not from the select `borderWidth: 2`.
2. **"Fall back to ECharts' fixed dark outline."** Treemap, sunburst, and pie have *no*
   default select style in ECharts 6.1.0 (`TreemapSeries.js`, `SunburstSeries.js`,
   `PieSeries.js`).
   - Selected treemap tiles and sunburst segments are invisible today in both modes
     (`shots/sel_treemap-*.png`, `shots/sel_sunburst-*.png`, left columns).
   - A selected pie slice is already shown by ECharts' 10px `selectedOffset`, with no outline
     (`shots/sel_pie-*.png`).
3. **"Theme bar borderColor without a width draws nothing" (P4).** Wrong. The theme color
   alone gives every bar zrender's default `lineWidth: 1` stroke (probe B1: `stroke="#ff00ff"`
   on stacked *and* unstacked bars), centered on the edge with no layout inset.
   - Every bar snapshot would change.
   - Dense unstacked bars below the 2,000-bar large-mode threshold vanish: 1,500 bars render
     as an empty plot (`shots/unstacked_dense_1500-{light,dark}.png`, middle column).
4. **"The theme separates treemap tiles."** Not for default treemaps. The default
   `borderWidth` and `gapWidth` are 0, so flat tiles touch (probe T1 geometry: 280 + 80 = 360).
   The theme's `treemap.itemStyle.borderColor` only shows in author-set gaps and parent
   header bands.
5. **Stacked-bar gap width.** The handoff's mechanism (background color + width 1) gives a
   **2px** gap, not 1px. Each segment insets its own 1px stroke. It also lifts every stack
   1px off the axis line (`shots/crop-stacked_vertical-light.png`, middle).
6. **Sankey floor numbers.** "Drops about the first three entries in each mode" is wrong.
   - The default light ramp loses **6 of 10** entries; the default dark ramp loses **2**.
   - Skill template ramps lose 5 or 6 in light mode, and 2 to 6 in dark mode.
   - The handoff's visual evidence (variant B, `ramp[3:]`) is a different rule. It keeps
     `blue40` (1.79:1 on white).

## Evidence index

| File | What it shows |
| --- | --- |
| `probe.py` + `probe.html` | Pure ECharts 6.1.0 (bundled `dist/echarts.js`), SVG renderer, DOM stroke attributes. Cases B1–B5 (bar borders), P1 (pie), T1–T3 (treemap), S1 (sunburst), H1/F1 (heatmap/funnel), L1 (large mode). |
| `ssr_probe.mjs` | ECharts SSR (`renderToSVGString`) with `data[i].selected`: the method the new unit tests use. Treemap stroke keys draw 2px; `borderColor` + `borderWidth` draws nothing. |
| `preview_app.py` + `shoot.py` | Streamlit (production build, light on :8941, dark on :8942). Today vs. the proposed defaults written into the spec. |
| `click_app.py` + `click_shoot.py` | Real click selections with `on_select="rerun"`: the selection is reported and the outline is restored after a rerun. |
| `contrast.mjs`, `template_contrast.py` | WCAG contrast of the default and template ramps. |
| `shots/*.png` | Screenshots, light and dark. |

## Background verified in code

- **Theme vs. option.** `EChartsChart.tsx` builds `themeArg` with
  `buildStreamlitEChartsTheme(theme)`, memoized on `[element.theme, theme]`. A light/dark
  switch calls `chartInstance.setTheme(themeArg ?? "default")`, which keeps the option model.
  `preparedOption` is memoized on layout tokens only (spacing, font sizes, `radii.sm`), so a
  hex color written into the option keeps the old mode's value. So every mode-dependent
  color below goes into the theme object.
- **Pipeline order.** The prepared option is built as
  `applyLargeDataDefaults → applyBarRounding → applyStreamlitOptionDefaults →
  tooltip/label formatters → applyTimeLabelFormatters → configureSelectionOption → alt`.
  `large: true` is already set when `applyStreamlitOptionDefaults` runs. Neither
  `applyLargeDataDefaults` nor `applyBarRounding` reaches timeline or media variants
  (top-level `series` only).
- **`barRounding.ts`** skips every series with `stack !== undefined`, so stacked bars are
  square (`shots/mixed_rounded-light.png`: the unstacked "Plan" bars are rounded, the stacked
  bars are square). It can't conflict with a stacked-bar border.
- **Large-mode bars** (`BarView.js` `createLarge`) set `el.style.stroke = null`, so no border
  is ever drawn in large mode (`shots/stacked_large_3000-*.png`: all three variants are
  identical).

### ECharts 6.1.0 series defaults (`frontend/node_modules/echarts/lib/chart/*/*Series.js`)

`#3c3c41` is `tokens.color.primary` (neutral80), a fixed module-level color that isn't
adjusted for dark mode.

| Type | Normal border | Default `select` | Streamlit today (`theme="streamlit"`) |
| --- | --- | --- | --- |
| bar | none (no `borderColor`, no `borderWidth`) | `#3c3c41`, width 2 | `bodyText`, 2px |
| heatmap | none (theme: bg, 1px) | `#3c3c41`, width inherited | `bodyText`, 1px |
| funnel | `#fff`, 1px (theme: bg) | `#3c3c41` | `bodyText`, 1px (faint, `shots/sel_heatmap_funnel-*.png`) |
| sunburst | `white`, 1px (theme: bg) | none | **invisible** |
| pie | `borderWidth: 1`, no color, so no stroke | none; 10px `selectedOffset` | offset only |
| treemap | width 0, gap 0, `#fff` (theme: bg, but draws nothing for flat leaves) | none | **invisible** |
| sankey | none | `#3c3c41` | `bodyText`, 1px |

Other facts:

- A select state lifts z2 by 9 (`states.js` `Z2_SELECT_LIFT`), so a selected outline draws
  over its neighbors' separators.
- A select state style only overrides the keys it sets. A select `borderColor` without
  `borderWidth` keeps the normal width: 1px on heatmap, funnel, sunburst, and pie.

### Bar borders (`BarView.js` `getLineWidth` / `getLayout.cartesian2d`)

- A bar with a `borderColor` and a `borderWidth` is inset by `lineWidth / 2` on **every**
  side. The width is clamped to `min(borderWidth, barWidth, barHeight)`.
- So a bar narrower than its border loses all its fill: a background stroke covers it, and a
  transparent stroke leaves nothing to fill.
- A bar with only a `borderColor` (no width) gets zrender's default 1px stroke, centered on
  the edge, with no inset (probe B1).
- A bar with only a `borderWidth` draws no border at all (probe B2). There is no default
  `borderColor`, despite the "#000" in the ECharts docs.
- With a theme background `borderColor`, an author who sets only `borderWidth: 3` gets bars
  that shrink 1.5px per side and float 3px above the axis (`shots/author_border_width_only-light.png`).
  Today they get no border. Their border doesn't become "invisible"; it was already invisible.
  But their bars visibly change.

### Selection plumbing

- `useEChartsSelections.ts` binds `selectchanged` generically. There is no per-type code in
  `selectionModel.ts`.
- `restoreSelection` re-dispatches `{type: "select", seriesIndex, dataIndex}` for every
  persisted entry, on selection widgets only. Display-only charts keep `data[i].selected`
  untouched.
- So theme `select` styles apply to every series type with `selectedMode`.
- Verified with real clicks on treemap, sunburst, and pie with `on_select="rerun"`: the
  selection is reported, and the outline survives a rerun (`shots/click_selection-light.png`).

## Change 1: selection outlines (implement with modifications)

### Root cause

- `buildStreamlitEChartsTheme` gives `selectStyle` (`borderColor: bodyText`) to bar,
  pictorialBar, scatter, heatmap, graph, sankey, and funnel. It gives nothing to sunburst,
  pie, or treemap.
- ECharts has no select style for those three, so sunburst and treemap selections give no
  visual feedback.
- On heatmap, funnel, sunburst, and pie, the select color replaces a 1px background
  separator at the same width, so the outline is thin. Heatmap reads fine at 1px; funnel is
  faint. Both are clearer at 2px (`shots/sel_heatmap_funnel-*.png`, `shots/sel_sunburst-*.png`).

### Changes (`frontend/lib/src/components/elements/EChartsChart/CustomTheme.ts`, `buildStreamlitEChartsTheme`)

```ts
const selectStyle = { select: { itemStyle: { borderColor: colors.bodyText } } }
// Heatmap cells, funnel stages, sunburst segments, and pie slices are separated by a
// 1px border in the app background color. A selected item's outline replaces that
// border, so at 1px it only recolors the gap. 2px reads as an outline.
const separatedSelectStyle = {
  select: { itemStyle: { borderColor: colors.bodyText, borderWidth: 2 } },
}
```

- `heatmap`, `funnel`: `...selectStyle` becomes `...separatedSelectStyle`.
- `sunburst`, `pie`: add `...separatedSelectStyle`.
- `treemap`: add the key below, with a comment explaining why it differs:

  ```ts
  // A leaf tile's `borderColor` only fills a rect behind the tile, which the tile
  // covers unless its normal `borderWidth` insets it, and a select-state
  // `borderWidth` doesn't move the layout. The tile's own stroke keys outline it
  // instead. ECharts' TreemapView reads `strokeColor`/`strokeWidth`, but they aren't
  // in its typings, so recheck when upgrading ECharts.
  select: { itemStyle: { strokeColor: colors.bodyText, strokeWidth: 2 } },
  ```

- Update the `selectStyle` comment to name both variants.
- Keep bar, pictorialBar, scatter, graph, and sankey on `selectStyle`. Bar already gets
  ECharts' 2px. No evidence that the others need more.

### Rules

- **Author wins.** Theme keys sit under the option. ECharts merges per key, so an author's
  `select.itemStyle.borderColor`, `borderWidth`, `strokeColor`, or `strokeWidth` wins, at
  series, item, or `levels` level.
  - An author treemap with its own select `borderColor` and a level `borderWidth` (the
    portfolio terminal) also gets the theme stroke. They can opt out with
    `"strokeWidth": 0`. Acceptable.
- **`theme=None`.** `themeArg` is `undefined`, so ECharts' defaults are untouched.
- **Timeline and media variants.** These are theme keys, which apply to every series of that
  type, so `mapOptionSeries` isn't needed.
- **Mode toggle.** `bodyText` lives in the theme object, so `setTheme` recolors it.
  `restoreSelection` already re-dispatches selections after `setTheme`.

## Change 2a: pie slice separators (implement)

The ECharts pie default already has `itemStyle.borderWidth: 1` but no color, so no stroke
(probe P1). A theme `borderColor` draws a 1px gap in the app background, matching sunburst
and funnel. Verified on pie, donut, and rose, light and dark (`shots/pies-{light,dark}.png`).
Selected-slice preview with outline: `shots/sel_pie-*.png`.

```ts
// ECharts strokes pie slices 1px wide but leaves the color unset, so slices touch.
// The app background separates them, as for sunburst segments.
pie: {
  label: bodyTextStyle,
  itemStyle: { borderColor: colors.bgColor },
  ...separatedSelectStyle,
},
```

- Don't set `borderWidth` in the theme. ECharts' default 1px applies, as for sunburst and
  funnel.
- Author `itemStyle.borderColor`/`borderWidth` (series or item) wins. `borderWidth: 0`
  removes the gap.
- An author who set only `borderWidth` got no stroke before. Now they get a background gap
  of that width, which is reasonable.
- `theme=None` is unchanged. Timeline and media variants are covered by the theme.

## Change 2b: stacked bar gaps (drop as a default)

Evidence (`shots/stacked_*`, `shots/unstacked_dense_1500-*`, `shots/mixed_rounded-*`,
`shots/author_border_width_only-*`; probes B1–B5, L1):

- **Handoff mechanism** (theme `bar.itemStyle.borderColor = bgColor` + option `borderWidth: 1`
  on stacked series): the theme color alone strokes *every* bar.
  - Every bar snapshot changes.
  - Dense unstacked charts go blank (1,500 bars).
  - Author `borderWidth`-only bars shrink and float off the axis.
- **Narrower alternative found.** An option pass writing
  `{borderColor: "transparent", borderWidth: 1}` on stacked series only. It is
  mode-independent, so it can live in the option, and it leaves unstacked bars and authors
  untouched. It gives a 1px gap (`shots/crop-stacked_vertical-light.png`, right).
  - **It still breaks dense stacked bars.** ECharts insets the border on both axes, and a
    narrow bar has nothing left to fill. 365 daily stacked bars render as an **empty plot**
    with both mechanisms (`shots/stacked_dense_365-{light,dark}.png`).
  - A daily stacked chart over a year is a common dashboard chart.
  - A thin segment (1–3px) turns into a background band (`shots/stacked_thin_segment-dark.png`).
- No safe pixel-width guard exists at option-prep time. The prepared option doesn't depend on
  the chart width, on purpose, and a row-count cap is arbitrary in narrow columns.
- Built-in `st.bar_chart` stacks (Vega) have no gaps either.
- The benefit is aesthetic, and the failure mode is a blank chart. Per AGENTS.md
  ("keep fixes proportionate"), don't ship it as a default.

**Instead, document the opt-in** in `references/charts.md` (see Docs). Authors in a dual-mode
app can't use a background hex color, but `"transparent"` works in both modes.

If the owner still wants a default, these are the only rules that held up:

- `type: "bar"`, cartesian2d, non-empty `stack`.
- Author sets neither `itemStyle.borderColor` nor `itemStyle.borderWidth`.
- `large !== true`. This is redundant, since large mode never strokes, but it keeps the
  intent clear.
- Write `{borderColor: "transparent", borderWidth: 1}` via `mapOptionSeries` next to
  `withSoftAreaFill`.
- Add a cap on rows (for example 60) as a last-resort guard. With that cap, narrow
  `st.columns` still lose a large share of each bar.
- No theme key.

## Change 4: sankey contrast floor (implement with modifications)

### Root cause

`sankeyVisual.js` maps each node's value linearly onto `seriesModel.get("color")`. The theme
seeds that with `chartSequentialColors`, whose first entry sits next to the background by
convention. The smallest nodes get it: `#e4f5ff` on white is 1.12:1, `#004280` on `#171614`
is 1.80:1 (`shots/sankey-{light,dark}.png`, left: "Biogas" and "On-site solar").

### Contrast (`contrast.mjs`; repo helper: `color2k` `getContrast`, already used in `BaseButton/styled-components.ts` and `Card.tsx`)

Light ramp on `#FFFFFF`:

| Entry | blue10 | blue20 | blue30 | blue40 | blue50 | blue60 | blue70 | blue80 | blue90 | blue100 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Contrast | 1.12 | 1.25 | 1.47 | 1.79 | 2.22 | 2.87 | 3.90 | 5.49 | 7.51 | 10.04 |
| 3:1 floor | drop | drop | drop | drop | drop | drop | keep | keep | keep | keep |

Dark ramp on `#171614` (descending):

| Entry | blue100 | blue90 | blue80 | blue70 | blue60 | blue50 | blue40 | blue30 | blue20 | blue10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Contrast | 1.80 | 2.41 | 3.29 | 4.64 | 6.30 | 8.15 | 10.13 | 12.32 | 14.43 | 16.19 |
| 3:1 floor | drop | drop | keep | keep | keep | keep | keep | keep | keep | keep |

- The floor keeps 4 entries in light mode (`blue70`–`blue100`) and 8 in dark mode.
- Skill templates (`template_contrast.py`): light ramps keep 4–5; dark ramps keep 4–8.
- The light-mode ramp gets narrower, but the gradient still reads
  (`shots/sankey-light.png`, middle). Node height already encodes value, so color is a
  redundant cue there.
- 3:1 is WCAG 2.2 SC 1.4.11 (non-text contrast). A lower floor (2:1 keeps 6 light / 9 dark)
  is an open review question, not the recommendation.

### "Keep at least two"

Keep the two highest-contrast entries, in ramp order: the dark end of a light ramp, the light
end of a dark one. Floor = `min(3, second-highest contrast)`, which handles both directions
without branching. Custom ramps tested in `contrast.mjs`:

- Pastel on white, one passes: keeps `#fc8d59`, `#e34a33`.
- None pass: keeps the last two, `#9ecae1`, `#6baed6`.
- A 2-entry ramp keeps both. A 1-entry ramp is unchanged.

### Changes (`CustomTheme.ts`)

```ts
import { getContrast, transparentize } from "color2k"

/** WCAG 2.2's minimum contrast for graphical objects (SC 1.4.11). */
const MIN_GRAPHIC_CONTRAST = 3

/**
 * The colors with at least 3:1 contrast against `background`, keeping at least the
 * two highest-contrast colors in their original order.
 */
function withoutLowContrastColors(colors: string[], background: string): string[] {
  let contrasts: number[]
  try {
    contrasts = colors.map(color => getContrast(color, background))
  } catch {
    // The theme accepts any CSS color, and color2k can't parse all of them
    // (for example `oklch()`). Keep the ramp as configured.
    return [...colors]
  }
  const secondHighest = [...contrasts].sort((a, b) => b - a)[1] ?? 0
  const floor = Math.min(MIN_GRAPHIC_CONTRAST, secondHighest)
  return colors.filter((_, index) => contrasts[index] >= floor)
}
```

- In `sankey`, `color` becomes
  `withoutLowContrastColors(colors.chartSequentialColors, colors.bgColor)`.
- Update the sankey comment: the smallest node takes the first entry, which sits next to the
  page background, so entries too close to it are skipped.
- **Leave `gradientColor` (visualMap) on the full ramp.** A low end near the background is
  the intended convention for continuous scales.
- Sidebar charts get the sidebar theme's `bgColor` through `useEmotionTheme()`, so contrast
  is measured against the right surface.
- **Author wins.** A series `color`, a node `itemStyle.color`, or a `levels[].itemStyle.color`
  wins (`sankeyVisual.js` checks `itemStyle.color` first).
- `theme=None` is untouched. Timeline and media variants are covered by the theme. The mode
  toggle works because the theme is rebuilt and `setTheme` recolors, the same mechanism as
  today's mode-dependent `sankey.color`.

## Unit tests (`frontend/lib/src/components/elements/EChartsChart/CustomTheme.test.ts`)

`buildStreamlitEChartsTheme` describe:

1. Extend `it.each([...])("outlines a selected %s item in the body text color")` with
   `"sunburst"` and `"pie"`.
2. New `it.each(["heatmap", "funnel", "sunburst", "pie"])`: `select.itemStyle.borderWidth` is
   2, in light and dark.
   - Negative assertion: `bar` and `scatter` select styles have no `borderWidth` (ECharts'
     own width is kept).
3. New treemap test: `treemap.select.itemStyle` equals
   `{ strokeColor: bodyText, strokeWidth: 2 }` in light and dark.
   - Negative assertion: no `select.itemStyle.borderColor`, which would draw nothing.
4. Extend "separates funnel stages and sunburst segments with the app background" to `pie`
   (`pie.itemStyle.borderColor === colors.bgColor`, not white).
5. Replace "themes sankey links and seeds nodes from the sequential palette":
   - Light (`lightTheme.emotion`): `sankey.color` equals `chartSequentialColors.slice(6)`,
     and every entry has `getContrast >= 3`.
   - Dark: equals `chartSequentialColors.slice(2)`.
   - Negative assertion: `gradientColor` still equals the full ramp.
   - Keep the `lineStyle` assertions.
6. New `it.each` over custom ramps, built from `lightTheme.emotion` and `darkTheme.emotion`
   with `colors.chartSequentialColors` overridden:
   - One passing entry: keeps the two highest, in order.
   - None passing: keeps the last two.
   - A dark descending ramp: drops from the dark end.
   - An unparseable entry (`"oklch(70% 0.1 250)"`): ramp unchanged, no throw.

"Streamlit theme resolved by ECharts" describe (SSR via `renderThemed`; `ssr_probe.mjs`
confirms `data[i].selected` draws in SSR):

7. Render a treemap with `selectedMode: "single"` and `data[1].selected: true`.
   - `chart.renderToSVGString()` contains a path with `stroke` equal to `bodyText` and
     `stroke-width="2"`. Compare case-insensitively, because zrender may normalize hex.
   - Negative: the same treemap without `selected` contains no such stroke.
   - This guards the undocumented keys on ECharts upgrades.
8. Pie resolves `itemStyle.borderColor` to `bgColor` and keeps ECharts' `borderWidth` 1.
   - An author `itemStyle.borderColor: "#e45756"` wins.
   - A selected slice resolves `select.itemStyle.borderWidth` to 2.

No `EChartsChart.test.tsx` change is needed: no new memo inputs or option passes.

## E2E

Append both cases at the END of `e2e_playwright/st_echarts_chart.py`, after `c_stretch_bounded`,
so existing snapshots don't shift. Each gets one themed snapshot.

1. **`c_selected_outlines`**: one chart, no `on_select`, three series, each with
   `"selected": True` on "Beta". Preview: `shots/e2e_selected_outlines-{light,dark}.png`.
   - A treemap (`nodeClick: False`, `breadcrumb.show: False`, `left: "2%"`, `right: "68%"`,
     `top`/`bottom: "10%"`).
   - A sunburst (`nodeClick: False`, `radius: [0, "40%"]`). Optionally give Alpha two
     children so it differs from the pie.
   - A pie (`center: ["83%", "50%"]`, `radius: [0, "35%"]`, `label.show: False`).
   - Data: `[{"name": "Alpha", "value": 40}, {"name": "Beta", "value": 30, "selected": True},
     {"name": "Gamma", "value": 20}]`.
   - Covers: treemap outline, sunburst 2px outline, pie offset + outline + background
     separators.
2. **`c_sankey_small_nodes`**: the `repros/sankey_defaults` data. Five sources with weights
   40/30/20/4/2 → three sites → four uses, `nodeGap: 10`, `height=_HEIGHT`. Covers the
   contrast floor in both modes.

`st_echarts_chart_test.py`:

- Add both keys to the `snapshots` dict in `test_themed_snapshots`:
  - `st_echarts_chart-selected_outlines`
  - `st_echarts_chart-sankey_small_nodes`
- Bump `_EXPECTED_CHART_COUNT` from 43 to 45.
- Heatmap and funnel 2px are covered by unit tests only, following the
  minimal-snapshots-for-params convention.

**Existing snapshots that change: none.**

- No existing snapshot shows a selected heatmap, funnel, sunburst, pie, or treemap.
  `point_selected`/`point_unselected` is a bar, which keeps ECharts' 2px.
- `st_echarts_chart-funnel`, `-piecewise_heatmap`, and `-treemap` have no selection, and
  select styles only draw when selected.
- The only pie (`c_tooltip_pie_template`) is used for tooltip text, not snapshotted.
- There is no sankey in any e2e app.
- Other e2e apps with ECharts (`mega_tester_app.py`, `print_layout.py`,
  `config/disable_data_export.py`) use plain unstacked bars.
- For contrast: the dropped bar default, done the handoff's way, would have changed
  `basic_bar`, `arrow_dataset`, `custom_colors`, `brush_selected`, `brush_cleared`,
  `point_selected`, and `point_unselected`.
- Linux baselines for the two new cases need CI generation. Darwin snapshots are local only.

## Docs

Run `uv run ruff format --check .` after editing; ruff formats Python blocks in Markdown.

- **`lib/streamlit/.agents/skills/developing-with-streamlit/references/charts.md`**
  - "Chart selections" bullets (near "ECharts needs the selection keys in the spec"):
    > The theme outlines a selected ECharts item in the text color, 2px on heatmap cells,
    > funnel stages, pie slices, sunburst segments, and treemap tiles. Don't copy a fixed
    > `select.itemStyle.borderColor` from examples. On treemaps and sunbursts, set
    > `"nodeClick": False` so a click selects the node instead of zooming into it.
  - Apache ECharts bullets, after "Leave bar corners to the theme":
    > **Separate stacked bars only when they're wide.** Pie slices, sunburst segments,
    > funnel stages, and heatmap cells get background gaps from the theme; stacked bars
    > don't. For gaps between stacked segments, set
    > `"itemStyle": {"borderColor": "transparent", "borderWidth": 1}` on each stacked series.
    > It works in light and dark mode, unlike a background hex color. Skip it on dense
    > charts: ECharts insets every side of a bar by the border width, so narrow bars
    > disappear.
- **`references/theme.md`** "Chart colors": after "Categorical and sequential palettes apply
  to Plotly, Altair, Vega-Lite, and ECharts.", add:
  > ECharts sankey nodes skip sequential colors with less than 3:1 contrast against the
  > background (keeping at least two), so the smallest nodes stay visible.

  Leave the `chartDivergingColors` sentence to change 3.
- **`lib/streamlit/elements/echarts_chart.py`** docstring, theming paragraph (around
  line 1382, after the `chartSequentialColors` sentence):
  > Sankey nodes skip sequential colors with less than 3:1 contrast against the background.
  > Selected items are outlined in the theme's text color.
- **`specs/2026-07-06-echarts-chart/product-spec.md`** "Theming":
  - Colors bullet: sankey nodes use the sequential palette without entries below 3:1
    contrast against the background (at least two kept).
  - New "Separators and selection" bullet: pie slices, sunburst segments, funnel stages, and
    heatmap cells are separated by the app background. Selected items are outlined in
    `textColor`, 2px on those types and on treemap tiles. Stacked bars have no gaps,
    because ECharts insets bar borders on every side.
  - "Selections" section, at "ECharts renders the selected/brushed state itself": note that
    the theme supplies the outline, and a user `select` style wins.

## Open risks and follow-ups

1. **Undocumented treemap keys.** `strokeColor`/`strokeWidth` are untyped (absent from
   `echarts/types/dist/shared.d.ts`) and undocumented. They have existed in `TreemapView.js`
   for years. Unit test 7 catches a regression on upgrade.
2. **Heatmap column selection (handoff change 7).** On dataset heatmaps, a click outlines a
   whole column. A 2px outline makes that more visible. Land change 7 first or in the same
   release.
3. **Treemap/sunburst click behavior.** The default `nodeClick` zooms or re-roots on click,
   so a selection outline only shows on the zoomed view (`shots/click_selection-light.png`,
   left). Covered by the docs tip, not by code.
4. **Separate bug found.** Treemap and sunburst `data_indices` index ECharts' tree data,
   whose virtual root is index 0. Clicking "Beta", the second item of the author's flat list,
   returns `[2]`; a pie returns `[1]`. This contradicts the docstring ("address
   `series.data`"). File a follow-up issue; out of scope here.
5. **Light-mode sankey ramp narrowing** (4 of 10 entries). Decide the floor in review (3:1
   recommended).
6. **Pie with many tiny slices.** The 1px background stroke can swallow slices under about
   1px at the rim, as sunburst segments already do. Acceptable.
7. **PR labeling.** These change visible defaults. Treemap/sunburst selection feedback and
   sankey visibility are fixes, so suggest `[fix]` + `change:bugfix`, with the product spec
   updated in the same PR, so AI review doesn't block on "new behavior without spec".
8. **Unrelated observation (unverified).** In the preview, `st.context.theme.type` returned
   `"light"` on a `--theme.base dark` server, even though the page rendered dark. It may only
   update after a rerun. Worth a quick look by whoever owns `st.context`.

## Implementation checklist

1. `CustomTheme.ts`:
   - Add `getContrast` to the `color2k` import.
   - Add `MIN_GRAPHIC_CONTRAST` and `withoutLowContrastColors`.
   - Add `separatedSelectStyle`.
   - Make the `heatmap`, `funnel`, `sunburst`, `pie`, `treemap`, and `sankey` theme edits
     above, and update the comments.
2. `CustomTheme.test.ts`: tests 1–8.
3. Append the e2e cases; update `_EXPECTED_CHART_COUNT` and the snapshots dict.
4. Docs: `charts.md`, `theme.md`, the docstring, and the product spec.
5. `make check`, then `make run-e2e-test st_echarts_chart_test.py`. Generate Linux baselines
   in CI.
