# Layout queue P0.1: stretch dataframe and data editor fall back to auto height

- Queue ID: **P0.1** (Wave 0), finding **B2**, Est. LOC < 300
- Wiki: https://github.com/streamlit/streamlit/wiki/2026-10-13-layouting-optimization
- Base: `origin/develop` at `06ce4986e0`

## Before (Chromium, `layout="wide"`, `work-tmp/layout-P0.1-repro.py`)

40-row dataframe unless noted. Heights are the keyed container / the
`stDataFrame` element.

| Scenario | 1440px | 390px | Expected after |
| --- | --- | --- | --- |
| Root `st.dataframe(height="stretch")` | 400 | 400 | 400 (unchanged) |
| Stretch dataframe in a plain `st.container()` | 152 / 144 | 152 / 144 | ~408 / 400 |
| 2-row stretch dataframe in a plain container | 115 / 107 | same | 115 / 107 (unchanged) |
| Stretch `data_editor(num_rows="dynamic")` in a plain container | 152 / 144 | same | ~408 / 400 |
| Stretch card with dataframe next to a stretch card with a stretch line chart | 382 / 350 (chart's 350px default drives the row) | 184 / 152 (stacked) | ~432 / 400 both cards; 432 / 400 on mobile |
| Stretch card with dataframe next to a 600px chart card | 632 / 600 | 184 / 152 | 632 / 600 (unchanged, keeps growing); ~432 / 400 on mobile |
| `st.container(height=300)` with title + stretch dataframe | 300 / 226 | same | unchanged (shrink-to-fit) |
| `st.container(height=340, horizontal=True)` with stretch dataframe card + stretch chart card | 308 / 276 | same | unchanged |

Matches the wiki (152px in any wrapper, collapsed card on mobile).

## Root cause (verified on `origin/develop`)

- `dimensionUtils.ts` `shouldUseStretchHeight(heightConfig, isInRoot)` turns
  stretch off only when the dataframe is a direct child of the root. Any
  wrapper (plain container, content-height card, column) takes the stretch
  path.
- `useTableSizer.ts` stretch path: `resizableSize.height = "100%"` and a
  3-row minimum. With a content-height parent, `100%` resolves to `auto`, so
  the grid collapses to the 3-row minimum (142px grid + borders).
- Next to a taller sibling in a row, the column is stretched by the row and
  the percentage height resolves, so the dataframe fills it (600px).

## Change

Follow #17410 (`hasStretchHeightFallback(useContext(FlexContext))` in
`ArrowVegaLiteChart.tsx` / `PlotlyChart.tsx`).

1. `DataFrame.tsx`: compute `hasStretchHeightFallback(flexContext)` and pass
   it to `useTableSizer` instead of `isInRoot` (`isInRoot` stays for
   `disableResize`).
2. `useTableSizer.ts`: replace the `isInRoot` parameter with
   `hasFallbackHeight`. When stretch and the fallback applies (and not in
   fullscreen, which has a definite height), the minimum height becomes the
   `"auto"` initial height (`min(table height, defaultTableHeight)`, ~10 rows)
   instead of the 3-row minimum. Keep `height: "100%"` so the table still grows
   to a taller sibling.
3. `dimensionUtils.ts`: drop the `isInRoot` argument from
   `shouldUseStretchHeight` (the root now goes through the FlexContext
   fallback like every other content-height parent).

Root behavior: a root stretch dataframe renders at the same 400px as today
(auto height), now through the stretch path.

## Must not change

- Inside a definite-height parent (pixel container, stretch container that
  fills one, tab panel with height): the 3-row minimum and shrink-to-fit stay.
- Next to a taller sibling in a horizontal row: keeps growing.
- `"content"`, `"auto"`, and pixel heights: untouched.
- Width logic and `disableResize` (still uses `isInRoot`).

## Visible changes for existing apps

- A stretch dataframe or data editor inside any content-height wrapper
  (plain `st.container`, card in `st.columns`, form, expander) now shows its
  default height (up to ~10 rows, 400px) instead of collapsing to ~3 rows.
- Rows with such a card next to a shorter stretch sibling grow to the
  dataframe's default height, and the sibling stretches to match.
- Without a definite-height parent, users can drag the table taller, but not
  shorter than its default height (it was 3 rows in wrappers, 1 row in the
  root).

## Files

- `frontend/lib/src/components/widgets/DataFrame/DataFrame.tsx`
- `frontend/lib/src/components/widgets/DataFrame/hooks/useTableSizer.ts` + test
- `frontend/lib/src/components/widgets/DataFrame/dimensionUtils.ts` + test
- `e2e_playwright/st_layouts_container_alignment.py` / `_test.py`: plain
  container, two stretch cards (dataframe + chart), fixed-height card.
- `e2e_playwright/st_dataframe_dimensions_test.py`: the stretch dataframe in a
  content-height stretch container goes from 144px (3 rows) to 177px (all 4
  rows). No snapshot covers it.
- Docstrings: `st.dataframe` / `st.data_editor` `height="stretch"` text, if it
  describes the collapse. Check `lib/streamlit/elements/arrow.py`,
  `widgets/data_editor.py`.

## Not in this PR

Map / pydeck / skeleton fallbacks (P0.3), compositions (P0.4), fragment
stretch (P1.1), new sizing modes, default height changes, B8.

## Browsers

Chromium (required); Firefox and WebKit for the touched E2E files as a check,
since the change only swaps a min-height value (no new flex rules).

## Verification

```bash
cd frontend && yarn test lib/src/components/widgets/DataFrame/hooks/useTableSizer.test.ts lib/src/components/widgets/DataFrame/dimensionUtils.test.ts && cd ..
make frontend-fast
make run-e2e-test st_layouts_container_alignment_test.py
make run-e2e-test st_dataframe_dimensions_test.py
make check
```

Split plan: not needed (expected ~200 lines).

## Outcome (PR #17662)

Measured after the change (Chromium; Firefox identical, WebKit 1px lower in
cards). `stDataFrame` height, card height in parentheses.

| Scenario | 1440px | 390px |
| --- | ---: | ---: |
| Root | 400 | 400 |
| Plain container | 400 | 400 |
| 2-row in plain container | 107 | 107 |
| Data editor in plain container | 400 | 400 |
| Dataframe card + stretch chart card | 408 (440 / 440) | 408 (440) |
| Dataframe card + 600px chart card | 600 (632) | 408 (440) |
| `height=300` card with title | 226 | 226 |
| `height=340` horizontal row | 276 | 276 |

Decision made during implementation: the grid applies `minHeight` inside the
1px resizable border, so a fallback minimum of `initialHeight` rendered at
402px in the "100%" state (and 400px in the pixel state the fullscreen effect
sets on mount). The fallback subtracts `2 * tableBorderWidth`, so both states
render at exactly the default height and the root case stays pixel-identical.
The 8px gap between `stFullScreenFrame` and `stDataFrame` comes from the
container's `inline-block` display and is unchanged from `develop`.

Diff: 10 files, +194 / -72.
