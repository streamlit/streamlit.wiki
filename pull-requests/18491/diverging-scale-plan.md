# Plan: diverging colors for ECharts visualMaps centered on zero (handoff change 3)

Phase 1 output (research, reproduce, plan). Nothing is implemented. Worktree base: develop @ d69b1e3454.

## Verdict

**Implement, with modifications.** The problem is real and the mechanism (a per-chart boolean in the
`themeArg` memo, applied through `setTheme`) works. The handoff's rule for which visualMaps count is
wrong in two places (any `inRange` blocks the fallback; `outOfRange` doesn't), and it misses
`target.inRange`, `pieces`/`categories`, and timeline/media overrides. The exact predicate is below.

## Evidence

### Today's rendering reproduces the problem

App: `work-tmp/research-diverging/app.py`, served from the production build in `lib/streamlit/static`
(light on :8945, dark on :8946 via `--theme.base dark`; both logs showed their Local URL).
Screenshots: `work-tmp/research-diverging/shots/` (`shoot.py`).

| Case | Light | Dark | Finding |
| --- | --- | --- | --- |
| 1. Correlation heatmap, `visualMap: {min: -1, max: 1}`, today | `light-c_sym_today.png` | `dark-c_sym_today.png` | Sequential ramp hides the sign. In light mode −0.75 is the palest cell and reads as "weak". In dark mode −0.75 is dark blue and +1 is near-white. |
| 2. Same spec, `inRange.color` = default `chartDivergingColors` (preview) | `light-c_sym_preview.png` | `dark-c_sym_preview.png` | Negatives red, positives blue, ≈0 a light gray-lavender. Readable in both modes, and labels stay legible. |
| 3. Asymmetric `min: -0.2, max: 1`, today | `light-c_asym_today.png` | `dark-c_asym_today.png` | Sequential. This stays as it is. |
| 4. Asymmetric with a linear diverging map | `light-c_asym_diverging.png` | `dark-c_asym_diverging.png` | Misleading: the neutral midpoint lands at 0.4, so 0.01 and 0.11 look negative (red). This shows why asymmetric ranges must be excluded. |
| 5. `inRange.symbolSize`-only visualMap on a 3-series scatter | `light-c_size_only.png` | `dark-c_size_only.png` | Series keep the categorical colors. Not affected. |
| 6. Piecewise `splitNumber` 5 over −1..1, diverging (preview) | `light-c_piecewise_preview.png` | `dark-c_piecewise_preview.png` | Reads well: the middle piece (−0.2..0.2) gets the neutral color. |
| 7/8. Calendar heatmap −10..10, today vs preview | `*-c_calendar_today.png`, `*-c_calendar_preview.png` | same | The preview is clearly better. Calendar needs no special handling. |

Full pages: `shots/light-full.png`, `shots/dark-full.png`.

### ECharts 6.1.0 source and probes

Probe: `work-tmp/research-diverging/probe_echarts.py` (results: `probe_echarts.json`), which runs the
bundled `frontend/node_modules/echarts/dist/echarts.js` in headless Chromium.

- **Only reader of `gradientColor`:** `lib/component/visualMap/VisualMapModel.js:317`, inside
  `completeVisualOption` → `completeSingle` (default value in `lib/model/globalDefault.js:59`).
  Nothing else in `lib/` reads it, so changing the theme's `gradientColor` affects only visualMaps.
- **The fallback rule** (`completeSingle`, applied to `target` and `controller` separately). The
  option's `inRange`/`outOfRange` are merged into `target`/`controller` without overriding them.
  Then the legacy `color` array (reversed) is used if there is no `inRange`. Otherwise
  `base.inRange = base.inRange || { color: gradientColor }`. So the **series** (target) takes
  `gradientColor` iff the option has no `inRange`, no `target.inRange`, and no `color` array. This is
  exactly the `usesGradientFallback` check in `withSpecGradientColor` today. Probe results:
  - `inRange: {symbolSize}`, `{opacity}`, `{colorAlpha}`, `{colorLightness}`, and even `inRange: {}`
    → **no** gradient. The series keeps its own color (alpha/lightness vary it).
  - `outOfRange` only → **uses** the gradient for `inRange`.
  - `target.inRange` only → the series gets no gradient, but the **controller** (the drawn bar) still
    gets it. This is existing ECharts behavior.
  - `controller.inRange` only → the series still uses the gradient.
  - Legacy `color: [hi…lo]` → used reversed; no gradient.
- **min/max:** the defaults are `min: 0, max: 200` (`VisualMapModel.defaultOption`). `resetExtent`
  is `asc([min, max])`, with no data-driven extent. Numeric strings (`"-1"`, `"1"`) map like numbers.
- **Continuous:** linear lerp over `[min, max]` across the color list. With 10 entries, 0 on a
  symmetric range lands between entries 4 and 5. With the default list that is
  `rgb(211,210,227)` (the blend of `#ffc7c7` and `#a6dcff`). Out-of-`range` values use `outOfRange`.
- **Piecewise `splitNumber` mode:** evenly split `[min, max]`. Color is picked by **piece index**
  (`normalizers.piecewise`: `linearMap(pieceIndex, [0, n-1], [0, 1])`).
  - Odd split (default 5): the piece containing 0 gets the exact neutral.
  - Even split (4): 0 falls in the `[-0.5, 0]` piece and gets light red (`#ff8c8c`).
  - `minOpen` without `maxOpen` adds a piece and shifts the colors (0 → light blue `#8accff`).
- **`pieces` mode:** `min`/`max` are ignored (extent stays 0..200), and the color comes from the
  piece index. Symmetric `min`/`max` therefore says nothing about such a map, so it must not count
  as zero-centered.
- **`categories`:** the color is the gradient entry at the category index. These are not numeric
  scales.
- **Spec `gradientColor` shorter than the theme's** is merged by index with the theme list (probe:
  `["#ffffff","#ff0000", …theme entries 3–10]`). That is why `withSpecGradientColor` exists. With a
  spec `gradientColor`, the hint must stay off so that behavior is exactly today's.
- **Timeline:** `options[1].visualMap: {min: 0, max: 1}` changes the extent per tick (tick0 −1..1,
  tick1 0..1). One theme per chart can't follow the ticks.
- **`setTheme` with a new `gradientColor`** recolors in place and keeps the option. A following
  `setOption(…, {notMerge: true})` keeps the new theme (`setOption` re-inits the model with
  `this._theme`). Probe `setTheme` / `setTheme_then_setOption`.
- `setTheme` (`lib/core/echarts.js:513`) runs `ecModel.setTheme` → `_resetOption('recreate')` → `update`
  without `zr.flush()`. `setOption` flushes synchronously (`:500`). When both run in one effect
  flush, only the final state is painted.

### `chartDivergingColors`

- `EmotionThemeColors.chartDivergingColors: string[]` (`frontend/lib/src/theme/types.ts:96`). The
  default comes from `defaultDivergingColorsArray` (`theme/getColors.ts:254`): `red100, red90, red70,
  red50, red30, blue30, blue50, blue70, blue90, blue100` = `#7d353b … #ffc7c7, #a6dcff … #004280`.
  There is **no light/dark branch**: the list is the same in both modes. The sequential ramp, by
  contrast, is reversed in dark mode.
- Custom: `theme.chartDivergingColors` in any theme section, validated to exactly 10 colors
  (`theme/utils.ts:1084-1103`), with a warning and the default on failure. `[theme.dark]` can set a
  per-mode list, which a light/dark `setTheme` then picks up.
- **Order = negative first.** Plotly (`streamlit_plotly_theme.py:200`) maps stop 0.0 → `DIVERGING_0`.
  Vega-Lite maps the domain low end to the first range entry (`range.diverging`,
  `ArrowVegaLiteChart/CustomTheme.tsx:101`). ECharts `inRange.color` is ordered low → high. So passing
  the list as-is gives red = negative and blue = positive in all three libraries.
- **When the other libraries use it:** Vega-Lite only with an explicit `scale.domainMid`
  (`vega-lite/src/compile/scale/range.ts:350`), which gives a piecewise domain. Plotly Express uses it
  when the author passes `color_continuous_midpoint`. ECharts visualMaps have no midpoint option, so
  a symmetric `min`/`max` is the closest equivalent of "the author declared zero as the midpoint".
- **Neutral midpoint:** a 10-entry list has no middle entry. ECharts, Plotly, and Vega all blend
  entries 4 and 5, giving `#d3d2e3`, a light neutral gray. It reads as neutral in light mode
  (close to the background). In dark mode it reads as a bright neutral, and the extremes
  (`#7d353b`, `#004280`) are the dark end. The screenshots confirm it stays legible, and Plotly and
  Vega show the same thing in dark mode.

### Component flow (`EChartsChart.tsx`)

- `themeArg` (`:410`) is memoized on `[element.theme, theme]`. `themeArgRef` is updated in a layout
  effect, so the create effect (`:537`) initializes with the latest theme. `appliedThemeRef` tracks
  the identity the live instance has.
- Effect order is declaration order: the **theme effect (`:584`) runs before the option effect
  (`:611`)**. When one rerun changes both the spec and the hint:
  1. `setTheme(newTheme)` runs on the old option model, then `restoreSelection`.
  2. `setOption(newOption, notMerge)` runs with marker entry animations stripped, then
     `restoreSelection`.

  ECharts paints once, at the `setOption` flush.
  - Entry animations aren't replayed: `setTheme` is the light/dark path that already avoids that,
    and the option effect strips marker entry animations as for any spec change.
  - The first `restoreSelection` runs against the old model. Its brush hit-test matches the
    persisted state, so it returns early and writes nothing.
  - If the previous option had failed (`failedInstanceRef`), the theme effect skips. The option
    effect then bumps `instanceGeneration`, and the new instance is created from `themeArgRef`,
    which already carries the new hint.
- `preparedOption` (`:447`) deliberately rebuilds only on layout tokens. No change is needed there:
  the hint lives in the theme object, never in the option, which follows the handoff constraint.
- **The hint must be its own boolean memo** keyed on `[element.theme, option]`. If the predicate ran
  inside the `themeArg` memo, `themeArg` would get a new identity on every spec change, and every
  rerun with new data would call `setTheme`.

### What the product spec promises today

`specs/2026-07-06-echarts-chart/product-spec.md` "Theming" → Colors: "continuous scales (`visualMap`)
use `theme.chartSequentialColors`", and it names only the categorical and sequential config options.
`references/theme.md` says outright: "ECharts does not read `chartDivergingColors`".

## Exact predicate

In `frontend/lib/src/components/elements/EChartsChart/CustomTheme.ts`:

```ts
/**
 * True when ECharts gives this visualMap's series the global
 * ``gradientColor``: it has no ``inRange`` (any visual, even only
 * ``symbolSize``), no ``target.inRange``, and no legacy ``color`` list. See
 * ``completeVisualOption`` in ECharts' ``VisualMapModel``. ``outOfRange`` and
 * ``controller`` don't change this.
 */
function usesGradientColorFallback(visualMap: Record<string, unknown>): boolean {
  return (
    visualMap.inRange === undefined &&
    get(visualMap, ["target", "inRange"]) === undefined &&
    !Array.isArray(visualMap.color)
  )
}

/**
 * True when a visualMap maps a numeric range centered on zero, such as -1 to
 * 1. ``pieces`` and ``categories`` pick colors by piece index rather than by
 * ``min``/``max``, so they don't count.
 */
function isZeroCenteredScale(visualMap: Record<string, unknown>): boolean {
  const { min, max, pieces, categories } = visualMap
  return (
    typeof min === "number" &&
    typeof max === "number" &&
    min < 0 &&
    max === -min &&
    categories === undefined &&
    !(Array.isArray(pieces) && pieces.length > 0)
  )
}

/** True when a timeline tick or ``media`` override declares a visualMap. */
function hasVisualMapOverride(option: EChartsOptionObject): boolean {
  const overrides: unknown[] = Array.isArray(option.options) ? [...option.options] : []
  for (const level of [option, option.baseOption]) {
    const media = isPlainObject(level) ? (level as EChartsOptionObject).media : undefined
    if (Array.isArray(media)) {
      overrides.push(...media.map(entry => (isPlainObject(entry) ? entry.option : undefined)))
    }
  }
  return overrides.some(
    override => isPlainObject(override) && (override as EChartsOptionObject).visualMap !== undefined
  )
}

/**
 * True when the chart's visualMaps should take the diverging palette: at
 * least one visualMap takes the theme's ``gradientColor``, and each one that
 * does maps a range centered on zero. ECharts has one ``gradientColor`` per
 * chart, so one other range keeps the sequential palette for all of them. A
 * spec ``gradientColor`` wins, and timeline ticks or ``media`` overrides
 * that redefine a visualMap keep the sequential palette.
 */
export function usesDivergingColorScale(option: EChartsOptionObject): boolean {
  const chart = isPlainObject(option.baseOption)
    ? (option.baseOption as EChartsOptionObject)
    : option
  if (chart.gradientColor !== undefined || hasVisualMapOverride(option)) {
    return false
  }
  const colorMaps = toComponentList(chart.visualMap).filter(usesGradientColorFallback)
  return colorMaps.length > 0 && colorMaps.every(isZeroCenteredScale)
}
```

`withSpecGradientColor` switches its inline check to `usesGradientColorFallback(entry)`, so both
functions share one rule.

### Edge-case decisions

| Case | Decision | Why |
| --- | --- | --- |
| Symmetric continuous `min: -m, max: m`, no colors | **Diverging** | Main case. |
| `show: false`, `dimension` set, `seriesIndex`, `calculable`, `range`, `inverse` | Diverging if the range is symmetric | None of these change the mapping. |
| Piecewise `splitNumber` over a symmetric range | **Diverging** | Colors by piece index over an evenly split range. Odd splits put 0 in the neutral piece. Even splits put exact zeros in the `[-x, 0]` piece (light red). That comes with binning, and the legend shows the bin. Accepted. |
| Piecewise with only one of `minOpen`/`maxOpen` | Not special-cased | Shifts the colors one piece. Rare. Accepted (see risks). |
| `pieces` (even straddling zero), `categories` | **Sequential, and blocks the hint** | `min`/`max` don't drive the colors. Pieces can be asymmetric around 0. |
| Asymmetric signed (`-0.2..1`), unsigned, missing `min`/`max` (0..200 default), non-number `min`/`max` | **Sequential, and blocks the hint** | A linear map would put the neutral at a nonzero value (`*-c_asym_diverging.png`). Strings are rare in JSON specs, so they are treated conservatively. |
| `inRange` with any key, `target.inRange`, legacy `color` array | Ignored (doesn't count either way) | They don't use `gradientColor` for the series. |
| `outOfRange` only, `controller.inRange` only | Counts | The series still uses `gradientColor`. |
| Several fallback maps, mixed symmetric/asymmetric | **Sequential** | One shared `gradientColor`, so the safe choice wins. |
| Spec `gradientColor` (root, or `baseOption` on a timeline) | **No hint** | `withSpecGradientColor` keeps winning, and the global merge stays as it is today. |
| Timeline `baseOption.visualMap` | Read like a root visualMap | ECharts reads the chart from `baseOption`; root keys beside it are ignored (`OptionManager.parseRawOption`). |
| `options[*].visualMap`, `media[*].option.visualMap` (root or `baseOption`) | **No hint** | The extent can change per tick (probed). Rare. Today's behavior is the safe default. |
| Calendar heatmaps | Same rule | `*-c_calendar_preview.png`. |
| Treemap/sankey value colors | Unaffected | They use the series `color` list, not `gradientColor`. |

## Changes

### `CustomTheme.ts`

- Add the four helpers above. Export only `usesDivergingColorScale`.
- Change the builder signature (RORO options object, so existing callers and tests keep working):

  ```ts
  export function buildStreamlitEChartsTheme(
    theme: EmotionTheme,
    { divergingColorScale = false }: { divergingColorScale?: boolean } = {}
  ): Record<string, unknown>
  ```

  In the returned object, update the comment above `gradientColor` and set:

  ```ts
  gradientColor: [
    ...(divergingColorScale
      ? colors.chartDivergingColors
      : colors.chartSequentialColors),
  ],
  ```

  Add an `@param divergingColorScale` line to the JSDoc: "Use `chartDivergingColors` as the
  default visualMap scale (see `usesDivergingColorScale`)".
- `withSpecGradientColor`: reuse `usesGradientColorFallback`, with no change in behavior.

### `EChartsChart.tsx`

Import `usesDivergingColorScale`, and replace the `themeArg` memo (`:410-416`) with:

```ts
// A boolean, so a spec change re-themes only when it flips the scale.
const usesDivergingScale = useMemo(
  () =>
    element.theme === STREAMLIT_THEME &&
    option !== null &&
    usesDivergingColorScale(option),
  [element.theme, option]
)
const themeArg = useMemo(
  () =>
    element.theme === STREAMLIT_THEME
      ? buildStreamlitEChartsTheme(theme, {
          divergingColorScale: usesDivergingScale,
        })
      : undefined,
  [element.theme, theme, usesDivergingScale]
)
```

Update the comment on the `setTheme` effect (`:580`): it also runs when a spec change flips the
diverging scale, before the option effect applies the new spec. There are no other code changes.
The create effect, `appliedThemeRef`, `preparedOption`, and the selection hooks stay as they are.

## Tests

### `CustomTheme.test.ts`

1. **Builder.** `buildStreamlitEChartsTheme(theme, { divergingColorScale: true }).gradientColor`
   equals `[...theme.colors.chartDivergingColors]`. The existing "seeds the default visualMap color
   scale from the sequential palette" test covers the default and stays unchanged. Assert also that
   the diverging theme still has no `visualMap.inRange`.
2. **`usesDivergingColorScale` table** (`it.each`). True for:
   - `{visualMap: {min: -1, max: 1}}`.
   - `{type: "piecewise", min: -2, max: 2}`.
   - `show: false` with `dimension: 2`.
   - `outOfRange`-only.
   - `controller.inRange`-only.
   - An array of a symmetric fallback map plus an `inRange.symbolSize` map.
   - Symmetric fallback plus an asymmetric map with its own `inRange.color`.
   - Timeline `{baseOption: {visualMap: {min: -1, max: 1}}, options: [{series: []}]}`.

   False for:
   - No visualMap, or `visualMap: true`.
   - `{min: -0.2, max: 1}`, `{min: 0, max: 1}`, and `{}` (the 0..200 defaults).
   - `{min: "-1", max: "1"}`.
   - Only an `inRange.color` map, only an `inRange.colorLightness` map, only a legacy `color` map,
     or only a `target.inRange` map.
   - `pieces` straddling zero (with `min: -1, max: 1` set too), and `categories`.
   - A mixed symmetric + asymmetric fallback pair.
   - A spec `gradientColor` at the root, or on `baseOption`.
   - `options[1].visualMap`, root `media[0].option.visualMap`, and `baseOption.media[0].option.visualMap`.
3. **Resolved model.** Give `renderThemed` an optional third argument passed to the builder.
   - `{visualMap: [{min: -1, max: 1}, {min: 0, max: 1, inRange: {symbolSize: [6, 30]}}], series: []}`
     with `divergingColorScale: true`: map 0's `target.inRange.color` is the diverging list. Must NOT
     happen: map 1 gets a color (`undefined`).
   - Optionally, also assert that a heatmap item at −1 gets `getItemVisual(i, "style").fill` equal to
     the first diverging entry (as in the size-only test).
4. **Light/dark retint keeps the scale.** Render light with the diverging hint, then
   `chart.setTheme(buildStreamlitEChartsTheme(customDark, { divergingColorScale: true }))`, where
   `customDark` overrides `colors.chartDivergingColors` with a distinct list. The default lists are
   identical in both modes, so this override is what makes the retint observable. The resolved
   `inRange.color` must equal the custom list.

### `EChartsChart.test.tsx` (mocked `echarts`)

1. **"re-themes in place when a spec change centers its visualMap on zero".**
   - Render `createElement({ spec: JSON.stringify({ visualMap: { min: 0, max: 1 }, series: [] }) })`.
     `mockInit.mock.calls[0][1].gradientColor` equals `chartSequentialColors`.
   - Rerender with `{min: -1, max: 1}`. Then:
     - `mockChart.setTheme` is called once with an object whose `gradientColor` is
       `mockTheme.emotion.colors.chartDivergingColors`.
     - `mockInit` is still called once, and `dispose` isn't called.
     - `setOption` is called twice.
     - `setTheme.mock.invocationCallOrder[0] < setOption.mock.invocationCallOrder[1]` (this documents
       the effect order).
   - Rerender back to `{min: -0.2, max: 1}`. `setTheme` is called a second time, with the sequential
     list.
2. **"does not re-theme when a spec change keeps its color scale".** Start with `{min: -1, max: 1}`,
   then rerender with `{min: -2, max: 2}`. `setTheme` is not called, and `setOption` is called a
   second time. This is the anti-regression check for the separate boolean memo.
3. **"keeps the diverging scale across a light/dark switch".** Start with a symmetric spec. Then set
   `themeHolder.override = {...mockTheme.emotion, colors: {...mockTheme.emotion.colors,
   chartDivergingColors: CUSTOM}}` and rerender the same element. `setTheme` is called once with
   `gradientColor === CUSTOM`, and `setOption` isn't called again.
4. Optional: with `theme: ""` and a symmetric spec, the init theme stays `undefined`. Extend the
   existing test at `:588`.

### E2E: append at the END of `e2e_playwright/st_echarts_chart.py` (after `c_stretch_bounded`)

```python
# A visualMap centered on zero without its own colors takes the diverging
# palette, first entry at -1 and last at 1. The SVG renderer puts the cell
# fills in the DOM.
with st.container(key="c_diverging_visual_map"):
    st.echarts_chart(
        {
            "xAxis": {"type": "category", "data": ["neg", "zero", "pos"]},
            "yAxis": {"type": "category", "data": ["r"]},
            "visualMap": {"min": -1, "max": 1, "show": False},
            "series": [
                {"type": "heatmap", "data": [[0, 0, -1], [1, 0, 0], [2, 0, 1]]}
            ],
            **_NO_ANIM,
        },
        renderer="svg",
        height=_HEIGHT,
    )
```

In `st_echarts_chart_test.py`, bump `_EXPECTED_CHART_COUNT` from 43 to 44 and add:

```python
def test_zero_centered_visual_map_uses_diverging_palette(app: Page):
    """A visualMap from -1 to 1 without colors maps the diverging palette."""
    chart = _get_chart(app, "c_diverging_visual_map")
    # Default chartDivergingColors: red100 at -1, the red30/blue30 blend at 0.
    expect(chart.locator('path[fill="rgb(125,53,59)"]')).to_have_count(1)
    expect(chart.locator('path[fill="rgb(211,210,227)"]')).to_have_count(1)
    # Must NOT happen: the light sequential ramp's low end (blue10) at -1.
    expect(chart.locator('path[fill="rgb(228,245,255)"]')).to_have_count(0)
```

The fill strings were verified with ECharts' SVG renderer (`probe_svg_fill.py` printed
`rgb(125,53,59)`, `rgb(211,210,227)`, `rgb(0,66,128)`). The last one is also the sequential high end,
so the test avoids it. The test needs no snapshot: the default diverging list is the same in both
modes, and a DOM check avoids 6 new baselines. If reviewers want a picture, add the key to
`test_themed_snapshots` instead, using the canvas renderer, since that test waits on `canvas`.
Existing e2e visualMaps (`min: 0` in `c_piecewise_heatmap`, `c_size_visual_map`, and line ~560) are
not symmetric, so no existing snapshot changes.

## Docs

- **`lib/streamlit/.agents/skills/developing-with-streamlit/references/theme.md`**, "Chart colors":
  - Replace "Diverging palettes apply to Plotly, Altair, and Vega-Lite (ECharts does not read
    `chartDivergingColors`)" with: "Diverging palettes apply to Plotly and Altair/Vega-Lite color
    scales with a midpoint, and to ECharts `visualMap`s whose `min` and `max` are centered on zero
    (for example `-1` and `1`) and that set no colors of their own."
  - In the TOML example, change the comment `# exactly 10; not used by ECharts` to `# exactly 10`.
- **`.../references/charts.md`**:
  - Line 60: name `theme.chartDivergingColors` next to the categorical and sequential palettes.
  - Add an ECharts bullet after "Leave bar corners to the theme": **Center signed color scales on
    zero.** For correlations, returns, or deltas, give the `visualMap` a symmetric range
    (`"min": -1, "max": 1`, or `-m`/`m` from the data) and no `inRange` colors. The theme then uses
    `theme.chartDivergingColors`, negative to positive. Any other range uses the sequential palette.
    Don't copy palette hex into `inRange.color`, because it won't follow the app theme.
- **`lib/streamlit/elements/echarts_chart.py`**, `theme` parameter paragraph (`:1380-1383`): list
  `theme.chartDivergingColors` among the configuration options, and add: "A ``visualMap`` without its
  own colors uses ``theme.chartSequentialColors``, or ``theme.chartDivergingColors`` when its ``min``
  and ``max`` are centered on zero (for example ``-1`` and ``1``)."
- **`specs/2026-07-06-echarts-chart/product-spec.md`**, "Theming" → Colors: continuous scales use
  `theme.chartSequentialColors`, or `theme.chartDivergingColors` when every visualMap that takes the
  theme's colors has `min` and `max` centered on zero.
  - The first entry maps to `min` and the last to `max`, matching `st.plotly_chart` and
    `st.vega_lite_chart`.
  - A spec `gradientColor`, a `pieces`/`categories` map, a mix with another range, or a timeline or
    `media` visualMap override keeps the sequential palette.
  - ECharts has no visualMap midpoint, so an asymmetric signed range stays sequential.
  - Add `theme.chartDivergingColors` to the list of config options.
- The `agent-wiki` charting reference may also mention ECharts not reading the diverging palette.
  Check it (`agent-wiki/references/2026-09-04-charting-libraries-in-streamlit.md`) and update it if
  so.

## PR type

**`[fix]`, `change:bugfix`**, for example "[fix] Use the diverging palette for zero-centered ECharts
color scales". There is no new API. It closes a parity gap: `theme.chartDivergingColors` already
reaches Plotly and Vega-Lite, and ECharts ignored it (this is the precedent from #18016 / #17999 for
display-only fixes). It changes how existing charts look, though, and the merged spec currently
promises "sequential". So:

- update the product spec "Theming" section in the same PR;
- add a `**Product approval:**` line naming the approver to the PR body. Visible-behavior `[fix]`
  PRs without one get blocked by `ai-review` (see #18434).

The handoff suggests shipping change 3 as its own PR, and that fits.

## Open risks

1. **Existing apps change color.** Any chart with a symmetric visualMap and no colors switches from
   the blue ramp to red/blue. This is intended for signed data. A chart that wants the sequential
   ramp can set `inRange.color` or a spec `gradientColor`. Call this out in the PR body.
2. **Dark-mode midpoint.** The default diverging list is the same in both modes, so in dark mode
   zero is a bright neutral and ±1 is dark (`dark-c_sym_preview.png`). It is legible and matches
   Plotly and Vega in Streamlit. A mode-aware default diverging list would be a theme-wide decision
   for all libraries, out of scope here.
3. **Branded themes.** None of the bundled templates or theme configs
   (`.agents/skills/developing-with-streamlit/assets/templates/**`) set `chartDivergingColors`. A
   zero-centered visualMap under a brand theme therefore shows Streamlit's red/blue, as Plotly and
   Vega already do. Possible follow-up: add diverging lists to the templates.
4. **Piecewise details.** With an even `splitNumber`, exact zeros land in the lower bin (light red).
   One-sided `minOpen`/`maxOpen` shifts the colors one piece. Both are accepted as rare. Either can
   be excluded later with a one-line check.
5. **Controller of a `target.inRange`-only map.** ECharts colors its bar with `gradientColor` while
   the series isn't color-mapped. That is existing behavior. If another map turns the hint on, that
   bar shows diverging colors. This is rare and harmless.
6. **Double model rebuild when the hint flips.** `setTheme` rebuilds the old option, then `setOption`
   replaces it. It happens only on a flip, isn't painted, and selection restore against the old
   model writes nothing (its hit-test equals the persisted state). Watch for it in review of
   brush-selection charts.
7. **Timeline/media overrides** with a visualMap keep the sequential ramp, which is today's behavior,
   so this is conservative.

## Corrections to the handoff

- "Counts when it has no `inRange`/`outOfRange` color": **any** `inRange` blocks the fallback, even
  `symbolSize`/`opacity`/`colorAlpha`/`colorLightness`/`{}`. `outOfRange` has no effect, and an
  `outOfRange`-only map still takes `gradientColor`. `target.inRange` also blocks it, which the
  existing `withSpecGradientColor` rule already handles. Use that rule.
- Symmetric `min`/`max` says nothing for `pieces` (min/max are ignored, and colors follow the piece
  index) or `categories`. Both must block the hint.
- "Maps −1 / 0 / 1 to first / middle / last": there is no middle entry in 10 colors. 0 maps to the
  blend of entries 4 and 5 (`#d3d2e3`).
- Timeline ticks can change the extent per tick, so `options[*]`/`media[*].option` visualMaps need a
  rule (keep sequential). `mapOptionSeries` doesn't apply, since this is a component, not a series.
- The hint must be a separate boolean memo. Computing it inside the `themeArg` memo would call
  `setTheme` on every spec change.
- Confirmed: only visualMap reads `gradientColor`; the defaults are 0–200; `setTheme` recolors and
  keeps the option; a symbolSize-only map keeps the series colors.

## Artifacts

- `work-tmp/research-diverging/app.py`: comparison app (8 charts).
- `work-tmp/research-diverging/shoot.py`: light and dark screenshots → `shots/`.
- `work-tmp/research-diverging/probe_echarts.py` → `probe_echarts.json`: ECharts fallback probes.
- `work-tmp/research-diverging/probe_svg_fill.py`: SVG fill format for the e2e assertion.
