# QA Report: #8076 Plotly scroll-zoom plot-box

## Summary
- **Date:** 2026-09-17
- **Branch:** lukasmasuch/doha-v1
- **Total tests:** 9
- **Passed:** 9
- **Failed:** 0
- **Blocked:** 0

## Overall status
PASS

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| V1 | Charts render on load | All four charts visible |
| F1 | imshow + Streamlit theme + scroll-zoom | Range `[-0.5, 63.5]` → `[36.12, 55.39]`; plot box `602x160` stable |
| I1 | Wheel zoom on imshow | Range changed without domain jitter |
| F2 | imshow + `theme=None` + scroll-zoom | Range shrank; domain and plot box stable |
| F3 | scatter + Streamlit theme + scroll-zoom | Range shrank; plot box within 2px |
| F4 | No-op rerun after zoom | Zoomed x-range restored |
| E1 | Box select on scatter | Dataframe appeared |
| I2 | Hover after box select | Page stayed interactive |
| E2 | Modebar pan after box select | Did not hang |

### Failed tests
None.

### Blocked tests
None.

## Issues found
None.

## Recommendations
- Existing `st_plotly_chart_select_test.py` snapshot tests are linux-CI owned; local darwin snapshot mismatches can be ignored.
- Keep `layout` object identity stable on `onUpdate` — react-plotly.js compares `layout` by reference.

## Notes
- QA app: `work-tmp/qa-doha-v1/test_app.py`
- Debug session: `work-tmp/debug/20260917-130756-test_app.py-89399`
- App URL: `http://localhost:3003`
- Screenshots: `v1_loaded.png`, `final_state.png`
- Frontend log had a leftover Vite `Cannot send rerun backMessage when disconnected from server` from session startup; it did not reproduce during the QA script.
