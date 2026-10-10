# QA report: #17396 backwards-compatibility pass

## Summary
- **Date:** 2026-10-10
- **Branch:** `lukasmasuch/wklz6` (5 commits, `fa0089d6d3`), PR [#17396](https://github.com/streamlit/streamlit/pull/17396)
- **Ground truth:** `develop` at the branch merge-base `780687021f`, run side by side against the same backend
- **Comparisons run:** 92 develop-vs-branch comparisons: 27 scenario pages (13 Chromium, 7 WebKit, 7 Firefox), 39 interaction tests (21 Chromium, 9 WebKit, 9 Firefox), 18 sidebar scenarios (Chromium), and 8 mobile-device scenarios (Pixel 7 in Chromium, iPhone 13 in WebKit)
- **Regressions found:** 0
- **Differences from develop:** only the documented `distribute` text area fix, a fullscreen fix for Vega binding controls, and opt-in `height="stretch"` scenarios
- **Flagged for review:** 1 low-severity opt-in case (stretch charts inside `st.columns` inside a pixel-height container)

## Overall status
PASS. With default parameters, every page, element box, interaction, and sidebar state matched `develop` in Chromium, Firefox, and WebKit.

## How develop was compared
- A temporary `git worktree` at the merge-base, with generated protobuf and dist files copied in. Third-party `node_modules` entries were symlinked from the main checkout, and `@streamlit/*` was linked to the worktree packages so no branch code leaked in.
- A second Vite dev server (port 3060) served the worktree frontend through the branch backend on 8502. The backend diff is docstring-only. Each frontend served its own code: `stTextArea` was `position: static` on develop and `relative` on the branch.
- The harness (`qa_test.py`) loads each page in both frontends, waits until two consecutive measurements match, and diffs every element box relative to its keyed container (1.5px tolerance). Interaction tests diff their measurements the same way. Raw measurements are in `raw/`, all diffs in `results.json`, and console messages in `console.json`.
- The worktree and both servers were removed and stopped afterwards. The main working tree was not modified.

## Test results

### Changes that apply to every app
| ID | Scenario | Result |
|----|----------|--------|
| R1 | 20 text area variants, desktop and 500px, Chromium/Firefox/WebKit | Identical to develop except the documented `distribute` row: develop draws a 348.8px element with a 320.8px field around a 92px textarea, while the branch is 122px with a 94px field. Pixel 250 is 250px on both, content height 192px, auto-grow 349px |
| R2 | Input instructions while typing in all 19 enabled text areas (incl. form, max_chars, sidebar, rows, fixed container) | Identical on both builds in all three browsers. The text is correct ("Press ⌘+Enter to apply", "…to submit form", "3/50"). The instructions sit inside the field, 9px from the right and 2px from the bottom, with no overlap. See `ta_instr_form_*.png` and `ta_instr_distribute_*.png` |
| R3 | Graphviz: default, stretch/content/300px width, 200px height, `use_container_width=True`, wide graph, columns(2/3), centered and wide layout | Identical in all three browsers |
| R4 | Graphviz fullscreen (5 charts), reveal in collapsed expander and inactive tab, rerun with a new spec, resize 1280→700→1280 | Identical in all three browsers. Example: default chart 118.6×346.6 → fullscreen SVG 1256×842 → back to 118.6×346.6. Expander reveal 82.6×1114.5; tab reveal 704×8.7; spec update grows from 3 to 4 nodes. WebKit fullscreen scales correctly (`gv_fullscreen_*_webkit.png`) |
| R5 | 18 sidebar scenarios: `initial_sidebar_state` auto/expanded/collapsed at 1280px and 500px, narrowing (900→500, 1280→760), widening, mobile expand then narrower/wider, manual toggle, width drag (300→420px), MPA nav click | Identical, including the frame-by-frame `data-collapsed` sequence (no flicker or double toggle). Device emulation (Pixel 7, iPhone 13): a nav tap collapses the sidebar and rotating back to portrait collapses it, on both builds. Develop logs React's "Cannot update a component while rendering a different component" when narrowing collapses the sidebar; the branch logs nothing |
| R6 | Nav: sections only; ungrouped then sections; empty header listed last; `position="top"` on mobile; 16 pages with View more/less | Identical. The first section has 0px top margin and later ones 16px (for example, `li li Reports(16px) Admin(16px)`, or `Reports(0px) Admin(16px)`). "View 6 more" and "View less" work |
| R7 | Segmented control (single, multi, icons, stretch, 6 options wrapping in a narrow column, disabled), pills, feedback; light and dark; 1280px and 600px | Identical. The first option has 8px left corners, the last 8px right corners, and middle options are square. Pills are fully rounded and feedback buttons have 8px corners |
| R8 | Deploy dialog at 1280px and 700px | Identical. The first card has a 12px bottom-left corner and the last a 12px bottom-right; at 700px the last card has both bottom corners |
| R9 | Altair `binding_range` + `binding_select` at default height | Normal view is identical: a 704×350 chart with a 68px controls form below it, and the next element starts below the form. Exiting fullscreen restores the size. Fullscreen differs, and the branch is better (see intentional changes) |

### Common default-parameter app patterns
| ID | Scenario | Result |
|----|----------|--------|
| D1 | 4 simple charts, layered with legend and title, facet, hconcat, vconcat, content width, spec width, px sizes, top level and columns(2/3); centered, wide, and 500px | Identical in all three browsers |
| D2 | Plotly default, `update_layout(height=300)`, columns | Identical (450px and 300px) |
| D3 | Plotly point, Vega point, Vega interval selections with `on_select="rerun"` | All select and rerun ("Plotly selected points: 1", "Vega selection: 1", interval keys `['x', 'y']"). Layout after the reruns is identical |
| D4 | Charts in tabs, collapsed expander, popover, dialog, sidebar, bordered card, `height=400` container | Identical in all three browsers (Vega 350px, Plotly 450px in each) |
| D5 | Forms with 5 widgets, in columns, unbordered | Identical |
| D6 | Chart, Plotly, and dataframe next to a sibling that grows and shrinks across reruns | Identical. The elements stay at 350, 450, and 407.6px while their rows grow to 598 and 681px and back |
| D7 | Fullscreen on line, layered, column, facet, Plotly, Plotly-300, and px charts | Identical; all restore exactly |
| D8 | Light→dark→light theme switch; 1280→700→1280 resize | No size change on either build; layouts restore exactly |

### Failed tests
None.

### Blocked tests
| ID | Scenario | Reason |
|----|----------|--------|
| S6 (part) | Fullscreen for a stretch graphviz inside `st.container(height=400)` | Playwright couldn't click the toolbar's Fullscreen button on either build. This is most likely the toolbar clipping in fixed-height containers that the PR leaves for a follow-up, so it isn't caused by this change |

## Intentional changes visible to existing apps
These only affect apps that pass `height="stretch"`, except the first two rows.

| Change | Develop | Branch | Opinion |
|--------|---------|--------|---------|
| Text area in a `vertical_alignment="distribute"` row (default text area) | 348.8px box with an empty field below the 92px textarea | 122px, field hugs the textarea | Reasonable, a clear fix |
| Vega binding controls in fullscreen (default-height chart) | Chart 842px; controls start at y=888 and end at 956, past the 900px viewport | Chart 774–781px; controls end by y=888, fully visible | Reasonable, a clear fix (`bindings_fullscreen_bd_default_*.png`) |
| KPI cards (stretch card with metric and stretch chart) in a content-height row | 151px cards, charts missing (0px) | 501px cards, 350px charts | Reasonable; develop was broken |
| KPI cards in a 300px row; title + stretch chart cards in a 280px row; stretch tabs in a 350px container; short stretch card in a 250px container | — | Unchanged | Good, the main existing dashboard patterns are untouched |
| Stretch chart next to a button | 40px | 350px | Reasonable, documented |
| Stretch dataframe beside a stretch chart in columns | 151.6px, chart squeezed and clipped | 350px, both readable | Reasonable; develop rendered badly (`stretch_st_df_chart_*.png`) |
| Stretch form with 5 inputs in a 250px container | 218px form, inputs spill past its border | 492px form, parent scrolls | Reasonable, documented. The scrollbar is a visible change for affected apps (`stretch_st_form_fixed_*.png`) |
| Stretch chart in default-height `st.tabs` / in an expander | 0px (invisible) | 350px | Reasonable; develop was broken |
| Stretch chart beside a default dataframe; metrics column + stretch chart in a 300px row; top-level stretch card and form; equal-height stretch cards | — | Unchanged | Good |
| Graphviz `height="stretch"` in a row | 16px sliver (Chromium/Firefox); returns from fullscreen at 400px | Natural 91.7px width; restores after fullscreen | Reasonable, a fix |
| Graphviz `height="stretch"` at top level | 0×0; becomes 704×472 after a fullscreen round trip | Natural 82.6×1114.5; restores | Reasonable, a fix |

## Issues found

### Issue 1: Stretch charts in `st.columns` inside a pixel-height container make the container scroll
- **Severity:** Low (opt-in, and develop is also broken here)
- **Type:** Surprising intentional behavior, not a regression
- **Browsers:** Chromium, Firefox, WebKit (same numbers)
- **Confirmed against develop:** Yes
- **Repro:**
  ```python
  import pandas as pd
  import plotly.express as px
  import streamlit as st

  df = pd.DataFrame({"x": range(15), "a": [1, 3, 2, 5, 4] * 3})
  with st.container(height=400, border=True):
      c1, c2 = st.columns(2)
      c1.line_chart(df, x="x", y="a", height="stretch")
      c2.plotly_chart(px.line(df, x="x", y="a"), height="stretch")
  ```
- **Expected (a user's likely intent):** the charts fill the 400px card.
- **Develop:** both charts are 40px tall above about 320px of empty space.
- **Branch:** both charts are 450px (Plotly's fallback, and the Vega chart matches its taller neighbor), so the card's content is 480px inside a 398px viewport. The card scrolls and the x-axes are hidden until you scroll.
- **Why:** columns have no height config, so `FlexContext.hasDefiniteHeight` is false inside them and the charts use their fallback height even though an ancestor has a fixed height. This follows the documented rule, but a scrollbar in a fixed-height card may surprise users. `st.container(horizontal=True, height=400)` with stretch charts fills the card as expected.
- **Screenshots:** `stretch_s2_fixed_cols_develop.png`, `stretch_s2_fixed_cols_branch.png`

## Recommendations
- No changes are needed for backwards compatibility. Default-parameter apps render and behave the same as on develop in all three browsers.
- Optional: decide whether Issue 1 needs handling. For example, a column in a row that sits directly in a definite-height container could skip the fallback height. Or the docs could steer fixed-height dashboards toward `st.container(horizontal=True, height=...)` instead of `st.columns`.
- Consider mentioning in the release notes that stretch forms and containers overflowing a fixed-height parent now make the parent scroll, since that adds a scrollbar to existing layouts.

## Pre-existing behavior seen on both builds
- Facet charts don't enlarge in fullscreen (569×256 before and during).
- `st.graphviz_chart(tall_graph, height=200)` scales the graph to a 15px-wide strip, and very wide graphs are thin when fit to the column or to fullscreen.
- The sidebar line chart logs Vega "Infinite extent" warnings on initial render.
- The dataframe grid's hidden scroller overflows its row by 9px.

## Notes
- Console: develop logs Emotion's `:first-child` SSR warning on MPA pages and React's setState-during-render warning during sidebar auto-collapse. The branch logs neither and adds no new warnings or errors. The only other messages were existing noise on both builds (disconnect, unlabeled aria warning, font preload).
- Backend log: the only tracebacks were a duplicate Plotly element ID in an early draft of the QA app, fixed before the scored runs. Later runs had no exceptions.
- In WebKit, one develop run didn't find the "Page Sales" heading right after the nav tap (a harness timing issue); the branch run found it, and the sidebar state matched.
- Untested: real devices and the Safari app (only Playwright WebKit and emulation); production bundles (dev servers only); embedded/iframe and SiS hosting; custom themes beyond light and dark; Community Cloud deploy flow; browsers without `contain-intrinsic-size` (Safari < 17, where stretch-chart fallbacks would not apply, but default-height charts are unaffected).

## Artifacts
- App: `test_app.py` (select a page with `?mode=`). Harness: `qa_lib.py`, `qa_test.py`, `mobile_device.py`, `stretch_shots.py`, `fixed_cols_probe.py`, `overflow_probe.py`
- Data: `results.json`, `console.json`, `mobile_device.json`, `raw/*.json`
- Screenshots: `static_<browser>_<page>_<develop|branch>.png` (full pages), plus the targeted screenshots named above
