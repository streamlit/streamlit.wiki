# Spec verification for #16539

Issue: https://github.com/streamlit/streamlit/issues/16539

| Requirement | Status |
|---|---|
| After empty/None `chart_data` → populated, sparkline remounts | Met. `useCalculatedDimensions([hasChartData])` re-attaches ResizeObserver; embed runs once width is positive. |
| Value and delta still update across the transition | Met. Unchanged metric body/delta rendering. |
| Repeated data ↔ no-data switches keep the chart correct | Met. Presence boolean is in observer deps, so each remount re-observes. |
| Vega view does not leak across remounts | Met. `embed().finalize` on effect teardown and if the promise resolves after unmount. |

Verified by:
- Frontend unit tests in `Metric.test.tsx` and `useResizeObserver.test.tsx` (78 passed)
- E2E `test_metric_chart_renders_after_empty_to_data_transition` (chromium passed)
