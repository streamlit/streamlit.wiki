# Follow-ups from the side-by-side alignment PR

Follow-ups collected while working on [#17392](https://github.com/streamlit/streamlit/pull/17392) ("[fix] Improve alignment of elements placed side by side"). Start them after that PR is merged. Unless noted otherwise, every item is a pre-existing issue that also happens on `develop`, not a regression from #17392.

## Overview

| # | Follow-up | Type | Priority | Effort |
| --- | --- | --- | --- | --- |
| 1 | Stretch containers and forms overflow fixed-height parents | Bug | High | Small code, about an hour of validation |
| 2 | Stretch charts have no fallback height | Bug | High | Medium |
| 3 | Stretch Vega charts don't shrink back | Bug | Medium | Medium (pair with 2) |
| 4 | Element toolbar clipped in `wrap=False` rows and fixed-height containers | Bug | Medium | Medium |
| 5 | `st.graphviz_chart(height="stretch")` is a narrow sliver in rows | Bug | Low | Small |
| 6 | Pills and segmented control are shorter than inputs | Design | Medium | Small code, needs design sign-off |
| 7 | Checkbox/toggle offset in top-aligned horizontal containers | Design | Low | Small |
| 8 | Equal widths for mixed content in horizontal containers | Feature | Medium | Needs a spec |
| 9 | `distribute` stretches the text area's box but not the textarea | Bug | Low | Small |
| 10 | `horizontal_alignment="distribute"` in vertical containers may not match its docstring | Unverified | Low | Small |
| 11 | Release notes for the visible changes in #17392 | Docs | High | Small |
| 12 | Dev console warnings seen during QA | Chore | Low | Small |
| 13 | Open suggestions from the last automated review of #17392 | Docs/tests | Low | Small |

## 1. Stretch containers and forms overflow fixed-height parents

A `height="stretch"` container or form is capped at its parent's height. When the parent has a fixed height and the content is taller, the content spills past the block's own border. This happens in vertical and horizontal parents alike. It contradicts the docstring, which promises "the height of its content or the height of the parent container, whichever is larger".

- **Prototyped fix:** add `min-height: min-content` to stretch-height blocks (wrapper and inner block), keeping `height: 100%`. Tabs, dataframes and charts stay capped because they scroll internally.
- **Risk:** it changes vertical layouts on `develop` too, so it needs the same before/after and E2E comparison used for #17392.
- **Details:** repro, measurements, scope, likely files, validation plan and acceptance criteria are in [`follow-up-stretch-overflow.md`](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17392/follow-up-stretch-overflow.md).

## 2. Stretch charts have no fallback height

Vega charts with `height="stretch"` size themselves only from their container, and they wait for a non-zero container height before rendering. When nothing gives them a definite height, they collapse.

```python
import pandas as pd
import streamlit as st

df = pd.DataFrame({"x": [1, 2, 3, 4], "y": [2, 5, 3, 6]})

st.line_chart(df, x="x", y="y", height="stretch")  # Top level: 0px

with st.container(horizontal=True):
    st.line_chart(df, x="x", y="y", height="stretch")  # Alone in a row: 0px

with st.container(horizontal=True):
    st.line_chart(df, x="x", y="y", height="stretch")
    st.button("Neighbor")  # Chart matches the 40px button; the series is clipped
```

- **Evidence:** on `develop`, stretch charts in horizontal rows were always 0px. #17392 makes them match a taller sibling but can't help when there isn't one. The automated QA on #17392 flagged all three cases (F3, F23, F26).
- **Suggested fix:** when no definite height is available, fall back to the chart's default height, similar to how `st.dataframe` falls back to auto height at the root (`shouldUseStretchHeight` in `frontend/lib/src/components/widgets/DataFrame/dimensionUtils.ts`). Start in `ArrowVegaLiteChart.tsx` (`useStretchHeight`, `needsContainerHeight`).
- **Open question:** should a stretch chart next to a short sibling use the default height (making the row taller) or the sibling's height? Decide before implementing.
- **Also check:** ECharts, Plotly, Deck.gl and graphviz with stretch height in the same cases.

## 3. Stretch Vega charts don't shrink back

Once a stretch Vega chart has rendered at a large height, it keeps that height after a taller sibling shrinks. The rendered canvas feeds back into the row's intrinsic height.

```python
import streamlit as st

tall = st.toggle("Tall", value=True)
with st.container(horizontal=True):
    with st.container(border=True):
        for _ in range(10 if tall else 2):
            st.write("Line")
    st.line_chart([3, 5, 4, 6, 8, 7, 9], height="stretch")
# Toggle off: the card shrinks, but the row stays tall because of the chart.
```

- **Evidence:** measured the same 432px "stuck" height in `st.columns` on `develop` and in horizontal containers on #17392. Metrics, bordered containers and dataframes with stretch height do shrink back correctly.
- **Suggested fix:** keep the chart's rendered size from contributing to its container's intrinsic height when it uses stretch height (for example `contain: size` on the chart container). That alone makes item 2 worse (0px), so solve both together.

## 4. Element toolbar clipped in `wrap=False` rows and fixed-height containers

The chart and dataframe toolbar sits above the element (negative `top`) and is clipped by any ancestor that doesn't use `overflow: visible`.

- **`st.container(horizontal=True, wrap=False)`:** the toolbar is completely hidden. Horizontal scrolling (`overflow-x: auto`) forces the vertical axis to clip too, and the 0.2rem focus-ring padding in `StyledFlexContainerBlock` is much smaller than the toolbar offset.
- **Any fixed-height container** (`height=300`, vertical or horizontal): the top half of the toolbar is cut off whenever the element is at the top of the container, even when nothing scrolls, because `overflow: auto` applies regardless.
- **Evidence:** an A/B check on `develop` and on #17392 gave identical results: 0 of 6 sample points visible in `wrap=False` rows, 3 of 6 in fixed-height containers, and 6 of 6 everywhere else.
- **Suggested fix:** when the nearest clipping ancestor would cut the toolbar off, show it inside the element's top edge instead (like tooltips flipping placement). Alternatively, render the toolbar in the floating overlay portal. Relevant code: `frontend/lib/src/components/shared/Toolbar/` (`getOverlayToolbarTopDistance`).

## 5. `st.graphviz_chart(height="stretch")` is a narrow sliver in rows

In a horizontal container, a stretch-height graphviz chart renders about 16px wide. On `develop` it was invisible (0px tall). It renders correctly in columns and in fixed-height vertical containers.

- **Suggested fix:** check the graphviz element's width handling in horizontal layouts. Other charts get a minimum stretch width (`MinStretchWidth.LARGE`, 14rem) through `ElementContainerConfig`; graphviz may be missing it. Start in `GraphVizChart.tsx` and the `graphvizChart` case of `ElementNodeRenderer.tsx`.

## 6. Pills and segmented control are shorter than inputs

`st.pills` and `st.segmented_control` are 8px shorter than input fields and buttons. They never line up exactly in labeled rows: with bottom alignment their labels sit 8px lower, and with center alignment the labels are 4px off.

- **Suggested change:** match the input and button height so toolbars and filter rows line up. This is a design decision; check with design first.
- **Watch for:** snapshot churn across pills, segmented control, feedback and button-group tests, and possible effects on `wrap=False` option rows.

## 7. Checkbox/toggle offset in top-aligned horizontal containers

Top-aligned columns push a leading checkbox or toggle down 8px so it centers on a button at the top. #17392 deliberately added only the bottom-aligned rule to horizontal containers. Applying the top rule there would shift every checkbox-only row, which is the default layout, by 8px. As a result, in a top-aligned horizontal container, a checkbox next to a button sits slightly above the button's center.

- **Decide:** leave as is (recommended: `vertical_alignment="center"` already aligns them), or apply the offset only when the row also contains taller controls (for example with `:has()`).

## 8. Equal widths for mixed content in horizontal containers

In horizontal containers, a metric's width depends on its content: a bordered metric with `chart_data` gets a larger flex basis than one without. Mixed metric cards therefore get uneven widths (measured 486, 365 and 357px for three cards), and the skill guidance has to recommend `st.columns` when cards should share a width.

- **Related:** [#12900](https://github.com/streamlit/streamlit/issues/12900) (equal widths for multiple stretch elements) and [#16308](https://github.com/streamlit/streamlit/issues/16308) (relative stretch widths).
- **Suggested next step:** write a short product spec. Options include an equal-width mode on `st.container(horizontal=True)`, or `flex-basis: 0` for stretch-width children, which is a behavior change.

## 9. `distribute` stretches the text area's box but not the textarea

With `st.container(horizontal=True, vertical_alignment="distribute")`, the text area's outer box stretches to the row height but the inner textarea keeps its height. The result looks like an empty field with the resize handle in the middle.

- **Suggested fix:** let the textarea fill a stretched root (flex) in this case, or keep the text area out of the cross-axis stretch. Low priority; `distribute` in horizontal containers is rarely used.

## 10. `horizontal_alignment="distribute"` in vertical containers may not match its docstring

Unverified. #17392 found that `vertical_alignment="distribute"` in horizontal containers maps to `ALIGN_UNDEFINED`, which the frontend renders as `align-items: stretch`, and the docstring was corrected. The same mapping applies to `horizontal_alignment="distribute"` in vertical containers (`get_align` in `lib/streamlit/elements/lib/layout_utils.py`). Its docstring says it "aligns the elements the same as `"left"`".

- **To check:** whether elements without an explicit width config render full width with `distribute` but shrink-wrapped with `"left"`. If they differ, update the docstring the same way as for `vertical_alignment`; don't change the mapping, which would break existing layouts.

## 11. Release notes for the visible changes in #17392

The changes are intended, but apps that already use these parameters will look different. Call them out in the release notes:

- `height="stretch"` children in horizontal containers now match the tallest sibling in their row (per wrapped line). In center- or bottom-aligned rows, stretch children fill the row instead of following the alignment.
- `st.columns(vertical_alignment="center" | "bottom")` keeps bordered columns at equal height, and stretch content inside those columns now fills the column (including `st.space("stretch")`).
- Checkboxes and toggles in bottom-aligned horizontal containers move up 8px to line up with labeled inputs. A bottom-aligned row containing only checkboxes is 8px taller.
- `st.audio_input` has 4px less space below it, and the minimum `st.text_area` height is 2px smaller (68px with a collapsed label, 96px with a visible one).

## 12. Dev console warnings seen during QA

Both appeared on `develop` and on #17392, and neither affected layout:

- An Emotion warning about the `:first-child` pseudo-class being unsafe with server-side rendering.
- Vega-Lite warnings about a v5 spec.
- The automated QA also saw "Cannot update a component (AppView) while rendering a different component (Sidebar)", which comes from `Sidebar.tsx`.

Worth a quick cleanup pass if the warnings get in the way of debugging.

## 13. Open suggestions from the last automated review of #17392

The last automated review approved #17392 but left nine non-blocking suggestions. They weren't addressed because the local workspace was gone by then:

- **Docstrings:**
  - `st.chat_input` (`chat.py`) and `st.skeleton` (`skeleton.py`): say that `height="stretch"` in a horizontal row matches the tallest element in the row.
  - `st.container` and `st.tabs` (`layouts.py`): say that this applies to content-sized rows, and that a fixed-height parent still caps the height.
- **E2E coverage:**
  - Stretch `st.tabs` next to a taller sibling, including scrolling in a fixed-height row.
  - A wrapping row where each line has a different tallest element.
- **Comments:**
  - The `st.space` comment in `StyledElementContainerLayoutWrapper.tsx`.
  - `useLayoutStyles.ts`: also mention content-sized rows.
  - `Block.tsx`: list an "otherwise" case in the height comment.

## Considered and declined

- **Clarify the `st.space("small")` docstring** (it equals a label's height only together with the default 16px gap). Declined: custom vertical gaps are rare, and columns always use the default gap.
- **Map `vertical_alignment="distribute"` in horizontal containers to `"top"`** to match the old docstring. Declined: `distribute` already stretches bordered containers, metrics and text areas, and existing apps may rely on that. #17392 updated the docstring instead.
