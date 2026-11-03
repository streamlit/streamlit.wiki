# st.echarts_chart: overlapping time-axis labels (Phase 1 research)

Branch `fix/echarts-hide-overlapping-axis-labels` (= `origin/develop` at 5e04736d45). ECharts **6.1.0** (`frontend/node_modules/echarts/package.json`).

**Verdict: feasible in this repo.** The fix is a theme default. ECharts merges it under the user's option one field at a time, and it changes none of the snapshotted e2e charts.

## Artifacts

| File | What |
|---|---|
| `work-tmp/debug/echarts_time_overlap.py` | Repro app: the reporter's canvas chart plus SVG pairs (`base` vs `hide`, where `hide` adds `axisLabel.hideOverlap: true` to the listed axes) for time, value, log, and category cases, plus replicas of the snapshotted e2e charts |
| `work-tmp/debug/measure_labels.py` | Playwright: lists `svg text` boxes per axis, counts overlapping pairs, and diffs texts and paths between base and hide |
| `work-tmp/debug/label_measurements.json` | Chromium measurements, with real Source Sans fonts |
| `work-tmp/debug/repro_canvas_develop.png` | The reporter's chart on develop (canvas, 320px), labels run together |
| `work-tmp/debug/repro_c_time_bar__{base,hide}.png`, `repro_c_time_bar_310__*.png` | SVG at 320px and 310px, without and with the flag |
| `work-tmp/echarts_hide_overlap_scratch.test.ts.txt` | Copy of the scratch vitest that rendered with SSR (deleted from `frontend/`) |
| `work-tmp/echarts-ssr-results.json` | SSR results (merge semantics, theme-key lookup, ticks, edge cases, e2e SVG diff) |

The scratch vitest needed `echarts.setPlatformAPI({measureText})`. `vitest-canvas-mock` measures every string as 1px per character, so labels never overlap in plain jsdom tests. I used zrender's Helvetica width table scaled ×0.9, which matches Chromium's 26.9px for "13:26". A Phase 3 unit test that asserts the number of drawn labels needs the same override.

## 1. Repro on develop: confirmed

Chromium, Streamlit theme, container `width=320`/`310`, `height=340`:

| Chart | Drawn x labels | Overlapping pairs |
|---|---|---|
| develop, 320px | 14 (13:26, 13:28, …, 13:52, every 2 min). Each is 26.9px wide at a 17.6px pitch, so each pair overlaps by 9.3px | **13** |
| with `hideOverlap: true`, 320px | 7: 13:28, 13:32, …, 13:52, even 8.4px gaps | 0 |
| develop, 310px | 14 | **13** (overlap of 9.9px) |
| with `hideOverlap: true`, 310px | 4: 13:28, 13:36, 13:44, 13:52, even 40.9px gaps | 0 |

- The time scale picks ticks from `splitNumber` (6) and the data span, not from pixel width (`Time.js` `getMinutesAndSecondsInterval`). That is why the axis draws a tick every 2 minutes at any width.
- The y value axis is the same in both variants (8 labels, 0 overlaps).
- **The reporter's 5 labels reproduce only in plain ECharts.** Their 13:26, 13:32, …, 13:50 is exactly what SSR draws at 310px with no Streamlit option defaults.
  - Streamlit's default `grid.outerBoundsMode: "same"` makes ECharts lay the axis out twice (an estimate pass, then a final pass), which changes which labels it keeps (see "Surprises"). That gives 4 labels at 310px.
  - With `outerBoundsMode: "none"` it draws 7 labels (13:26, 13:30, …). With `textBorderWidth: 0` it also draws 7.
  - Every variant has no overlaps and even spacing.

## 2. Theme flag and user overrides

### Where ECharts merges the theme

`lib/coord/axisModelCreator.js:65-72`, `AxisModel.prototype.mergeDefaultAndTheme`:

```js
merge(option, themeModel.get(axisType + 'Axis'));   // line 69
merge(option, this.getDefaultOption());
```

- zrender `merge(target, source, overwrite=false)` (`zrender/lib/core/util.js:93`) recurses into plain objects. It only writes keys missing from `target` (`overwrite || !(key in target)`).
- So the theme's `axisLabel` fills gaps inside the user's `axisLabel` one key at a time. It never replaces the user's object.
- The key is chosen by the axis **type** (`value`/`category`/`time`/`log`), not by the component (`x`, `y`, `single`, …). See item 4.

### Measured in SSR

Theme = Streamlit light theme with `{timeAxis, valueAxis, logAxis}.axisLabel.hideOverlap: true` spread in. Size 310×340, with `applyStreamlitOptionDefaults` and the formatter passes applied, as `EChartsChart` does.

| Case | Resolved `axisLabel` | Drawn x labels |
|---|---|---|
| Streamlit theme, no flag | `hideOverlap` undefined | 14, 13 overlapping pairs |
| Theme flag | `hideOverlap: true` | 4, 0 overlaps |
| Theme flag + user `xAxis.axisLabel.hideOverlap: false` | `false` | 14, identical to no flag (the vitest asserts this) |
| Theme flag + user `formatter: "{HH}:{mm}"` | `hideOverlap: true`, formatter kept, `color: #808495` and `textBorderWidth: 2` still from the theme | 4 (13:28, 13:36, 13:44, 13:52), 0 overlaps; without the flag 14 / 13 |
| Theme flag + user function formatter | `hideOverlap: true`, the function kept | 7 (28m … 52m), 0 overlaps; without the flag 14 / 13 |
| Theme flag + user `axisLabel: {color: "#ff0000", fontSize: 10}` | `hideOverlap: true`, red color kept | 7, 0 overlaps |

Theme switches and later merges keep this order. A chart created with the flag still resolves `true` after `chart.setTheme(darkFlagTheme)`, and the label color switches to the dark gray (`#e6eaf1`). A user `false` still resolves `false` after `setTheme`, with 14 labels. A later `setOption({xAxis: {axisLabel: {hideOverlap: false}}})` resolves `false`. `EChartsChart` calls `setTheme` when the app switches between light and dark.

### Where `hideOverlap` runs (`lib/component/axis/AxisBuilder.js`)

- `_resetCfgDetermined` reads `optionHideOverlap: axisModel.get(['axisLabel','hideOverlap'])` (l.262).
- `layOutAxisTickLabel` (l.595-616) runs `fixMinMaxLabelShow(axisModel, labels, optionHideOverlap)` (l.603). When the flag is truthy, it then runs `hideOverlap(labels not yet ignored)` from `label/labelLayoutHelper.js:389`.
  - `hideOverlap` sorts by `suggestIgnore`, then by `priority` (highest first), and keeps labels greedily. A label that touches an already kept one is hidden (`touchThreshold: 0.05`, label `textMargin` [0, 3] included).
- **Time-axis priority:** `buildAxisLabel` sets `z2 = 10 + tick.time.level` (l.902), and the label priority is `z2` (l.976). `Time.js:503` assigns `level: maxLevel - i`, so coarser-unit ticks (e.g. hour or day boundaries) win over minute ticks.
  - In the repro every tick is level 0, so ECharts keeps the earliest labels in sort order.
  - The `notNice` ticks at the data extent (13:25, 13:54) are hidden by `fixMinMaxLabelShow` before `hideOverlap` runs.
- **Ticks are hidden with their labels.** `axisTickLabelDetermine` calls `syncLabelIgnoreToMajorTicks` (l.467, l.731), which hides the major tick of each hidden label unless `minorTick.show` is set.
  - SSR, 320px with `splitLine.show: true`: 15 ticks become 8, split lines stay at 16. With minor ticks shown, every major tick is kept.
  - Chromium: 53 → 46 SVG paths for the repro.
  - So the reporter's "ticks … stay" is wrong for ECharts 6.1. Only split lines stay. This is ECharts' intended "no tick without a label" behavior and looks fine.

## 3. Value and log axes

Chromium, `base` → `hide`:

| Case | Base | With flag |
|---|---|---|
| Vertical value y axis, 340px (repro) and 300px | 8 / 5 labels, no overlap | identical |
| Value y axis at 120px tall with 10,000,000 labels (SSR) | 6, no overlap | identical |
| Horizontal value x axis, 1,000,000-scale, 320px | 0, 1M, 2M, 3M, 4M, **3 overlapping pairs** | 0, 1,000,000, 3,000,000: no overlap, **uneven** steps |
| Same at 240px | 5 labels, 3 overlapping pairs | 2,000,000, 4,000,000 |
| Log y axis, 340px | 8 labels (1 … 10,000,000) | identical |
| Log x axis, 320px | 7 labels, 1 overlapping pair (100,000 / 1,000,000) | 1, 10, 100, 1,000, 100,000: no overlap, uneven |
| Non-nice `min: 3, max: 97` (x) and `min: 0, max: 105` (y) | x: 3 … 97; y: 0 … 100 (105 already hidden) | identical |
| Same with `showMinLabel` / `showMaxLabel: true` | y shows 105 and hides 100 | identical |
| **x `min: 0, max: 104`, 704px** | 0 … 100, **104**, 6.4px gap, no overlap | **104 is hidden**, along with its tick |
| `customValues: [0, 1, 2, 50, 100]`, 320px (SSR) | all 5 drawn, 3 overlapping pairs | 2, 50, 100 |

Findings:

- **ECharts already hides colliding min/max labels on value axes.** `fixMinMaxLabelShow` always runs (except on a category axis that shows every label). With `showMinLabel`/`showMaxLabel` unset, it hides the outermost label when it intersects its neighbor. It also always hides time-scale `notNice` extent labels.
- **The flag makes that check stricter.**
  - Without the flag, ECharts tests the min/max pair with zero margins (`marginForce [0,0,0,0]`, the code says "for backward compatibility").
  - With the flag, the default label margins (3px a side) count. So a user-set non-nice `max`/`min` label within about 6px of its neighbor, but not touching, is now dropped (the `max: 104` case).
  - This is the only measured case where the flag hides a label that did not overlap. The fix is `showMaxLabel: true`, which hides the inner neighbor instead, or `hideOverlap: false`.
- **`showMinLabel`/`showMaxLabel` keep working.**
  - `true` hides the inner neighbor instead of the extreme label.
  - `false` always hides the extreme label.
  - `null` decides automatically.
  - Afterwards `hideOverlap` runs with equal priority for all value labels. In theory it could still hide a forced extreme label that collides with a label kept earlier, but no measured case did (a forced 5,000,000 was kept).
- **`customValues`:** without the flag, ECharts skips the automatic min/max hiding when `customValues` is set (`if (!optionHideOverlap && customValuesOption) return`). With the flag, the user's custom labels are thinned too. They did overlap in that case, and `hideOverlap: false` restores them.
- **Uneven thinning on value and log axes.** Greedy hiding with equal priority can leave uneven steps (0, 1M, 3M). That is better than overlapping text.

## 4. Category, polar, single, and parallel axes

**Category axes.** `categoryAxis.axisLabel.interval: "auto"` already estimates a non-overlapping step (`axisTickLabelBuilder`).

| Case | Base | With flag |
|---|---|---|
| Long labels, 320px, auto interval | 2 (Electronics, Toys), no overlap | **identical** |
| User `interval: 0` | 8, 7 overlapping pairs | 4 |

So on category axes the flag would change output only when the author explicitly asked for every label. Leaving `categoryAxis` out is right.

**The `singleAxis`/`parallelAxis`/`angleAxis`/`radiusAxis` theme keys are never read.** All of these axes are built by `axisModelCreator`, whose `mergeDefaultAndTheme` override reads only `themeModel.get(axisType + 'Axis')`. The base `ComponentModel.mergeDefaultAndTheme` that reads `theme[mainType]` never runs for them.

SSR proof: a theme that tags each key with `axisLabel.formatter: "from-<key>"`.

| Axis | Formatter it resolves |
|---|---|
| `singleAxis {type:"time"}` (themeRiver) | `from-timeAxis` |
| `singleAxis {type:"value"}` | `from-valueAxis` |
| `parallelAxis` (default value type) | `from-valueAxis` |
| `parallelAxis {type:"category"}` | `from-categoryAxis` |
| `angleAxis {}` / `radiusAxis {}` | `from-valueAxis` (no data, so the type defaults to value) |

Consequences:

- **The flag on `timeAxis` already reaches a time-typed single axis.** A themeRiver with minute data at 320px: 14 labels with 13 overlapping pairs become 7 (13:26, 13:30, …) with 0 overlaps.
- It also reaches value-typed `parallelAxis`, `radiusAxis`, and `singleAxis`. Their views use `AxisBuilder`, so the flag takes effect there.
- `AngleAxisView` draws its own labels and ignores `hideOverlap`, so the angle axis is unaffected.
- Radar indicator axes read the `radar` theme key, so they are unaffected.

**Recommendation:**

- Do **not** add the flag to `singleAxis`/`parallelAxis` (or the polar keys). It would do nothing in ECharts 6.1, and time- and value-typed single/parallel axes already get it through `timeAxis`/`valueAxis`/`logAxis`.
- The existing `CustomTheme.ts` comments (`buildAxisDefaults` doc, "Polar coordinate axes.", "Single axis (e.g. themeRiver…)") and the unit test "themes the non-cartesian axes (polar, parallel, single)" describe keys ECharts never reads. That is harmless today because every key holds the same object.
- Cleaning that up is optional and separate. Do not grow this fix for it. If Phase 3 touches nearby comments, it should not claim the single/parallel keys add anything.
- If Phase 3 uses `{...axisDefaults, axisLabel: {...}}` for time/value/log, the existing `toBe(echartsTheme.categoryAxis)` identity assertions for angle/radius/single stay true, because `categoryAxis` is unchanged.

## 5. Option-level defaults: nothing overrides a theme `hideOverlap`

- Only `buildAxisDefaults` in `CustomTheme.ts` writes `axisLabel` (theme level). `grep axisLabel|hideOverlap` over `frontend/lib/src` (excluding tests) and `lib/streamlit` (excluding the bundled `static/`) finds that one spot, plus one formatter in a skill template app.
- `applyStreamlitOptionDefaults` / `fillOptionDefaults` write `aria`, title styles, control layout, `grid` (`left`/`right`/`top`/`bottom`, `outerBoundsMode: "same"`), and inside funnel/pie labels. They never write `axisLabel`.
- `applyTimeLabelFormatters` (`tooltipFormatters.ts:430`) writes `xAxis/yAxis[*].axisPointer.label.formatter` on time axes, not `axisLabel`.
- `applyLargeDataDefaults` writes series `large`/`showSymbol` only. `applyTooltipFormatters` writes tooltip formatters. `applyAltToOption` writes `aria`.
- `lib/streamlit/elements/echarts_chart.py` doesn't touch axis options.
- The `grid.outerBoundsMode: "same"` default does interact with which labels are kept (item 1 and "Surprises"), but it does not override the setting.

## 6. E2E snapshots at risk: none expected

Tracked linux snapshots of ECharts charts:

- `st_echarts_chart_test/`, all 704×300 (or 301):
  - Category x axis with a value y axis: `basic_bar`, `line_multi`, `custom_colors`, `point_selected`/`point_unselected` (`selection_chart`, y `max: 100`), `brush_selected`/`brush_cleared` (`brush_chart`, custom grid, y `max: 100`), `arrow_dataset` (chromium, firefox, webkit).
  - No cartesian axes: `gauge`, `radar`, `funnel`.
- `print_layout_test/print_layout-stacked_chart_row` snapshots the `chart_row_group` (`st.bar_chart`/`st.line_chart`), not the ECharts row.
- `mega_tester_app_test` takes no snapshots.
- No other e2e app uses `st.echarts_chart`.

Evidence:

- **SSR at 704×300** with the light theme, with and without the flag: x/y label texts and boxes are identical. The whole SVG is byte-identical once the per-instance `zr-cls-N` class ids are normalized, for `basic_bar`, `line_multi`, `custom_colors`, `selection_chart`, `brush_chart`, and `arrow_dataset`.
- **Chromium replicas** (same options, SVG renderer, flag on the value y axis): every `svg text` box and every `path` `d` attribute is identical for the same six charts, plus the `print_layout` ECharts chart at 344×200.
- Gauge, radar, and funnel don't use the cartesian axis theme keys.
- **Non-snapshot e2e assertions:**
  - `test_large_data_defaults` counts `svg path` on `c_dense_line`, a 2001-minute time axis. Hidden labels also hide their ticks, so the path count can drop by a few. The test's bounds (`0 < count < 100`, `>= 2001` for the opt-out, a relative increase on hover) still hold.
  - `test_arrow_dataset_chart_and_show_data` reads category labels, which are unaffected.

## Surprises

1. **Label selection depends on the double layout pass.**
   - With `outerBoundsMode: "same"` (Streamlit's default), the axis is laid out in an estimate pass and then a final pass. The final pass marks the labels the estimate pass hid as `suggestIgnore`.
   - The ECharts 6.1 source comment calls `suggestIgnore` "the lowest priority in ignore-if-overlap strategy". The comparator `(b.suggestIgnore?1:0) - (a.suggestIgnore?1:0)` actually sorts those labels **first**, so they are kept first. This looks like an inverted comparator upstream.
   - Effects:
     - At 310px Streamlit keeps 4 labels (13:28 … 13:52, every 8 min) where 5 would fit, which is the reporter's plain-ECharts result.
     - The first kept label is 13:28 rather than 13:26.
     - Value axes can come out uneven (0, 1M, 3M).
   - There is no overlap and nothing breaks, so this is not a blocker. An upstream issue is optional.
2. **Major ticks of hidden labels are hidden too** (`syncLabelIgnoreToMajorTicks`). Split lines stay. This contradicts the issue text.
3. **The flag makes min/max label hiding stricter** on value axes (label margins count). The `max: 104` label at 704px is dropped although it is 6.4px from its neighbor. This is rare (it needs a user-set non-nice extreme next to a nice tick), and `showMaxLabel: true` or `hideOverlap: false` fixes it.
4. **Theme keys never read by ECharts:** `singleAxis`, `parallelAxis`, `angleAxis`, `radiusAxis` (item 4).
5. A jsdom unit test must override `measureText`. Otherwise every label measures 1px per character and no overlap can happen.
