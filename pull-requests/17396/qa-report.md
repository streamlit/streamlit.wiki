> **Update:** E1 (content-width stretch chart collapses) was fixed in #17396 after this report.

# QA Report: Stretch-height layout

## Summary
- **Date:** 2026-10-09
- **Branch:** lukasmasuch/wklz6
- **Total tests:** 31
- **Passed:** 30
- **Failed:** 1
- **Blocked:** 0

## Overall status
FAIL

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Stretch chart fallback beside a short button | Line chart height 350px |
| F2 | Stretch chart matches a tall card, then shrinks | 515px beside the tall card, then 350px after turning "Tall card" off |
| F3 | Top-level and content-height stretch charts | Both 350px |
| F4 | Stretch chart in a fixed-height container | Chart 288px inside a 320px parent; does not use the 350px fallback |
| F5 | Chart inside a definite stretch container | Card 248px in a 280px parent; chart 174px (fills leftover space, wraps content) |
| F6 | Top-level stretch container around a stretch chart | Card 424px wraps a 350px chart |
| F7 | Plotly stretch fallback | No figure height is 450px; figure height 280px is kept. A short sibling does not squash either chart |
| F8 | Plotly inside a definite stretch container | Chart 174px in a 248px card inside a 280px parent |
| F9 | Stretch form and card grow past a fixed parent | Form 576px and card 515px, both taller than their 250px parents, and each box covers its content |
| F10 | Stretch tabs stay capped and scroll | Tab panel 178px inside a 250px parent, with content scrolling |
| F11 | Stretch dataframe matches a tall card | Both 432px |
| F12 | Stretch graphviz keeps a natural size | SVG rendered at 124×251px |
| F13 | Two stretch text areas share a fixed container | Each field is 156px and neither exceeds the 360px parent |
| E2 | Stretch chart in a content-height column | 350px |
| E3 | Plotly figure height inside a definite stretch container | 174px chart; card stays inside the 280px parent |
| E4 | Short stretch container fills its fixed parent | Card 188px inside a 220px parent and wraps its short content |
| V1 | Distribute and center text areas hug the textarea | Root is 94px and the textarea is 92px in both rows. The neighboring card is 349px |
| V2 | Stretch text area fills a fixed container | Field 268px inside a 300px parent |
| V3 | Nav sections after an ungrouped page keep top margin | "Reports" follows an `li` and has margin-top 16px. "Admin" follows that section and also has 16px |
| V4 | Segmented control and pills keep their corner radii | Segmented control: Alpha 8px left, Beta square, Gamma 8px right. Pills are fully rounded (9999px), which is the existing pill style |
| V5 | Deploy dialog cards keep the outer bottom radii | First card bottom-left 12px. Last card bottom-right 12px and bottom-left 0 |
| V6 | Fallback chart at a 500px viewport | Still 350px |
| I1 | Stretch form submits the entered name | Filling "Form name" with Ada and submitting shows "Form result: Ada" |
| I2 | Switching stretch tabs | "Short tab content" is visible and the panel stays within the parent |
| I3 | Segmented control and pills update app output | Selecting Beta and Two shows "Segmented value: Beta" and "Pill value: Two" |
| I4 | Narrowing to mobile collapses the sidebar without persisting it | `data-collapsed` becomes true at 500px. No `stSidebarCollapsed*` localStorage entry is written |
| I5 | Widening does not collapse an expanded sidebar | Still expanded at 1440px |
| I6 | A sidebar expanded on a narrow window stays expanded when widened | After expanding at 500px, widening to 1280px leaves it expanded |
| I7 | Nav section page renders and Home can be restored | Reports page renders; Home still shows "QA app ready" |
| L1 | Browser console has no uncaught errors | No page errors or React/TypeError exceptions during the run |

### Failed tests
| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| E1 | Content-width stretch chart does not collapse | `st.line_chart(..., width="content", height="stretch")` in a horizontal row renders at 0×0. The element slot shrinks to the 16px minimum width and the row height of the button (40px) | `e1_row.png` |

### Blocked tests
| ID | Scenario | Reason |
|----|----------|--------|
| | | None |

## Issues found

### Issue 1: Content-width stretch chart collapses to nothing in a horizontal row
- **Severity:** High
- **Test ID:** E1
- **Description:** A line chart with `width="content"` and `height="stretch"` inside a content-height horizontal container is not drawn. The chart node is 0×0 (`contain: none`, computed width and height `0px`). Its element container is only 16×40px (`flex: 0 0 fit-content`, `min-width: 16px`), so the row is as tall as the neighboring button and the chart is invisible. Size containment is correctly skipped for content width, but that also skips the default-height fallback (`contain-intrinsic-height`). `height: 100%` then has no definite parent height to resolve against, and the fit-content slot shrinks to the minimum width.
- **Steps to reproduce:**
  1. Run an app with a short horizontal container:
     ```python
     import pandas as pd
     import streamlit as st

     df = pd.DataFrame({"x": [1, 2, 3, 4], "y": [10, 20, 15, 25]})
     with st.container(horizontal=True):
         st.line_chart(df, x="x", y="y", width="content", height="stretch")
         st.button("Content-width neighbor")
     ```
  2. Open the app at a desktop width.
  3. Look at the row next to the button.
- **Expected:** The chart keeps a usable width and a usable height (the layout notes say stretch charts without a definite parent height fall back to the default chart height, and content-width charts must not be collapsed by size containment).
- **Actual:** No chart is visible. Measured `stVegaLiteChart` box is 0×0; `stElementContainer` is 16×40px.
- **Screenshot:** `e1_row.png`

## Recommendations
- Give a `height="stretch"` chart a real fallback height when its parent height is indefinite, including when `width="content"`. Do that without `contain: size`, which the implementation already avoids because it would collapse a content-width chart.
- Keep the element container from shrinking to the 16px minimum when the chart has an intrinsic size.
- Stretch-width charts, Plotly, forms, tabs, graphviz, text areas, nav spacing, deploy-card radii, segmented-control caps, and sidebar auto-collapse behaved as documented and do not need changes from this pass.

## Notes
- There is no pull request. The feature is the uncommitted working tree on `lukasmasuch/wklz6`. The branch has no commits of its own and is one unrelated commit behind `origin/develop` (`[fix] Add AppTest support for st.audio_input`). No spec and no agent-wiki documents were found. Expected behavior comes from `.claude/skills/understanding-streamlit-architecture/references/layout.md` and the layout diff.
- Debug app: `http://localhost:3002`. Session directory: `/Users/lukasmasuch/conductor/workspaces/streamlit/beirut-v3/work-tmp/debug/20261009-231848-test_app.py-70812`.
- I1, I3, and V4 failed on the first Playwright pass because the harness filled the text-input wrapper, looked for `role="button"` on radio segments, and expected pills to use the segmented-control 8px cap. A second pass against the same server passed them: form submit works, radio selection works, segmented caps are 8px, and pills are fully rounded (`theme.radii.full`, 9999px). Those are not product failures.
- The first button in the segmented control is also `:first-child`, so this page does not prove that the `:first-of-type` change is what paints the cap. The visible radii are correct.
- Backend tracebacks are only from the first harness draft, which passed `key=` to `st.line_chart`. That was fixed in the QA app before the scored run. Frontend logs repeat `Cannot send rerun backMessage when disconnected from server` when a browser session disconnects. No uncaught exception or React error showed up while the app was in use.
- Final viewport screenshot: `final_state.png`.
