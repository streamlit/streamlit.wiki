# Layouting optimization: findings and PR queue

A record of a hands-on validation of Streamlit's native layout API and a ranked
queue of small PRs. Written so a coding agent can pick the next PR from the
[queue](#pr-queue) without re-running the exploration.

The exploration followed three merged layout fixes:

- [#17392](https://github.com/streamlit/streamlit/pull/17392): alignment of
  elements placed side by side (`height="stretch"` in horizontal containers,
  column alignment, checkbox offsets, embedded-skill guidance).
- [#17410](https://github.com/streamlit/streamlit/pull/17410): stretch Vega and
  Plotly charts fall back to their default height.
- [#17424](https://github.com/streamlit/streamlit/pull/17424): stretch
  containers and forms grow with their content.

It also considers the planned
[`st.grid`](https://github.com/streamlit/streamlit/blob/develop/specs/2026-05-14-grid-layout/product-spec.md)
and [`st.card`](https://github.com/streamlit/streamlit/pull/16613) specs.

> Agent-generated (2026-10-13) against `develop` at
> [`d2b2427cd9`](https://github.com/streamlit/streamlit/commit/d2b2427cd9bd98b5ede6d5b124aac44806df8efc).
> Seven dashboard and probe pages were built with `make debug` and measured in
> Chromium with Playwright bounding boxes (1440px viewport, `layout="wide"`,
> sidebar navigation, 980px content width, plus 390px and 2560px passes).
> Firefox and WebKit were not run. Re-check the code before starting a PR; if a
> row's behavior already landed, mark it Implemented and take the next
> `Not started` row.
>
> Re-checked against `develop` at
> [`06ce4986e0`](https://github.com/streamlit/streamlit/commit/06ce4986e0) on
> 2026-10-26: only B7 had landed
> ([#17613](https://github.com/streamlit/streamlit/pull/17613)). The other
> Wave 0–2 rows were still open, and no open PR claimed one.

## How an agent should use this file

1. Read [Stretch contract](#stretch-contract) and [Playbook](#playbook).
2. Take the first [PR-queue](#pr-queue) row whose **Status** is `Not started`.
   Do not start Wave 3 or later rows until the spec they depend on is approved.
3. Stay under **1,000 changed lines**. If a slice would exceed ~800, split it
   (implementation vs E2E, or one element family).
4. Reproduce the finding first with the snippet in
   [Repro snippets](#repro-snippets), then fix, then add an E2E geometry check.
5. Verify with the commands in [Verification](#verification).
6. Update this file's **Status** column in the wiki: `In progress` with the
   streamlit PR link when you open it; `Implemented` with the PR link when it
   merges. Wiki updates are a separate commit on `streamlit/streamlit.wiki`
   `master`.

**Status** values (keep the row; do not delete it):

- **Not started**: identified, not yet worked on.
- **In progress**: actively being worked on; put the streamlit PR or branch
  link in the Status cell.
- **Implemented**: merged; put the PR link in the Status cell.
- **Won't do**: declined or obsolete; note why in the Status cell.

---

## Overall assessment

For the common dashboard shape (header, filter bar, KPI row, chart rows, table)
the native API is now good. A sales dashboard written straight from the
embedded skill rendered aligned on the first try, and a fixed-height
"single screen" ops monitor filled every card exactly.

The remaining problems fall into three groups:

1. **Per-element holes in the stretch contract.** A few elements still have no
   fallback height, and `height="stretch"` does not pass through
   `@st.fragment`. These are bug fixes with no API change.
2. **Missing `height` on common elements** (alerts, expander, columns, JSON).
   [#12476](https://github.com/streamlit/streamlit/issues/12476) is already
   labeled `papercut`, so these are consistency additions, not new concepts.
3. **Structural layout features** that `st.grid` does not cover: weighted
   widths in flex rows, viewport-height app shells, `max_height`, image
   sizing, page width, and sticky regions. These need product decisions.

With `st.grid`, `st.card`, and groups 1–2 fixed, native layout is strong for
dashboards. Without weighted stretch and a viewport-height mode, "app-like"
layouts (split panes, map-centric apps) will still push people toward CSS.

---

## Stretch contract

All `height="stretch"` docstrings promise: *the height of the content or the
height of the parent container, whichever is larger*. In practice that means:

- With a **definite-height** ancestor (pixel-height container, stretch
  container that fills one, tab panel with a height), the element fills it and
  may shrink to fit its siblings.
- Without one (root, content-height container, content-height row), the
  element uses its **content height** (its default height) and still grows to
  match a taller sibling in a horizontal row.

The frontend helper for the second case is
`hasStretchHeightFallback(useContext(FlexContext))` in
`frontend/lib/src/components/core/Layout/FlexContext.tsx`, used by
`ArrowVegaLiteChart.tsx` and `PlotlyChart.tsx` since #17410. New fallback
fixes should reuse it.

---

## What works (validated)

Measured on `d2b2427cd9`. No action needed; keep these as regression anchors.

| Scenario | Result |
| --- | --- |
| Filter bar: labeled `selectbox`, `multiselect`, `date_input`, `toggle`, `button` in `st.container(horizontal=True, vertical_alignment="bottom")` | Inputs 68px; toggle centered on the field (201–225 vs field 193–233); button bottom-aligned. |
| KPI row: four `st.metric(..., border=True, height="stretch")` in `st.columns(4)`, mixed `delta` / `chart_data` | All four 215px. |
| Chart row: stretch cards with different headers (subheader + caption vs subheader) and stretch charts | Both cards 482px; chart bottoms on the same line. |
| Vega, Plotly, ECharts side by side, all `height="stretch"` | All 450px (match the tallest, Plotly). |
| Three stretch metrics stacked in a column next to a 454px chart card | Split evenly (141px each), flush with the big card. |
| Three-column bento: tall list card, two stacked stretch cards, chart card | 424 / 204+204 / 424. |
| Fixed-height row: `st.container(height=340, horizontal=True)` with stretch cards holding a stretch Vega chart, dataframe, Plotly chart | Each card 340px; each element fills its card (266px). |
| `st.code(height="stretch")` in a 280px card, `st.tabs(height=320)` with stretch chart | Code scrolls inside the card; chart fills the tab panel. |
| Fixed-height horizontal container with a `width=320` side column of two stretch chart cards | Clean bento: 480 / 232+232. |
| Form next to a `height="stretch"` preview card with `st.space("stretch")` | Equal heights; button pinned to the bottom. |
| Stretch next to a taller (400px) sibling, all 17 stretch-capable elements | All match 400px (Plotly and `st.code` stay taller because their content is taller). |
| 390px viewport | Columns stack; stacked stretch metrics fall back to content height; filter bars wrap. |

---

## Findings

### Bugs (no API change needed)

| ID | Finding | Evidence | Why it matters |
| --- | --- | --- | --- |
| **B1** | `height="stretch"` does not pass through `@st.fragment` (regular or parallel). | Two `st.container(border=True, height="stretch")` cards, each created inside a fragment in `st.columns(2)`: 141px vs 307px. Without the fragment both are 307px. Cause: `lib/streamlit/runtime/fragment.py` wraps fragment output in a plain `st.container()` (content height, `flex: 0 1 auto`), so the card fills the wrapper, not the column. The parallel path (`_dispatch_parallel_fragment`, `with st.container():`) does the same. | The embedded skill recommends both parallel fragments for dashboard cards (`dashboards.md`) and `height="stretch"` for equal-height cards (`layouts.md`). Combining them silently breaks alignment. **Workaround (verified):** create the stretch card outside the fragment and call the fragment inside it (both 307px). Content inside the fragment still cannot stretch. |
| **B2** | `st.dataframe` / `st.data_editor` with `height="stretch"` collapse to about three rows when nothing gives them a height. | 152px at the top level inside any container, inside a card in a content-height row, and on mobile. `shouldUseStretchHeight` in `frontend/lib/src/components/widgets/DataFrame/dimensionUtils.ts` only disables stretch when the element sits directly in the root (`isInRoot`), so any wrapper falls through to the stretch path, whose minimum is 3 rows (`useTableSizer.ts`). Next to a taller sibling it works (400px). | A dataframe in a card is one of the most common dashboard elements. In the sales dashboard the "recent orders" card collapsed. Expected fallback: the `"auto"` height (up to ~10 rows), the same idea as #17410. |
| **B3** | `st.map` / `st.pydeck_chart` with `height="stretch"` collapse to 100px when nothing gives them a height. | 100px at the top level; 140px in a card next to another stretch card. `DeckGlJsonChart/styled-components.ts` uses `height: 100%` with `minHeight: 6.25rem` for stretch. | Maps in cards look broken. Expected fallback: 500px (the Python default for both commands). |
| **B4** | `st.skeleton(height="stretch")` renders at 0px when nothing gives it a height. | 0px at the top level. `Skeleton.tsx` sets `height="100%"` whenever the layout config is stretch. | A placeholder that reserves no space defeats its purpose. Expected fallback: `theme.sizes.minElementHeight` (its `height=None` default). |
| **B5** | Altair facet / repeat / concat charts with `height="stretch"` render at 0px with no warning, even when their card stretches to a taller neighbor. | `alt.hconcat(base, base)` with `height="stretch"` in a stretch card next to a single-view stretch chart: card 424px, chart 0px. #17410 documented it as a known limitation ("needs its own design"). An integer `height` does not help: the chart box takes the height, but the composition still draws at its natural size and paints over the next element (vconcat: 250px box, 858px drawn; hconcat 429px; facet 490px; measured 2026-10-27 on `36f8a20390`). Inside a fixed-height container, `height="stretch"` compositions overflow and the container scrolls. In a stretch card there, vconcat draws 858px in a 236px box, and facet and repeat keep growing (about 16,000px and 4,800px after 20s; measured 2026-10-30 for [#17687](https://github.com/streamlit/streamlit/pull/17687)). | Silent empty output is the worst failure mode for agents. Minimum fix: when there is no definite height, render compositions at their natural size (like `height="content"`), which matches the contract and avoids the old feedback-loop growth. Related upstream: [#15001](https://github.com/streamlit/streamlit/issues/15001). |
| **B6** | `st.columns` inside a fixed-height container does not fill it or pass a definite height down. | `st.container(height=480)` containing `st.columns([2, 1])` with stretch cards and stretch charts: 863px of content scrolls inside the 480px box (the charts take their 350px defaults). | The obvious way to build a fixed-region bento with a 2:1 ratio does not work. The only clean alternative is a fixed-height horizontal container with a pixel side width. Fix needs an opt-in (`st.columns(height=...)`), see P2.1. |
| **B7** | `st.columns` docstring Example 3 uses deprecated `use_container_width=True`. | `lib/streamlit/elements/layouts.py:604` (the only remaining public docstring example). | Agents copy docstring examples. **Fixed** in [#17613](https://github.com/streamlit/streamlit/pull/17613). |
| B8 | Minor: a card title next to a segmented control sits 3px lower than a plain title in the neighboring card. | Title row is 32px (segmented control height) with `vertical_alignment="center"`; plain markdown title is 26px at the top. | Low; noticeable only when cards with and without header controls sit side by side. Not queued. |

### Gaps (need API or product decisions)

| ID | Gap | Evidence | Related |
| --- | --- | --- | --- |
| **G1** | No relative widths inside flex rows. | The clean bento (B6 alternative) needs `width=320` on the side column; a 2:1 ratio is only possible with `st.columns`, which cannot take a height. Grid's weighted tracks only cover `wrap=False`. | [#16308](https://github.com/streamlit/streamlit/issues/16308) (Planned), [#11715](https://github.com/streamlit/streamlit/issues/11715) |
| **G2** | Stretch siblings share leftover space in proportion to content width. | Three `width="stretch"` buttons ("OK", "Cancel", "Save and continue editing"): 264 / 286 / 398px. Stretch metrics: 385 / 259 / 304px. | [#12900](https://github.com/streamlit/streamlit/issues/12900) |
| **G3** | No minimum width for flex children; wrapped rows end ragged. | Five stretch text inputs at 900px wrap 3+2 with the last two wider (136 vs 212px). Ten metrics in a horizontal container wrap 8+2; the first line is 81–129px wide per card, the last two are ~480px. | [#12899](https://github.com/streamlit/streamlit/issues/12899); repeated tiles are covered by `st.grid` ([#11101](https://github.com/streamlit/streamlit/issues/11101)) |
| **G4** | Stacked stretch charts next to a tall card overgrow the row. | Two stacked stretch chart cards each claim the 350px default: side stack 864px vs a 420px main chart, so the main card is half empty. Works only with pixel side-chart heights or a fixed-height horizontal container. | Per contract this is correct; it is a modeling gap. `st.grid` with pixel `row_height` + `row_span` covers it. |
| **G5** | No viewport-height mode. | Root-level `height="stretch"` behaves like `"content"` (documented in the grid spec risks). Map-centric or split-pane apps cannot fill the screen. | [#9201](https://github.com/streamlit/streamlit/issues/9201), [#2580](https://github.com/streamlit/streamlit/issues/2580); grid spec follow-up 9 |
| **G6** | No bounded content height ("grow up to N, then scroll"). | `st.container(height=300)` with two lines renders a mostly empty 300px box. | [#9533](https://github.com/streamlit/streamlit/issues/9533) |
| **G7** | Missing `height` on common elements. | Alerts in `st.columns(3)` with different text lengths: 84 / 132 / 84px, no way to equalize. Expanders side by side: 99 vs 182px. `st.json` cannot be capped (unlike `st.code`). Full list in [Parameter audit](#parameter-audit). | [#12476](https://github.com/streamlit/streamlit/issues/12476) (`papercut`), #10023 (columns), #10239 (popover) |
| **G8** | `st.image` has no height or fit mode. | Gallery cards with mixed aspect ratios stay ragged even at equal card heights (titles start at different offsets). A 400×600 image in a 260px card overflows and the card scrolls (705/258). | `st.card` image ([#16613](https://github.com/streamlit/streamlit/pull/16613)) only covers decorative card images. |
| **G9** | `layout="wide"` has no maximum width. | At 2560px the content is 2100px wide; four KPI cards are >500px each. | [#5466](https://github.com/streamlit/streamlit/issues/5466); left/right fast follow in the [page content padding spec](https://github.com/streamlit/streamlit/blob/develop/specs/2026-09-17-page-content-padding/product-spec.md) |
| **G10** | No sticky regions besides `st.bottom`. | No pinned sidebar footer, no sticky filter bar. | [#16373](https://github.com/streamlit/streamlit/issues/16373) (Planned), [#9545](https://github.com/streamlit/streamlit/issues/9545); grid spec follow-up 3 |
| **G11** | Default chart heights differ by library. | Vega / ECharts 350px vs Plotly 450px. Mixed-library rows misalign unless the author sets a height; Plotly also renders a large empty top margin by default. | Changing defaults is a visible change; documentation is the cheap fix (S4). |
| G12 | Mobile overscroll / pull-to-refresh. | Not a layout API gap. | [#12556](https://github.com/streamlit/streamlit/issues/12556) (config); out of scope here. |

### Embedded-skill gaps

`lib/streamlit/.agents/skills/developing-with-streamlit/` (`SKILL.md`,
`references/layouts.md`, `references/dashboards.md`).

| ID | Gap | Proposed guidance |
| --- | --- | --- |
| **S1** | `dashboards.md` "KPI rows" recommends horizontal containers without a cap. With ~6+ metrics the wall wraps raggedly (G3). | Horizontal metric rows only for up to ~5 metrics; for more, chunk with `st.columns` (until `st.grid` ships). |
| **S2** | Fragments break stretch (B1), but the parallel-fragment example builds the card inside the fragment. | Create the bordered card outside the fragment and call the fragment inside it. Keep this even after B1 is fixed; it is valid either way. |
| **S3** | Stretch silently stops at any content-height wrapper (for example a plain keyed `st.container()`). | Every container between a stretch element and the row must itself be `height="stretch"`. |
| **S4** | Mixed chart libraries have different default heights (G11). | Pass the same integer `height`, or `height="stretch"`, when mixing chart libraries in a row. |
| **S5** | No bento recipe. | Stacked metrics or text cards next to a tall card: `height="stretch"` on each. Stacked charts: pixel heights, or a fixed-height horizontal container with stretch children. |
| **S6** | No fixed-region recipe. | `st.container(height=N, horizontal=True)` with stretch cards and stretch elements; `st.columns` does not pass a fixed height down (until P2.1). |
| **S7** | Composition charts with stretch render empty (B5). | Keep the default height and size the views in Altair (`.properties(height=...)`); the card can still stretch. An integer `height` does not work either (see B5). Drop the stretch caveat once P0.4 lands. |
| **S8** | Gallery images with mixed aspect ratios (G8). | Crop images to one aspect ratio before `st.image` in card grids. |
| **S9** | Will be stale once `st.grid` / `st.card` ship. | Replace chunked-columns guidance, the KPI-wall advice, and the `st.container` docstring "Example 3: Grid layout with columns and containers". |

---

## Prioritization and impact

Ranking weighs **impact** (how often apps and agents hit it, how visible the
damage is), **effort** (LOC and risk), and whether a **product decision** is
needed. Bug fixes and skill guidance that agents hit on most dashboards come
first; new sizing concepts come after their specs.

| Rank | Item | Impact | Effort | Product decision | Queue |
| ---: | --- | --- | --- | --- | --- |
| 1 | B2 dataframe / data editor stretch fallback | High | Low | None | P0.1 |
| 2 | S1–S8 embedded-skill layout guidance (B7 fixed in #17613) | High (agents) | Low | None | P0.2 |
| 3 | B1 stretch through fragments | High | Medium | None (behavior note) | P1.1 |
| 4 | B3 + B4 map / pydeck / skeleton fallbacks | Medium | Low | None | P0.3 |
| 5 | B5 composition charts render empty | Medium | Low–medium | None | P0.4 |
| 6 | G7 `st.columns(height=...)` (fixes B6) | Medium–high | Medium | Small (papercut) | P2.1 |
| 7 | G7 alerts `height` | Medium | Low | Small (papercut) | P2.2 |
| 8 | G1 + G2 + G3 flex sizing (weighted stretch, equal width, min width) | High (advanced layouts) | Medium–high | Spec | P3.1–P3.3 |
| 9 | `st.grid` (G3, G4) | High | High | Decided (spec) | P5.1 |
| 10 | G7 expander `height` | Medium | Low–medium | Small (papercut) | P2.3 |
| 11 | G6 `max_height` | Medium | Low–medium | Small spec | P3.4 |
| 12 | G5 viewport-height mode | High (app-like) | High | Spec | P4.2 |
| 13 | G8 `st.image` height / fit | Medium | Medium | Small spec | P3.5 |
| 14 | G9 page max width | Medium | Medium | Spec (padding fast follow) | P4.1 |
| 15 | G10 sidebar bottom / sticky top | Medium | Medium | Small spec | P4.3 |
| 16 | G7 `st.json` height, `st.pdf` width, `st.popover` height | Low | Low | Small (consistency) | P2.4–P2.6 |
| 17 | G11 default chart height alignment | Low–medium | Low | Product (visible change) | P3.6 |
| 18 | B8 header title offset | Low | Low | None | not queued |

---

## Parameter audit

Every public `st.*` command with `width` / `height`, filtered to the gaps that
matter for layout. Elements not listed already have both, or sizing does not
apply.

| Command | Missing | Notes |
| --- | --- | --- |
| `st.info` / `st.success` / `st.warning` / `st.error` | `height` | Callouts in a row cannot be equalized (G7). #12476. |
| `st.expander` | `height` | Follow `st.tabs` (scrolling panel). #12476. |
| `st.columns` | `height` | Needed for fixed-region bentos (B6). #12476, #10023. |
| `st.json` | `height` | `st.code` has `"content"` / `"stretch"` / int. |
| `st.popover` | `height` | #10239. |
| `st.image` | `height` (+ fit) | G8. |
| `st.pyplot`, `st.mermaid_chart` | `height` | Low priority. |
| `st.markdown`, `st.html`, `st.status`, `st.chat_message` | `height` | Wrap in a container; low priority. |
| `st.pdf` | `width` | Only media element without one. |
| `st.dataframe`, `st.data_editor`, `st.map`, `st.pydeck_chart`, `st.skeleton` | stretch fallback | Bugs B2–B4, not missing parameters. |

---

## Repro snippets

Run with `make debug <file>` and measure heights with Playwright
`getBoundingClientRect()` on keyed containers (`.st-key-<key>`).

```python
# B1: stretch through fragments (expected: both cards equal height)
import streamlit as st


@st.fragment
def card(title: str, key: str, n: int) -> None:
    with st.container(border=True, height="stretch", key=key):
        st.markdown(f"**{title}**")
        for i in range(n):
            st.write(f"Line {i}")


c1, c2 = st.columns(2)
with c1:
    card("A", "a", 2)  # 141px today
with c2:
    card("B", "b", 6)  # 307px
```

```python
# B2 / B3 / B4: stretch fallbacks (expected: auto rows / 500px / default height)
import numpy as np
import pandas as pd
import streamlit as st

df = pd.DataFrame(np.random.randn(40, 4), columns=list("abcd"))
pts = pd.DataFrame({"lat": 37.76 + np.random.randn(60) / 50, "lon": -122.4 + np.random.randn(60) / 50})

with st.container():
    st.dataframe(df, height="stretch")  # 152px today
with st.container():
    st.map(pts, height="stretch")  # 100px today
with st.container():
    st.skeleton(height="stretch")  # 0px today

left, right = st.columns(2)  # both stretch, no taller sibling
with left.container(border=True, height="stretch"):
    st.dataframe(df, height="stretch")
with right.container(border=True, height="stretch"):
    st.map(pts, height="stretch")
```

```python
# B5: composition chart with stretch (expected: drawn at natural size)
import altair as alt
import pandas as pd
import streamlit as st

df = pd.DataFrame({"x": range(30), "y": range(30)})
base = alt.Chart(df).mark_line().encode(x="x:Q", y="y:Q")
c1, c2 = st.columns(2)
with c1.container(border=True, height="stretch"):
    st.altair_chart(alt.hconcat(base, base), height="stretch")  # 0px today
with c2.container(border=True, height="stretch"):
    st.altair_chart(base, height="stretch")  # 350px
```

```python
# B6: st.columns inside a fixed-height container (expected: fills 480px)
import numpy as np
import streamlit as st

with st.container(height=480, border=False):
    big, side = st.columns([2, 1])
    with big.container(border=True, height="stretch"):
        st.line_chart(np.random.randn(60), height="stretch")
    with side:
        with st.container(border=True, height="stretch"):
            st.bar_chart(np.random.randn(20), height="stretch")
        with st.container(border=True, height="stretch"):
            st.line_chart(np.random.randn(20), height="stretch")
```

---

## PR queue

Each row is one PR (or one slice). Target **< 1,000 changed lines**. Size
reference: adding `height` to `st.tabs`
([#15847](https://github.com/streamlit/streamlit/pull/15847)) was ~240 changed
lines including E2E.

Playbook for every row: repro → fix → unit test → E2E geometry check in
`e2e_playwright/st_layouts_container_alignment_test.py` (or the element's own
E2E file) → `make check`.

### Wave 0: bug fixes and guidance, no product decisions (do first)

No new parameters. Behavior moves toward the documented contract.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P0.1** | Stretch dataframe and data editor fall back to auto height (B2) | < 300 | In `useTableSizer.ts`, when `height="stretch"` and `hasStretchHeightFallback(useContext(FlexContext))` is true, use the `"auto"` initial height (up to ~10 rows) as the element's minimum instead of the 3-row stretch minimum, and keep growing to taller siblings. Replace the `isInRoot` special case in `dimensionUtils.ts` with the FlexContext check. Inside a definite-height container keep today's shrink-to-fit. Unit tests in `useTableSizer` / `dimensionUtils` tests; E2E: top-level stretch dataframe, two stretch cards (dataframe + chart), fixed-height card. | Implemented ([#17662](https://github.com/streamlit/streamlit/pull/17662)) |
| **P0.2** | Embedded-skill layout guidance | < 250 | Add S1–S8 to `references/layouts.md` and `references/dashboards.md` (KPI-row cap, fragment card pattern, stretch propagation, mixed chart heights, bento and fixed-region recipes, composition charts, image aspect ratios). Update the parallel-fragment example in `dashboards.md` to create the card outside the fragment. Word S2 to match "Fragments with discontiguous layout" in `layouts.md` ([#17576](https://github.com/streamlit/streamlit/pull/17576)): the fragment is called inside the card, so it still writes only to its own body. Confirm the pattern with a `parallel=True` fragment before documenting it. Follow `lib/streamlit/.agents/skills/AGENTS.md` (concise, no version stamps). Drop S7 if P0.4 merged first. The `st.columns` docstring fix (B7) landed in [#17613](https://github.com/streamlit/streamlit/pull/17613). | Implemented ([#17687](https://github.com/streamlit/streamlit/pull/17687)) |
| **P0.3** | Stretch map, pydeck, and skeleton fallbacks (B3, B4) | < 250 | `DeckGlJsonChart`: when stretch and `hasStretchHeightFallback`, use 500px (the Python default) as the minimum instead of `6.25rem`. `Skeleton.tsx`: when stretch and no definite height, use `theme.sizes.minElementHeight` instead of `100%`. Unit tests for both; one E2E scenario each (top level and two stretch cards). | Implemented ([#18574](https://github.com/streamlit/streamlit/pull/18574)) |
| **P0.4** | Composition charts with stretch render at natural size (B5) | < 300 | In `ArrowVegaLiteChart.tsx`, for facet / repeat / concat specs with `height="stretch"` and `hasStretchHeightFallback`, do not pass a container-driven height; render like `height="content"`. Keep the definite-height path from #17410. Update the `st.altair_chart` / `st.vega_lite_chart` height docstrings that say compositions "stay empty". E2E: hconcat in a stretch card next to a single-view chart is drawn (canvas/SVG present, height > 0). Also stop the facet / repeat growth loop in a stretch card inside a fixed-height container (see B5). If P0.2 merged, update the composition bullet under "Charts side by side" in `layouts.md`. | Not started |

### Wave 1: bug fixes with layout-behavior risk (no new API)

Write a short design note in the PR body; flex changes need Chromium, Firefox,
and WebKit runs.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P1.1** | `height="stretch"` passes through fragment wrappers (B1) | < 450 | The frontend can identify a fragment's wrapper as the block whose `fragmentId` differs from its parent's (both regular and parallel fragments). Options: (a) in vertical parents, render the wrapper layout-transparent (children laid out by the parent, like `deltaBlock.transparent` in `Block.tsx`); (b) give the wrapper stretch-block sizing when it is the only child of a stretch region. Prefer the option that leaves fragments in horizontal containers unchanged (one flex item today). Do not change `fragment.py` block protos unless the frontend cannot tell wrappers apart. E2E: regular and parallel fragment cards in columns equal height; a fragment rerun keeps the alignment; fragment in a horizontal container unchanged. If P0.2 merged, drop the "stretch card created inside a fragment does not stretch" sentences in `layouts.md` and `dashboards.md` (keep the card-outside pattern). | Not started |

### Wave 2: papercut `height` / `width` additions (small product sign-off)

[#12476](https://github.com/streamlit/streamlit/issues/12476) is labeled
`papercut`. Follow the `st.tabs` height PR
([#15847](https://github.com/streamlit/streamlit/pull/15847)): Python param +
`get_height_config`, frontend sizing, unit tests, typing test, E2E. Values:
`"content"` (default, no visible change), `"stretch"`, or an int that scrolls.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P2.1** | `st.columns(height=...)` (B6) | < 400 | `height: Height = "content"`. `"stretch"` makes the column row fill a definite-height parent and passes `hasDefiniteHeight` to the columns, so stretch cards and charts inside shrink to fit. An int fixes the row height; each column scrolls. Repro B6 must fill 480px with `st.columns([2, 1], height="stretch")`. Typing test in `lib/tests/streamlit/typing/`. Related #10023. | Not started |
| **P2.2** | `height` on alerts | < 300 | `st.info` / `st.success` / `st.warning` / `st.error` (and `st.exception` if trivial). `"stretch"` lets callouts in a row share the tallest height; an int scrolls the body. `lib/streamlit/elements/alert.py`, `frontend/lib/src/components/elements/AlertElement/`. | Not started |
| **P2.3** | `st.expander(height=...)` | < 300 | Int scrolls the expanded content; `"stretch"` fills a definite-height parent when expanded. Collapsed state ignores height. Copy the tabs panel sizing in `Block.tsx`. | Not started |
| **P2.4** | `st.json(height=...)` | < 200 | Mirror `st.code`: `"content"` / `"stretch"` / int. `lib/streamlit/elements/json.py`, `frontend/lib/src/components/elements/Json/`. | Not started |
| **P2.5** | `st.pdf(width=...)` | < 150 | `WidthWithoutContent = "stretch"`, matching other media. | Not started |
| **P2.6** | `st.popover` content height | < 250 | Int max height with scrolling for long popover content (#10239). Confirm the parameter belongs on the trigger call; if not obvious, move to Wave 3. | Not started |

### Wave 3: new sizing modes (spec first)

Do not implement before the spec PR is approved. Each implementation PR
< 1k LOC.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P3.1** | Spec: flex sizing (weighted stretch, equal width, min width) | spec | One product spec covering G1–G3 because they interact: weighted stretch ([#16308](https://github.com/streamlit/streamlit/issues/16308) options: `"stretch:2"`, `("stretch", 2)`, `scale=`), whether equal-width distribution becomes default or opt-in ([#12900](https://github.com/streamlit/streamlit/issues/12900)), and `min_width` ([#12899](https://github.com/streamlit/streamlit/issues/12899)). Must align with grid weighted tracks (grid spec follow-up 1) and `st.columns` spec semantics. | Not started |
| **P3.2** | Implement weighted stretch width | < 700 | Per P3.1. Python type alias + validation, `WidthConfig` proto field, flex-grow in `useLayoutStyles`. Bento repro: big card 2:1 next to a stacked column in a fixed-height horizontal container without pixel widths. | Not started |
| **P3.3** | Implement min width / equal-width per spec | < 600 | Per P3.1. Wrap threshold and equal distribution for stretch children in horizontal containers. | Not started |
| **P3.4** | Bounded content height (`max_height`) | < 400 | Decide API ([#9533](https://github.com/streamlit/streamlit/issues/9533)): `max_height=` on `st.container` vs a height mode. Content height until the bound, then scroll. Consider `st.code` / `st.dataframe` parity. | Not started |
| **P3.5** | `st.image` height and fit | < 500 | Decide API (height int + `fit="cover" / "contain"` or an aspect ratio). Coordinate with the `st.card` image spec (#16613). Telemetry (2026-12-16): `st.image(height=...)` is the most common unsupported `height` call. `TypeError:height` hits 0.00381% of 1.68 apps, 38% of its command rows are `image` (0.0021% across versions), and `st.pyplot(height=...)` adds 0.00014%. See the [post-1.68 exception snapshot](2026-08-08-optimizing-exception-handling.md#post-168-production-snapshot-2026-12-16). | Not started |
| **P3.6** | Default chart heights across libraries | decision | Vega / ECharts 350px vs Plotly 450px (G11). Decide: align defaults (visible change, snapshot churn) or keep and document (S4). Likely **Won't do** beyond docs. | Not started |

### Wave 4: page and app-shell layout (spec)

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P4.1** | Page max width | spec + < 400 | Pair with the left/right fast follow of the page content padding spec. `layout="wide"` is uncapped (2100px content at 2560px). [#5466](https://github.com/streamlit/streamlit/issues/5466). | Not started |
| **P4.2** | Viewport-height mode | spec + split | Root-level `height="stretch"` (or a page-config option) that fills the viewport so split panes and map-centric apps work. [#9201](https://github.com/streamlit/streamlit/issues/9201), [#2580](https://github.com/streamlit/streamlit/issues/2580); grid spec follow-up 9. Must define mobile behavior and `st.bottom` interaction. | Not started |
| **P4.3** | Sticky regions | spec + < 600 | `st.sidebar.bottom` ([#16373](https://github.com/streamlit/streamlit/issues/16373), Planned) first, then a sticky top region ([#9545](https://github.com/streamlit/streamlit/issues/9545)). | Not started |

### Wave 5: grid and card (specced separately)

Listed for ordering and for the skill updates that depend on them.

| ID | PR | Est. LOC | What to do | Status |
| --- | --- | ---: | --- | --- |
| **P5.1** | `st.grid` | split | Implement per the [grid spec](https://github.com/streamlit/streamlit/blob/develop/specs/2026-05-14-grid-layout/product-spec.md) in < 1k slices (proto + Python + typing; frontend tracks and resize observer; `cell()` spans; E2E). Covers G3 (repeated tiles) and G4 with pixel `row_height`. | Implemented ([#17800](https://github.com/streamlit/streamlit/pull/17800); supersedes [#15185](https://github.com/streamlit/streamlit/pull/15185)) |
| **P5.2** | `st.card` | split | Per [#16613](https://github.com/streamlit/streamlit/pull/16613). | Implemented ([#18124](https://github.com/streamlit/streamlit/pull/18124); spec [#18074](https://github.com/streamlit/streamlit/pull/18074), supersedes [#16613](https://github.com/streamlit/streamlit/pull/16613)) |
| **P5.3** | Skill and docstring refresh after grid / card | < 250 | S9: add `st.card` patterns and replace the `st.container` docstring grid example. The KPI-wall and bento guidance already moved to `st.grid` in P0.2 ([#17687](https://github.com/streamlit/streamlit/pull/17687)), along with stretch skeletons for loading bento cells (after [#17920](https://github.com/streamlit/streamlit/pull/17920)). | Not started |

---

## Playbook

1. **One concern per PR**: one element family, one fallback, or one parameter.
2. **Repro first** with the snippet above in `work-tmp/`, measured with
   Playwright bounding boxes. Record before/after heights in the PR body.
3. **Respect the [stretch contract](#stretch-contract).** Fallbacks go through
   `hasStretchHeightFallback`; inside a definite-height container, elements
   keep shrinking to fit.
4. **E2E geometry over snapshots.** Prefer key-based locators and height
   assertions with `wait_until` in `st_layouts_container_alignment_test.py`.
   Add snapshots only when the visual result is the point.
5. **Cross-browser for flex changes.** Firefox and WebKit treat
   `min-height: min-content` differently (see #17424); run all three.
6. **Call out visible changes** for existing apps in the PR description (for
   example, "a stretch dataframe in a card now shows ~10 rows instead of 3").
7. **Docstrings and skill move with behavior.** Update the `height` docstring
   when a fallback changes; update the embedded skill when user guidance
   changes.
8. **New parameters follow `st.tabs` height** (#15847): Python param, typing
   test, unit tests, frontend sizing, E2E.
9. **Hard cap 1,000 changed lines.** Split implementation from E2E if needed.
10. **Wave order:** 0 → 1 → 2. Waves 3–5 wait for their specs.

### Suggested PR title pattern

```text
[fix] Stretch <element> falls back to its default height
[fix] height="stretch" passes through fragments
[feature] Add `height` parameter to st.<command>
[docs] Layout guidance for <topic> in the embedded skill
```

---

## Verification

From the repo root:

```bash
# Reproduce and inspect
make debug work-tmp/layout_repro.py

# Targeted frontend tests (from frontend/)
yarn test lib/src/components/widgets/DataFrame/hooks/useTableSizer.test.ts
yarn test lib/src/components/core/Layout/FlexContext.test.tsx

# Python tests and typing for new parameters
uv run pytest lib/tests/streamlit/elements/layouts_test.py
make python-types

# Layout E2E (all browsers in CI; run locally for the touched files)
make run-e2e-test st_layouts_container_alignment_test.py

# Everything on changed files
make check
```

---

## Related issues and specs

| Link | Relationship |
| --- | --- |
| [#12476](https://github.com/streamlit/streamlit/issues/12476) | `height` on columns, expander, alerts (`papercut`). Wave 2. |
| [#16308](https://github.com/streamlit/streamlit/issues/16308), [#11715](https://github.com/streamlit/streamlit/issues/11715) | Weighted / relative stretch. P3.1–P3.2. |
| [#12900](https://github.com/streamlit/streamlit/issues/12900) | Equal width for stretch siblings. P3.1, P3.3. |
| [#12899](https://github.com/streamlit/streamlit/issues/12899) | `min_width` in flex containers. P3.1, P3.3. |
| [#9533](https://github.com/streamlit/streamlit/issues/9533) | `max_height`. P3.4. |
| [#9201](https://github.com/streamlit/streamlit/issues/9201), [#2580](https://github.com/streamlit/streamlit/issues/2580) | Full-screen / pinned app shells. P4.2. |
| [#5466](https://github.com/streamlit/streamlit/issues/5466) | Customizable page width. P4.1. |
| [#16373](https://github.com/streamlit/streamlit/issues/16373), [#9545](https://github.com/streamlit/streamlit/issues/9545) | Sidebar bottom, sticky containers. P4.3. |
| [#15001](https://github.com/streamlit/streamlit/issues/15001) | Vega composed-view width (upstream). Related to B5; not fixed by P0.4. |
| [#12556](https://github.com/streamlit/streamlit/issues/12556) | Mobile overscroll. Config, out of scope. |
| [#11101](https://github.com/streamlit/streamlit/issues/11101) / grid spec | `st.grid`. P5.1. |
| [#16613](https://github.com/streamlit/streamlit/pull/16613) | `st.card` spec. P5.2. |
| [#10023](https://github.com/streamlit/streamlit/issues/10023), #10239 | Columns height, popover height. P2.1, P2.6. |
