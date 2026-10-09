> **Status:** R1 and R2 below were fixed after this report: stretch children in horizontal containers also get `min-height`/`max-height: 100%`, which keeps fixed-height rows identical to `develop` (re-verified before/after and with E2E). Screenshot paths refer to local files that are not uploaded.

# QA report: side-by-side layout fixes (branch `lukasmasuch/cq306`)

## Summary

- **Date:** 2026-10-09
- **Branch:** `lukasmasuch/cq306` (uncommitted working tree on top of `f727bc85ca`)
- **Method:** `make debug work-tmp/qa/app/app.py` (branch frontend, port 3001) plus a **baseline frontend** (pristine `HEAD` frontend extracted with `git archive` into `work-tmp/qa/baseline/`, served by Vite on port 3091 against the same backend). Every measurement below was taken on both frontends with Playwright bounding boxes / computed styles, so "baseline" values are real measurements, not reasoning from the diff.
- **Checks run:** ~190 automated checks across 12 scripts (results in `work-tmp/qa/results-*.json`), ~300 screenshots in `work-tmp/qa/shots/`.
- **Overall status:** **PASS with 1 regression** (medium) plus a few behavior changes worth a conscious decision.

## Confirmed regressions

### R1 (medium): `st.tabs(height="stretch")` in a fixed-height horizontal container no longer scrolls inside the tab panel

The `st.tabs` docstring promises: *"`stretch`: the height of the container matches the height of the parent container, and content that overflows scrolls inside the active tab panel."* On the branch, inside a fixed-height horizontal container with the default `wrap=True`, the tabs grow to their full content height and the **whole row** scrolls, so the tab bar (and every sibling) scrolls out of view.

```python
import streamlit as st

with st.container(horizontal=True, height=250):
    long_tab, short_tab = st.tabs(["Long", "Short"], height="stretch")
    with long_tab:
        for i in range(15):
            st.write(f"Tab line {i}")
    short_tab.write("Short")
    with st.container(border=True):
        st.write("Side card")
```

| | Tabs height | Active panel scrollHeight / clientHeight | Row scrollHeight / clientHeight |
|---|---|---|---|
| Baseline | 218px | 640 / 178 (panel scrolls) | 248 / 248 (no row scroll) |
| Branch | 664px | 640 / 624 | 694 / 248 (row scrolls) |

After scrolling to the end: branch tab bar is at -430px relative to the row (gone); baseline tab bar stays at +16px.
Screenshots: `shots/fixed-f1-branch.png`, `shots/fixed-f1-baseline.png`, `shots/fixed-f1-scrolled-branch.png`, `shots/fixed-f1-scrolled-baseline.png`.

- Vertical fixed-height containers are unaffected (identical to baseline).
- With `wrap=False` the branch behaves correctly (tabs 218px, panel scrolls).
- **Root cause:** in a horizontal parent, stretch is now `height: auto; align-self: stretch`. In a multi-line (`flex-wrap: wrap`) container the flex line's cross size is the tallest item's *content* height, which isn't capped at the container's definite height. A single-line container (`wrap=False`) uses the container height for the line, so it is fine.
- **Candidate fix (validated in-browser, not applied):** also set `max-height: 100%` on stretch-height children in horizontal parents. Injecting that style restored baseline behavior for tabs (218px, panel scrolls), bordered containers, forms, and dataframes (see R2). It did not change content-sized rows: the H1, H4 (wrapped lines), and H6 measurements were unchanged, because a percentage max-height is ignored when the row's height is content-based.

### R2 (low): other stretch children with tall content now overflow fixed-height horizontal containers instead of being sized to them

Same root cause as R1. In a fixed-height horizontal container (wrap=True), stretch children with content taller than the container are no longer sized to the container:

| Scenario (fixed row height) | Baseline | Branch |
|---|---|---|
| `st.container(border=True, height="stretch")` with 12 lines (250px row) | card 218px, content spills past the border, row scrolls | card 515px (border encloses content), row scrolls |
| `st.form(height="stretch")` with 5 inputs (250px row) | form 218px | form 492px, row scrolls |
| `st.dataframe(df, height="stretch")` in a 120px row | 88px, fits | 144px, overflows, row scrolls |

The container/form case is arguably nicer on the branch, but it now differs from vertical layouts, where stretch means "exactly the container height". The dataframe case is a small regression: a stretch dataframe in a short fixed row now needs an extra scroll. The R1 fix would restore all three.
Repro: `work-tmp/qa/app/pages_qa/fixed_overflow.py` (F2, F3, F5). Screenshots: `shots/fixed-f2-*.png`, `shots/fixed-f3-*.png`, `shots/fixed-f5-*.png`.

## Behavior changes to confirm (not necessarily bugs)

1. **Wrapped lines in fixed-height or stretched rows split the height.** When a fixed-height horizontal container wraps at narrow widths, `align-content: normal` (which behaves as stretch) shares the container height between lines.
   - Example: H6, a 300px row at a 420px viewport. On the branch, the stretch card and metric are 151px each and the wrapped content card fits, with no scroll. On baseline, each stretch child was 268px and the content card overflowed, so the container needed an inner scroll (scrollHeight 372).
   - The same applies to a nested `st.container(horizontal=True, height="stretch")` whose children wrap (N1). The stretch child gets its line's share (166px), and a content-height child sits at the top of the second line with empty space below it.
   - Screenshots: `shots/horiz-h6-narrow420-*.png`, `shots/nested-n1-branch.png`.
2. **Bottom-aligned horizontal rows that contain only checkboxes/toggles grow by 8px** (24px to 32px), because the new margin applies even when there is no labeled input. Bottom-aligned columns already behaved this way. Screenshot: `shots/checkbox-k3-*.png`.
3. **`st.space("stretch")` in center/bottom-aligned columns now expands.** Because columns stretch to the row height, a column like `[text, st.space("stretch"), button]` now pins the button to the bottom and the text to the top. Before, both were grouped at the bottom. This follows from fix 2 but is visible in existing apps. Screenshot: `shots/columns-c10-w1280-*.png`.
4. **Side improvement:** `st.text_area` and `st.chat_input` with `height="stretch"` and a pixel `width` in a row now respect the width (200px). Baseline ignored it because of the `flex: 1 1 8rem` override (224px).

## Fixes not fully effective (remaining defects, not regressions)

- **`st.graphviz_chart(g, height="stretch")` in a horizontal row** renders as a 16px-wide sliver (SVG 16x432; default `width="content"`). Baseline rendered it invisible (0x0). The same chart renders correctly in `st.columns` and in fixed vertical containers (214x400). The likely cause is that GraphViz measures its own content-sized width while the row height is still settling, then stays stuck. Repro: `pages_qa/sweep.py`. Screenshots: `shots/sweep-graphviz_chart-*.png`.
- **A stretch Vega chart without a taller sibling** gets 0px when alone in a row (same on baseline) and 40px next to a button (baseline 0px). That is technically "match the tallest sibling" but produces an unusable chart.

## Verified working

**Fix 1: stretch in horizontal containers** (all compared against baseline)

- Stretch cards, metrics, unbordered containers, and pricing cards with a pinned `st.space("stretch")` button match the tallest sibling (H1, H2, H9, H10). Content-height siblings and row heights are unchanged.
- With `vertical_alignment` top/center/bottom, stretch children fill the row, and the position and height of content children, metrics, and buttons are identical to baseline (H3). `distribute` is identical to baseline and matches the new docstring wording.
- With `wrap=True`, each wrapped line equalizes separately at 1280px and 500px (H4). `wrap=False` works (H5).
- Fixed `height=300` rows (bordered, and unbordered with `wrap=False`) still fill to 268px and 300px (H6).
- `st.space("stretch")` and `st.space(50)` boxes, `align-self`, and row heights are identical to baseline (H7).
- Pixel and content widths on stretch-height cards and metrics keep their width and fill the height (H8).
- Stretch cards follow a sibling expander as it expands and collapse back exactly (H11).
- Nested contexts: stretch rows inside columns, expander, tabs, form, popover, bordered columns, sidebar, and dialogs all work (N2–N9, S1, DLG1). Wrapped rows in the popover, sidebar, and bordered column equalize per line.
  - Bonus: on baseline, a wrapped row inside a bordered column gave stretch children the whole row height (306px) and pushed the second line out of the row. The branch fixes this (N9).
- A horizontal `height="stretch"` container inside a fixed 400px vertical container fills it, and its stretch children fill the row (N6).
- Stretch widgets in rows match the tallest sibling: `st.text_area` (input field reaches the row bottom; long text scrolls inside; resize handle `none`, same as baseline), `st.chat_input`, `st.tabs` (short tab), `st.form`, `st.dataframe`, `st.line_chart` (baseline 0px), Plotly, `st.skeleton` (baseline 0px), and `st.iframe` (W1–W6).
- Sweep: `st.code`, `st.table`, `st.data_editor`, area/bar/scatter charts, `st.map`, `st.echarts_chart`, and a metric with a chart all fill a 432px row.
- Heights stay stable over 8s and after a 1280 → 900 → 1280px viewport round-trip, with no growth loops (12 rows checked).
- No React unknown-prop warnings. The changed unit tests pass (`Block`, `ElementNodeRenderer`, `useLayoutStyles`: 263 tests).

**Vertical layouts unchanged:** deep descendant boxes are identical to baseline for stretch charts, dataframes, containers, text_area, chat_input, skeleton, metric, tabs, form, and `st.space` inside fixed containers. Also identical: `st.form(height=400)`, `st.tabs(height=300)`, the old doc example with stretch containers in columns, and fixed containers in the sidebar and dialog (V1–V13, S2, DLG2).

**Fix 2: column vertical alignment**

- Leaf content positions (labeled input, button, checkbox, toggle, markdown) are pixel-identical to baseline for top/center/bottom at 1280px and 600px (stacked).
- Bordered columns: content positions are identical, and all columns are now equal height (baseline center/bottom: 100/72/182 → branch 182/182/182). This also holds for `wrap=False` columns, bordered bottom-aligned columns in a dialog, and nested columns.
- `height="stretch"` children fill center/bottom columns (C3).
- An expander inside a bottom-aligned column keeps the same leaf positions when expanded (C8).
- Columns stack normally at ≤640px.

**Fix 3: checkbox/toggle margins**

- In a bottom-aligned horizontal row, the checkbox and toggle get `margin-bottom: 8px` and are exactly centered on the input field (cy 569.6, same as the input and button; baseline was 8px lower). This also works in the sidebar and next to a selectbox with a help icon.
- Top/center/distribute rows are unchanged.
- Checkboxes inside nested vertical or top-aligned horizontal containers are not matched. A nested *bottom-aligned* horizontal container applies its own rule, which is correct.
- The existing bottom-aligned column rule is unchanged.

**Fix 4: docstring:** the `distribute` behavior matches the new wording.

**Fix 5: text_area and audio_input heights**

- `height=68` with a collapsed label is 68px (baseline 70px).
- A visible label gives a 96px minimum (baseline 98px), matching the docstring. `height=60` and `height=96` give 96px, and `label_visibility="hidden"` also gives 96px.
- Default, `height=98`, `height=150`, `height="content"` (short and long), auto-grow and shrink-back, and manual drag-resize (it shrinks to the 68px field minimum) are unchanged.
- `st.audio_input` is 96px (baseline 100px) and its element container equals the widget height. Text below it moves up 4px.
- At full width with collapsed labels, `st.file_uploader`, `st.audio_input`, and `st.text_area(height=68)` are all exactly 68px, so the skill-doc claim holds. In narrow columns the uploader grows (98px), as the doc says.

**Skill doc examples** (`layouts.md`, `best-practices.md`) render as described:

- Bottom-aligned widget row: labeled inputs, toggle, and button share one center line.
- The collapsed-label toolbar shares one center line.
- `st.space("small")` top-aligns a button with a captioned input.
- KPI metrics with `height="stretch"` in columns are equal height.
- Pricing cards get "Choose" buttons pinned to a common bottom.
- The BAD example is visibly misaligned, the GOOD example is aligned, and the "center" counter-example is misaligned as claimed.
- The default-height claims hold: buttons and unlabeled inputs are 40px, labeled inputs 68px, checkbox/toggle/feedback 24px, and pills/segmented control 38.4px.

**Element toolbar:** on hover it is fully visible and unclipped for charts and dataframes in a plain row, in stretch cards, and as stretch-height siblings.

**Dark theme and 390px mobile spot checks:** no exceptions, and the layouts look correct (`shots/spot-*.png`).

## Pre-existing issues noticed (same on baseline)

- `st.line_chart(height="stretch")` in a content-height vertical container (root) renders at 0px.
- An Emotion warning (`The pseudo class ":first-child" is potentially unsafe...`) and Vega-Lite "spec uses v5" warnings appear in the dev console on both frontends.
- With `vertical_alignment="distribute"`, a button's element container stretches but the visible button stays at the top.
- The known items from the brief (toolbar clipping in fixed-height and `wrap=False` containers, Vega not shrinking back, the distribute text_area inner box, uneven widths in horizontal containers) were not re-reported.

## Test plan coverage (scenario → test IDs)

| Area | IDs |
|---|---|
| Horizontal stretch basics, alignment, wrapping, fixed height, `st.space`, widths | H1–H11 |
| Stretch widgets, charts, tabs, forms in rows; stability; sweep | W1–W13, STAB-*, SW-* |
| Nested contexts, sidebar, dialog, popover | N1–N9, S1–S2, DLG1–DLG4 |
| Fixed-height overflow and wrapping | F1–F8, F1b, H6-narrow |
| Vertical unchanged | V1–V13 |
| Columns | C1–C10 at 1280px and 600px |
| Checkbox/toggle margins | K1–K7 |
| Text area / audio input | TA-*, AUD-*, T5 |
| Skill docs | D1–D10 |
| Toolbar, dark theme, mobile | TB-*, SPOT-* |

## Notes

- E2E tests were not run, because `make run-e2e-test` needs a fresh `make frontend-fast` build that writes into `lib/streamlit/static`.
- Artifacts: QA app in `work-tmp/qa/app/`, scripts in `work-tmp/qa/qa_*.py` (shared helpers in `qa_lib.py`), raw results in `work-tmp/qa/results-*.json`, screenshots in `work-tmp/qa/shots/`. The baseline frontend copy in `work-tmp/qa/baseline/` (node_modules are symlinks) can be deleted.
- To rerun: start `make debug work-tmp/qa/app/app.py` (port 3001) and the baseline with `cd work-tmp/qa/baseline/frontend/app && DEV_SERVER_BACKEND_URL=http://localhost:8501 VITE_PORT=3091 node ../node_modules/vite/bin/vite.js`. Then run `PYTHONPATH=<repo>:work-tmp/qa uv run python work-tmp/qa/qa_<area>.py`.
