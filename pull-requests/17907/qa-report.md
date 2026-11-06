# QA report: ECharts visualMap theming (fmaw1)

## Summary
- **Date:** 2026-11-06
- **Branch:** lukasmasuch/fmaw1 (uncommitted changes)
- **Scenarios:** 21 (each in light and dark mode, plus a live theme switch)
- **Passed:** 19
- **Passed, with a caveat:** 1 (E9)
- **Not a regression:** 1 (E7: ECharts itself errors, with or without the Streamlit theme)
- **Failed:** 0

## Overall status
PASS. The fix does what it claims. Every scenario except E9 matches ECharts-native
visualMap semantics. Only the default palette differs from `theme=None`:
Streamlit's sequential palette instead of ECharts' two-color default.

## Results

| ID | Scenario | Result | Evidence |
|----|----------|--------|----------|
| F1 | Continuous heatmap (no inRange/color) | Pass. Sequential blues in light and dark; dark is the reversed palette, as before. | `light_F1_continuous.png`, `dark_F1_continuous.png` |
| F1b | Piecewise heatmap | Pass. Sequential palette. | `*_F1b_piecewise.png` |
| F2 | Size-only multi-series scatter | Pass. Each series has one fill equal to the first 3 categorical colors (light `#0068c9/#83c9ff/#ff2b2b`, dark `#83c9ff/#0068c9/#ffabab`) and matches the legend. 20 distinct sizes per series. Before the fix, it was a blue gradient. | `*_F2_size_only.png`, vs `work-tmp/debug/echarts_visualmap_before.png` |
| F2b | Same, with the visualMap shown | Pass. The controller looks the same as with theme=None. | `*_F2b_size_only_shown.png` |
| F3 | Legacy `color` | Pass. `inRange.color` = `['#50a3ba','#eac736','#d94e5d']` and the item fills match theme=None exactly. | `*_F3_legacy_color.png` |
| F4 | Explicit `inRange.color` | Pass. Author colors, with fills identical to theme=None. | `*_F4_explicit_inrange_color.png` |
| E1 | inRange opacity only | Pass. Series colors kept; opacities match theme=None. | `*_E1_opacity_only.png` |
| E2 | inRange colorLightness only | Pass. Series base color with lightness varied, like theme=None. | `*_E2_color_lightness_only.png` |
| E3 | outOfRange only | Pass. inRange gets the sequential palette; `#cccccc` out of range. | `*_E3_out_of_range_only.png` |
| E4 | Two visualMaps (size + color) | Pass. The size map has no color; the color map uses the sequential palette. | `*_E4_two_visualmaps.png` |
| E5 | Timeline (baseOption/options) | Pass. Sequential palette, still applied after `timelineChange` to frame 1. | `*_E5_timeline.png`, `dark_E5_timeline_frame1.png` |
| E6 | Calendar heatmap | Pass. | `*_E6_calendar.png` |
| E7 | `inRange: {color: None}` | Not a regression. The chart errors with `addColorStop ... 'undefined'` in both theme="streamlit" and theme=None (an ECharts canvas issue). Same before the fix. | `*_E7_inrange_color_null.png` |
| E8 | `inRange: {}` | Pass. Flat series color, like theme=None. | `*_E8_inrange_empty.png` |
| E9 | Author root `gradientColor` | Pass, with a caveat (see Issue 1). | `*_E9_user_gradient_color.png` |
| E10 | Legacy `color` + inRange symbolSize | Pass. Legacy color ignored (ECharts-native); categorical colors kept. | `*_E10_legacy_color_plus_size.png` |
| E11 | Piecewise categories | Pass. Same resolution as theme=None. | `*_E11_piecewise_categories.png` |
| E12 | Pieces with per-piece colors | Pass. | `*_E12_piecewise_pieces_colors.png` |
| E13 | Size-only map on `seriesIndex: 0` | Pass. Only series A sizes vary; colors kept. | `*_E13_series_index_size_only.png` |
| I1 | Live light→dark→light via the main menu | Pass. Resolved models are identical to a direct load in each theme, so `setTheme` re-applies `gradientColor`. | `live_dark_F1_continuous.png`, `live_dark_F2_size_only.png` |

Full pages: `light_full.png`, `dark_full.png`. Raw model data: `results.json`.

## Issues found

### Issue 1: an author-set root `gradientColor` is index-merged with Streamlit's palette
- **Severity:** Low. Rare option, and it was already wrong before the fix: it used to be ignored entirely. The plan lists it as a known limitation.
- **Repro:**
  ```python
  st.echarts_chart({
      "gradientColor": ["#ffffff", "#ff0000"],
      "xAxis": {"type": "category"}, "yAxis": {"type": "category"},
      "visualMap": {"min": 0, "max": 9},
      "series": [{"type": "heatmap", "data": [[0, 0, 0], [1, 0, 5], [2, 0, 9]]}],
  })
  ```
- **Expected:** a white→red gradient (as with theme=None).
- **Actual:** the gradient becomes `['#ffffff', '#ff0000', <Streamlit sequential colors 3..10>]`, so only the low-value cells are white or red and the rest are blue. This happens because ECharts' `mergeTheme` deep-merges arrays by index without overwriting.
- **Note:** a cheap fix is awkward. `preparedOption` deliberately ignores color-only theme changes, so moving `gradientColor` into the option would break the in-place light/dark switch. Workaround for authors: set `visualMap.inRange.color` instead. A doc note or leaving it as is seems proportionate.

## Notes
- The backend log had no errors. The only console error, apart from E7, was `Cannot send rerun backMessage when disconnected from server` at page load, which is unrelated.
- Model inspection imports the app's own pre-bundled `echarts.js` URL (captured from network requests), so `getInstanceByDom` returns the live instances.
