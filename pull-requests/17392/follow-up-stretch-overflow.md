# Follow-up: stretch containers and forms overflow fixed-height parents

Start this after the side-by-side alignment PR (branch `lukasmasuch/cq306`) is merged into `develop`. That PR made `height="stretch"` work in horizontal containers and deliberately kept the existing behavior described below, so horizontal and vertical layouts behave the same.

## Problem

A stretch-height `st.container` or `st.form` is capped at its parent's height. When the parent has a fixed height and the content is taller, the content spills past the block's own border, and the parent's scroll area shows inputs crossing the border line. This happens in vertical and horizontal fixed-height containers alike, and has existed since stretch height shipped.

It contradicts the documented behavior of `height="stretch"` on `st.container` (and the same wording on other commands): "The height of the container matches the height of its content or the height of the parent container, whichever is larger."

### Repro

```python
import streamlit as st

# Vertical parent
with st.container(height=250):
    with st.form("vertical", height="stretch"):
        for i in range(5):
            st.text_input(f"Input {i}")
        st.form_submit_button("Submit")

# Horizontal parent
with st.container(horizontal=True, height=250):
    with st.container(border=True, height="stretch"):
        for i in range(12):
            st.write(f"Line {i}")
    st.write("Side")
```

Measured on the merged branch: the stretch block's box is 218px while its content is about 475px (form) or 514px (container), so the inputs and lines overflow the border.

## Root cause

In vertical layouts, `useLayoutStyles` turns stretch height into `height: 100%`. In horizontal layouts, it now turns it into `align-self: stretch` plus `min-height: 100%` and `max-height: 100%`. In both cases, the block's box is exactly as tall as the parent, and nothing lets it grow to fit taller content.

## Proposed fix (prototyped)

Add `min-height: min-content` to stretch-height blocks: on the block's `StyledLayoutWrapper` and on the inner block (`StyledFlexContainerBlock`, or the form's root). Keep `height: 100%` (vertical) and the horizontal `align-self` rules, so nested stretch children still resolve their percentage heights against a definite height.

In a browser prototype (CSS injected on the merged branch):

| Scenario | Before | After |
| --- | --- | --- |
| Stretch form, 5 inputs, 250px parent (vertical and horizontal) | 218px box, inputs spill | 492px, the border wraps the inputs, the parent scrolls |
| Stretch bordered container, 12 lines (vertical and horizontal) | 218px, spills | 515px, wraps |
| Stretch chart inside a stretch card that fits a 300px parent | card 268px, chart 194px | unchanged |

### Scope

- **In scope:** stretch-height blocks without internal scrolling: `st.container` and `st.form`. Check whether any other block type with a height config renders through `StyledLayoutWrapper`.
- **Out of scope:** keep these capped, because they scroll internally:
  - `st.tabs`. It renders through `Tabs`, not `StyledLayoutWrapper`, and its docstring promises that overflowing content scrolls inside the active panel.
  - Elements such as `st.dataframe`, `st.data_editor`, charts, `st.text_area`, `st.chat_input` and `st.code`. They go through `StyledElementContainer`.

### Likely files

- `frontend/lib/src/components/core/Layout/useLayoutStyles.ts`, or `BlockNodeRenderer` in `frontend/lib/src/components/core/Block/Block.tsx`. Apply the min-height only to blocks, not to elements.
- `frontend/lib/src/components/core/Block/styled-components.ts` (`StyledLayoutWrapper` and `StyledFlexContainerBlock` already accept the `minHeight` prop).
- `frontend/lib/src/components/widgets/Form/` if the form root needs the same rule.
- Docstrings: confirm the "whichever is larger" wording on `st.container`, `st.form` and `st.metric` matches the result. `st.metric` is an element; decide whether it should grow too, or adjust its docstring.
- Internal docs: `.claude/skills/understanding-streamlit-architecture/references/layout.md` (stretch-height rows in the `useLayoutStyles` table).

## Validation plan

1. **Unit tests:** `useLayoutStyles` and `Block` produce the new min-height for stretch blocks, and don't add it to elements or tabs.
2. **Before/after browser comparison:** check out `develop` versions of the changed files in a running `make debug` session, measure, then restore your changes. Measure:
   - Overflowing stretch forms and containers, in vertical and horizontal fixed-height parents (should now grow).
   - Stretch blocks whose content fits (should still fill the parent exactly).
   - Nested stretch charts and dataframes inside stretch cards, both fitting and overflowing (nothing collapses or ratchets).
   - `st.tabs(height="stretch")` in fixed-height parents (must still scroll inside the panel).
   - Stretch blocks in content-sized parents (unchanged).
   - Stretch blocks in `st.columns`, dialogs and the sidebar.
3. **E2E regression run:** on macOS, run the layout-related E2E files once on the unmodified build to create darwin baseline snapshots (`e2e_playwright/__snapshots__/darwin` is gitignored), then rebuild with the fix and re-run. At least: `st_layouts_container_*_test.py`, `st_container_test.py`, `st_form_test.py`, `st_tabs_test.py`, `st_columns_test.py`, `st_dialog_test.py`, `st_text_area_test.py`, `st_chat_input_test.py`, `st_dataframe_dimensions_test.py`, `st_vega_charts_height_test.py`.
4. **Cross-browser:** confirm `min-height: min-content` in the block axis behaves the same in Chromium, Firefox and WebKit. CI runs all three.
5. **New E2E assertion:** in an existing layout test, a stretch form in a fixed-height parent has a box at least as tall as its content. Add a negative check that stretch tabs stay capped.

## Acceptance criteria

- Stretch containers and forms are as tall as the larger of their content and their parent, in vertical and horizontal fixed-height parents.
- Blocks whose content fits are unchanged. Tabs, dataframes and charts with stretch height stay capped, and their internal scrolling is unchanged.
- Nested stretch content inside fitting stretch cards renders the same as before.
- The only snapshot diffs are scenarios where a stretch block previously overflowed its border.

## Related pre-existing issues (separate tickets)

Noticed while working on the side-by-side alignment PR. None of these were caused by it:

- **Element toolbar clipping:**
  - In `st.container(horizontal=True, wrap=False)`, chart and dataframe toolbars are fully clipped. Horizontal scrolling (`overflow-x: auto`) forces the vertical axis to clip too.
  - In any fixed-height container, the top of the toolbar is cut off because `overflow: auto` applies even when nothing scrolls.
- **Vega charts with `height="stretch"`** keep their size after a taller sibling shrinks: the rendered canvas feeds back into the row height. This happens in `st.columns` and now in horizontal containers.
- **`st.graphviz_chart(height="stretch")`** in a horizontal container renders as a narrow sliver (about 16px wide).
- **`st.line_chart(height="stretch")` has no fallback height.** Vega charts with stretch height size themselves only from their container, so they collapse when nothing gives them a height:
  - At the top level of a page, outside any fixed-height container: 0px.
  - Alone in a content-sized horizontal row, or next to other stretch charts: 0px.
  - Next to a short sibling such as a button: the button's height (40px), which clips the series.

  A fallback chart height when no definite height is available would fix all three, similar to how `st.dataframe` falls back to auto height at the root (`shouldUseStretchHeight`). The automated QA on PR #17392 flagged these cases.
- **`st.pills` and `st.segmented_control`** are slightly shorter than inputs and buttons, so they never line up exactly in labeled rows. This is a design decision: consider matching the input height.
- **`vertical_alignment="distribute"`** on a horizontal container stretches a `st.text_area`'s outer box but not the textarea inside it.
