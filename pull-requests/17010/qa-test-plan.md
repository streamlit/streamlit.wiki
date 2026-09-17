# QA Test Plan: #8076 Plotly scroll-zoom plot-box stability

## Feature summary

`st.plotly_chart` no longer shrinks or jitters the plot box while the user
scroll-zooms. Streamlit owns chart size (`autosize: false`) and does not
re-feed Plotly-computed `domain` / automargin output into `Plotly.react`.
Selection, modebar pan/zoom, and zoom-across-rerun still work.

## Source documentation

- Spec: none
- Implementation plan: `work-tmp/doha-v1-implementation-plan.md`
- Agent-wiki docs: `agent-wiki/references/2026-08-28-p3-confirmed-bugs-analysis.md` (#8076)
- API docstrings: `lib/streamlit/elements/plotly_chart.py` (JSON pass-through; no API change)
- Related tests:
  - `e2e_playwright/st_plotly_chart_scroll_zoom_test.py`
  - `e2e_playwright/st_plotly_chart_select_test.py`
  - `frontend/lib/src/components/elements/PlotlyChart/*.test.ts(x)`

## Test scenarios

### Functional tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| F1 | imshow + Streamlit theme + scroll-zoom | Range shrinks; x/y domain and plot-box size stay within tolerance | High |
| F2 | imshow + `theme=None` + scroll-zoom | Same as F1 | High |
| F3 | scatter + Streamlit theme + scroll-zoom | Range shrinks; plot-box size stays within 2px | High |
| F4 | No-op rerun after zoom | Zoomed x-range is restored | High |

### Edge cases

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| E1 | Box select on scatter (`on_select="rerun"`) | Selection dataframe appears; page stays interactive | High |
| E2 | Modebar pan after box select | Chart pans without hanging | Medium |

### Visual/UI tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| V1 | Charts render on load | All four charts visible; no console error storm | High |

### Interaction tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| I1 | Wheel zoom on imshow | Plotly range changes without domain jitter | High |
| I2 | Hover after zoom | Hover does not freeze the page | Medium |
