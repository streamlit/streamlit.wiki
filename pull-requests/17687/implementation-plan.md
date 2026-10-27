# Layout queue P0.2: embedded-skill layout guidance

- **Queue ID:** P0.2 (Wave 0)
- **Findings:** S1–S8 (B7 docstring fix already landed in #17613)
- **Est. LOC:** < 250
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-10-13-layouting-optimization

## Live-code check (`origin/develop` at 36f8a20390)

- `references/dashboards.md` "KPI rows" recommends horizontal containers with no cap (S1 open).
- `references/dashboards.md` parallel-fragment example builds the bordered card inside the fragment (S2 open).
- `references/layouts.md` has no guidance on stretch propagation (S3), mixed chart heights (S4), bento (S5), fixed regions (S6), composition charts (S7), or gallery images (S8).
- No open PR implements P0.2. P0.4 is `Not started`, so S7 stays in. P2.1 is `Not started`, so S6 keeps the "`st.columns` does not pass a fixed height down" note.

## Verification of every recipe before documenting it

`repro_app.py`, measured with Playwright bounding boxes (`repro_measure.py`, plus `repro_composition_overflow.py` for the S7 overlap check) in Chromium, `layout="wide"` with a sidebar (980px content at a 1440px viewport), plus 1280, 1100, and 390px passes.

| Recipe | Measurement | Result |
| --- | --- | --- |
| S2 card built inside a `parallel=True` fragment | 141 / 307px | Does not stretch (B1). |
| S2 card built outside, `parallel=True` fragment called inside | 383 / 383px; same after a fragment rerun | Works, no exception. |
| S2 same with a regular fragment | 383 / 383px; same after a fragment rerun | Works. |
| S3 stretch card in a plain `st.container()` wrapper | 58 vs 266px sibling | Stops stretching. |
| S3 stretch card in a `height="stretch"` wrapper | 266 / 266px | Works. |
| S4 defaults | Vega 350, ECharts 350, Plotly 450px | Misaligned. |
| S4 `height=300` on each | 300 / 300 / 300px | Aligned. |
| S4 `height="stretch"` on each chart and card | 450 / 450 / 450px | Aligned. |
| S5 three stretch metrics next to a 454px chart card | 141 × 3 + gaps = 454px | Flush. |
| S5 two stacked stretch chart cards next to a 454px card | 382 + 382 + gap = 780px | Overgrows (G4). |
| S6 `st.container(height=480, horizontal=True)`, stretch card + `width=320` side column of two stretch cards (bar chart, dataframe) | 480 / 232 + 232 | Fills exactly. |
| S6 contrast: `st.columns([2, 1])` in `st.container(height=480)` | 780px of content in a 480px box | Scrolls (B6). |
| S7 hconcat / vconcat / facet with `height="stretch"` in a stretch card | 0px | Empty (B5). |
| S7 default `height="content"` | Natural size, no overlap | Works. |
| S7 integer `height=250` | Box 250px, drawn 429 / 858 / 490px, paints over the next element | **Does not work.** The wiki's "use an integer height" guidance would cause overlap. |
| S7 views sized in Altair (`.properties(height=...)`) with the default height | 229 / 398 / 290px, no overlap | Works. |
| S1 5 / 6 / 8 metrics in a horizontal container, 980px | One row; 8 metrics are 79–132px wide | Cramped. |
| S1 same at 820px | 8 wrap 6 + 2 (103–143px vs 385–419px) | Ragged. |
| S1 same at 640px | 6 wrap 5 + 1 (last card 640px); 8 wrap 5 + 3 | Ragged. |
| S1 chunked `st.columns(4)` rows | 148 / 193 / 233px each at 640 / 820 / 980px | Even. |
| S8 mixed aspect ratios in stretch cards | Images 213 / 426 / 142px, titles at different offsets | Ragged. |
| S8 `PIL.ImageOps.fit(img, (400, 300))` | Images 213 / 213 / 213px | Even. |

## Change

Docs only, in `lib/streamlit/.agents/skills/developing-with-streamlit/`:

- `references/layouts.md`
  - "Equal-height cards": add S3 (stretch through wrappers), S2 (card outside the fragment), S8 (crop images).
  - New "Charts side by side" bullets: S4 (same integer height or stretch), S7 (keep compositions at the default height and size views in Altair; the card can still stretch).
  - New section "Bento layouts and fixed-height regions": S5 and S6 with one example each.
- `references/dashboards.md`
  - "KPI rows": cap horizontal rows at about five metrics, chunk larger sets into `st.columns` rows (S1).
  - Parallel fragments: create the card and title in the main script, call the fragment inside it (S2); fix "not inside a card" wording.
- `SKILL.md`: routing entry for layouts mentions bento and fixed-height regions.

Neighbor to copy: the "Aligning elements side by side" section added in #17392 (bullets + one code block).

## Deviation from the wiki row

S7 in the wiki says "Use an integer `height`". Measured, that overlaps the next element, so the skill recommends the default height and Altair view sizing instead. Update the wiki S7 and B5 text with the evidence.

## Must not include

- No code, docstring, or template changes (B7 already landed).
- No P0.4 / P1.1 / P2.x behavior, no `st.grid` / `st.card` guidance (P5.3), no B8.

## Visible changes for existing apps

None. Agents using the bundled skill get new recipes.

## Verification

- `wc -l` on both references (stay under 500 lines).
- Every `references/*.md` link resolves.
- Every code block parses (`ast.parse`) and the recipes run in the repro app.
- `make check` (docs-only: Markdown formatting via pre-commit if any).
- No E2E or QA agent (docs only).
