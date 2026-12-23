# Layout queue P0.3: stretch map, pydeck, and skeleton fallbacks

- **Queue row:** P0.3, Wave 0. Findings **B3** and **B4**. Est. LOC < 250.
- **Wiki:** https://github.com/streamlit/streamlit/wiki/2026-10-13-layouting-optimization
- **Branch:** `fix/layout-p0-3-map-skeleton-stretch-fallback`

## Before heights and expected after heights

Repro: `work-tmp/layout-P0.3-repro.py`, `layout="wide"`, production bundle of
`62c9ca8174`, Chromium. Heights are the element itself.

| Scenario | 1440px before | 390px before | Expected after |
| --- | ---: | ---: | --- |
| Root `st.map(height="stretch")` | 100 | 100 | 500 |
| Map / pydeck in a plain `st.container()` | 100 | 100 | 500 |
| Map card next to a stretch dataframe card | 400 | 100 | 500 (dataframe grows to match at 1440px) |
| Map in a horizontal row next to a button | 100 | 100 | 500 |
| Map and skeleton in an `st.grid` content row | 100 / 100 | 100 / 0 | 500 / 500, mobile 500 / 40 |
| Root `st.skeleton(height="stretch")` | 0 | 0 | 40 |
| Skeleton in a plain `st.container()` | 0 | 0 | 40 |
| Two stretch cards with only a skeleton | 0 | 0 | 40 |
| Skeleton in a row next to a caption | 22 | 22 | 40 |
| Skeleton card next to a stretch chart card | 308 | 0 | 308, mobile 40 |

Must stay the same:

| Scenario | Before |
| --- | ---: |
| Map and skeleton next to a 765px card (1440px) | 765 / 765 |
| `st.container(height=300)` with a title | 206 / 206 |
| Cards in `st.container(height=340, horizontal=True)` | 276 / 276 |
| `st.tabs(height=320)` with a map | 264 |
| `st.grid(row_height=200)` | 200 / 200 |
| `st.container(height=80)` with a map | 100 (existing floor) |
| `st.container(height=30)` with a skeleton | 30 |
| `st.map()`, `st.map(height=50)` | 500 / 50 |
| `st.skeleton()`, `height=10`, `height=200` | 40 / 10 / 200 |

## Result

The after heights match the table in Chromium, Firefox, and WebKit, and every
row under "Must stay the same" is unchanged. On a 1200x400 screen, the
fullscreen map fits the frame (46px to 388px).

## Root cause (verified on origin/develop)

- **B3:** `StyledDeckGlChart` always uses `minHeight: 6.25rem` for a stretch
  height. Without a definite parent height, `height: 100%` resolves to `auto`,
  and the map itself is absolutely positioned, so the minimum is the height.
- **B4:** `ElementNodeRenderer` passes `fillContainerHeight` for a stretch
  height, so `Skeleton` uses `height: 100%` with no minimum. It has no content,
  so it resolves to 0px.

## Change

Reuse `hasStretchHeightFallback(useContext(FlexContext))`, like
`ArrowVegaLiteChart`, `PlotlyChart`, `EChartsChart`, and `DataFrame`. The
closest neighbor is `StyledEChartsChartRoot` (a `minHeight` on the root).

1. **Map / pydeck:** without a definite parent height, the minimum is
   `theme.sizes.defaultMapHeight` (31.25rem, 500px), which already exists and
   matches the Python default. Not in fullscreen: the fullscreen frame centers
   its content, so a 500px minimum would cut off the top on short screens.
2. **Skeleton:** keep `height: 100%` and add
   `minHeight: theme.sizes.minElementHeight`. The queue row says to use that
   height *instead of* `100%`, but this would stop the skeleton from growing to
   a taller sibling (308px and 765px above), which the stretch contract
   requires.

## Must not change

- Shrink-to-fit inside definite-height parents. The map keeps its 6.25rem
  minimum there; #18482 tracks a common minimum for all stretch elements.
- Growth to a taller sibling in a row, card, or grid cell.
- Pixel heights, `st.skeleton()`, and `with st.skeleton()` blocks. The loading
  block already has the 2.5rem minimum.

## Visible changes for existing apps

- A stretch map without a definite parent height is 500px instead of 100px.
  Shorter stretch siblings in its row grow to match.
- A stretch skeleton that rendered at 0px now takes up 40px.

## Files

- `frontend/lib/src/components/elements/DeckGlJsonChart/{DeckGlJsonChart.tsx,styled-components.ts,DeckGlJsonChart.test.tsx}`
- `frontend/lib/src/components/elements/Skeleton/{Skeleton.tsx,styled-components.ts,Skeleton.test.tsx}`
- `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx` (wiring)
- `lib/streamlit/elements/{map,deck_gl_json_chart,skeleton}.py` (docstrings)
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/layouts.md`
  (the `st.skeleton` height sentence)
- `e2e_playwright/st_layouts_container_alignment.py` / `_test.py` (geometry)
- `e2e_playwright/st_pydeck_chart.py` / `_test.py`: the snapshot of the
  root-level stretch map showed the old 100px. A height assertion replaces it,
  because the map now looks the same as in the `height_default` snapshot.

## Out of scope

P0.4 (compositions), P1.1 (fragments), new sizing modes, default chart heights,
B8, #18482 (stretch elements at 0px in full fixed-height containers).

## Browsers

Chromium, Firefox, and WebKit, because this changes `min-height` styles.

## Split

Not needed; the diff should stay under 250 lines.

## Verification

- `yarn test` for the DeckGlJsonChart, Skeleton, and ElementNodeRenderer tests
- `uv run pytest lib/tests/streamlit/elements/{map,deck_gl_json_chart,skeleton}_test.py`
- `make frontend-fast`, then the repro in three browsers
- `make run-e2e-test` for `st_layouts_container_alignment_test.py`,
  `st_pydeck_chart_test.py`, `st_skeleton_test.py`, and `st_map_test.py`
- `make check`
