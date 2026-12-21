# Plan: rising/falling chart colors follow `greenColor` / `redColor`

## Problem

`getIncreasingGreen` / `getDecreasingRed` (`frontend/lib/src/theme/getColors.ts`) return fixed palette
primitives: light `blueGreen80` `#29b09d` / `red80` `#ff2b2b`, dark `green40` `#7defa1` / `red40` `#ffabab`.
They color:

- ECharts candlesticks (`buildStreamlitEChartsTheme` → `candlestick.itemStyle`, `EChartsChart/CustomTheme.ts`).
- Plotly candlestick increasing/decreasing lines and waterfall increasing/decreasing markers
  (`PlotlyChart/CustomTheme.tsx` `replaceGOSpecificColors`, placeholders `#000032`/`#000033` from
  `lib/streamlit/elements/lib/streamlit_plotly_theme.py`).

Everything else that means "up/good" or "down/bad" uses the theme's named palette: `st.metric` deltas
(`Metric/metricColors.ts` → `theme.colors.greenColor` / `redColor`), `:green[]`/`:red[]` Markdown, badges.
The named palette defaults are design-defined (`emotionBaseTheme/themeColors.ts`: light `#079464` /
`#D94A57`; `emotionDarkTheme/themeColors.ts`: dark `#7ED5B0` / `#F2919A`) and configurable through
`theme.greenColor` / `theme.redColor` (per section). So in a default app a metric's green delta and a rising
candle are already different greens, and an app that configures brand or color-blind-safe green/red gets
deltas and candles that disagree.

## Decision

Always derive the two helpers from `theme.colors.greenColor` / `theme.colors.redColor`. Do not try to detect
"configured vs default" values: it would need new state for no benefit, since the default app also has the
mismatch. Contrast on the default light background improves (green ~4:1 vs ~2.6:1, red ~4.4:1 vs ~3.6:1).

This is a visible default change (both chart libraries). Frame it as `[fix]` / `change:bugfix` (display-only
consistency fix, no new API). The PR body must ask for product approval explicitly (a maintainer, for example
@lukasmasuch, needs to record it), because the AI review blocks visible behavior changes without a spec or a
named approver.

## Changes

1. `frontend/lib/src/theme/getColors.ts`: `getIncreasingGreen` returns `theme.colors.greenColor`,
   `getDecreasingRed` returns `theme.colors.redColor`. Update their JSDoc (add one if missing) to say they
   follow the theme's named green/red so chart up/down colors match `st.metric` deltas. Keep the helper names
   and call sites (both chart libraries keep going through the shared helper). Remove now-unused imports.
2. `EChartsChart/CustomTheme.ts` candlestick comment: say candles use the theme's `greenColor`/`redColor`
   (as `st.plotly_chart` and `st.metric` deltas do). ECharts' fixed default paints rising candles red.
3. Plotly `replaceGOSpecificColors` JSDoc if it describes the colors.
4. Tests:
   - `frontend/lib/src/theme/getColors.test.ts` (find or add): helpers return `greenColor`/`redColor` for the
     light and dark base themes and for a custom theme with configured `greenColor`/`redColor` (build it the
     way other theme tests do, e.g. `createTheme` with a `CustomThemeConfig`).
   - `PlotlyChart/CustomTheme.test.tsx`: tighten the "replaces graph-object colors" test to assert the
     placeholder becomes `theme.colors.greenColor` (and `#000033` → `redColor`), replacing the vague comment.
   - `EChartsChart/CustomTheme.test.ts` already compares with the helpers; add one assertion that the
     candlestick colors equal `greenColor`/`redColor` of a custom theme.
5. Docs:
   - `lib/streamlit/config.py` `greenColor` / `redColor` descriptions: one short sentence that charts use them
     for rising/falling values (ECharts candlesticks, Plotly candlesticks and waterfalls). Check the config
     docs test (`lib/tests/streamlit/config_test.py` or similar) still passes; it may snapshot descriptions.
   - `lib/streamlit/.agents/skills/developing-with-streamlit/references/theme.md`: where the named colors are
     described (near the `redColor = ...` example around line 205), mention they also color rising/falling
     candles and waterfall steps in Plotly and ECharts charts. Keep it to one clause; the bundled skill is
     size-sensitive.
   - `specs/2026-07-06-echarts-chart/product-spec.md` "Theming" → "Colors" bullet: "Candlesticks use the
     theme's `greenColor` (rising) and `redColor` (falling), like `st.plotly_chart` and `st.metric` deltas."
6. E2E: no new test. Existing linux snapshots that will change: `st_plotly_chart-candlestick_streamlit_theme`
   (light/dark), `st_plotly_chart-waterfall_chart_custom_height_and_width` (all variants), and any ECharts e2e
   snapshot with a candlestick (grep `e2e_playwright` for `candlestick`). Snapshot baselines are updated by CI,
   not locally; list them in the PR body.

## QA

Not needed beyond a manual before/after screenshot of a Plotly candlestick + waterfall and an ECharts
candlestick in light and dark (and one custom `greenColor`/`redColor` config), saved under `work-tmp/`.
