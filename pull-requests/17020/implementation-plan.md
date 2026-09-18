# Implementation plan: Graphviz record-node spacing (#7397)

## Summary of requirements

`st.graphviz_chart` record/HTML labels show extra right padding that grows with
label length. Expected: padding matches the left side (Graphviz's own layout).

Root cause: WASM Graphviz sizes nodes using Times-Roman ~14pt metrics, then
`StyledGraphVizChart` restyles every descendant to Source Sans at
`calc(twoSm * 0.8)` (~0.6rem). Smaller CSS text sits in boxes laid out for a
larger font. The same override also ignores user `fontname`/`fontsize` in DOT.

## Existing patterns

- Chart lives in `frontend/lib/src/components/elements/GraphVizChart/`
- Backend (`lib/streamlit/elements/graphviz_chart.py`) passes DOT through unchanged
- E2E coverage in `e2e_playwright/st_graphviz_chart.py` + `_test.py` (snapshots,
  engines, width/height, link sanitization). No record-shape case today.
- Maintainers already identified the CSS as the cause (issue comments).

## Files to modify

- `frontend/lib/src/components/elements/GraphVizChart/styled-components.ts`
  Remove post-layout `fontFamily` / `fontSize` overrides; keep SVG sizing.
- `frontend/lib/src/components/elements/GraphVizChart/GraphVizChart.test.tsx`
  Guard against reintroducing descendant font overrides.
- `e2e_playwright/st_graphviz_chart.py` / `st_graphviz_chart_test.py`
  Add the reporter's record-shape graph and a snapshot.

No proto or Python API changes.

## Implementation steps

1. Stop applying theme fonts to Graphviz SVG descendants after layout.
2. Document why: Graphviz has already measured labels; CSS restyle cannot
   resize nodes, and WASM only has metrics for a few PostScript fonts.
3. Add a unit test that a Graphviz `<text font-family="Times-Roman">` node
   is not restyled to Source Sans.
4. Add an E2E snapshot of `shape=record` labels (issue repro).
5. Update the existing `svg > g > title` count.

## Key decisions

- **Do not inject a themed TTF into Graphviz WASM.** That is the only way to
  keep Source Sans *and* correct spacing, and it is out of scope (complexity,
  font licensing, `@hpcc-js/wasm` font loading).
- **Do not keep a smaller CSS font-size.** Any post-layout font change recreates
  the bug. Native Graphviz fonts (Times-Roman 14pt unless the DOT says
  otherwise) will look larger than today's crushed CSS text; that is correct
  and restores user `fontname`/`fontsize`.
- Existing SVG `width`/`height` in pt should stay the same (layout is unchanged).
  Visual snapshots of text-inside-nodes will change.

## Test strategy

- Unit: descendant font override is absent.
- E2E: snapshot of record-shape labels; existing graphviz snapshots/dimensions.
- Manual: `make debug` with the issue repro; confirm left/right padding is even
  and a DOT `fontname=Courier` is honored.
