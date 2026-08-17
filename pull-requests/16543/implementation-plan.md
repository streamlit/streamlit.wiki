# Fix metric sparkline empty→data remount (#16539)

## Summary of requirements

When `st.metric` `chart_data` goes from populated → empty/None → populated again, the metric value and delta update but the sparkline often never remounts. Direction-specific: data→empty is fine; empty→data fails. Reproduced on Streamlit 1.57–1.61.

Source: https://github.com/streamlit/streamlit/issues/16539

## Root cause

In `Metric.tsx`:

1. The chart container (`ref={chartContainerRef}`) is rendered only when `chartData.length > 0`.
2. `vega-embed` runs only when `chartWidth > 0`.
3. `useCalculatedDimensions` / `useResizeObserver` attach a ResizeObserver in an effect whose deps default to `[]`. Unmounting the observed node can set width to the `-1` fallback, but the effect does **not** re-subscribe when a new container remounts.
4. Width stays `<= 0`, so embed is skipped even though `stMetricChart` is in the DOM (no inner `<svg>`).
5. The embed effect also has no `finalize()` cleanup, so Vega views can leak across remounts.

This matches the ArrowVegaLiteChart workaround: pass a dependency so the observer re-attaches when the observed node mounts/unmounts (`[showData]`).

## Relevant existing patterns

- `frontend/lib/src/components/elements/ArrowVegaLiteChart/ArrowVegaLiteChart.tsx`: `useCalculatedDimensions([showData])` plus `finalizeView()` on effect teardown.
- `frontend/lib/src/hooks/useCalculatedDimensions.ts`: documented `dependencies` argument for this exact case.
- Metric unit tests already mock `vega-embed` and `useCalculatedDimensions`.

## Files to modify

- `frontend/lib/src/components/elements/Metric/Metric.tsx` — re-observe on chart presence; finalize Vega embed.
- `frontend/lib/src/components/elements/Metric/Metric.test.tsx` — remount, finalize, and late-embed tests.
- `frontend/lib/src/hooks/useResizeObserver.test.tsx` — observer re-attaches when deps change after remount.
- `e2e_playwright/st_metric.py` / `e2e_playwright/st_metric_test.py` — empty→data sparkline transition.

No backend or protobuf changes.

## Implementation steps

1. Pass `[hasChartData]` into `useCalculatedDimensions` (same pattern as Vega-Lite charts).
2. Capture `embed().finalize` and call it on effect cleanup; if the promise resolves after teardown, finalize immediately.
3. Add unit + e2e coverage for the empty→data transition.

## Key decisions

- Fix at Metric (and tests of the observer-deps mechanism) rather than converting `useResizeObserver` to callback refs. Callback-ref would be a wider API/behavior change; the documented `dependencies` argument is the established fix.
- Keep the chart container conditionally rendered (no extra empty wrapper on metrics without sparklines).

## Test strategy

- **Frontend unit:** embed is called again after empty→populated; `finalize` on data removal and on late embed after unmount; `useCalculatedDimensions` is passed `[hasChartData]`.
- **Hook unit:** ResizeObserver re-observes when dependencies change after the observed node remounts.
- **E2E:** toggle sparkline data off then on; assert `stMetricChart svg` is visible again and values update.
