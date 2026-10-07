# Implementation plan: pydeck tooltip offset (issue #17309)

Phase 2 only. Do not implement in this phase. A later phase creates `fix/pydeck-tooltip-offset` (or similar) from current `develop`. Do not downgrade deck.gl.

Issue: https://github.com/streamlit/streamlit/issues/17309

## Bug summary and reproduction notes

`st.pydeck_chart` tooltips render one chart-height above the cursor on current `develop` (and Streamlit 1.65.0). The tooltip node is in the DOM and contains the right text, but it is shifted up by the chart height and clipped by the map container.

Phase 1 reproduction (`make debug work-tmp/debug/pydeck_tooltip_repro.py`, http://localhost:3001), default chart height 500px (`theme.sizes.defaultMapHeight` is `31.25rem`):

- Tooltip text `"Test point"` is in the DOM.
- Tooltip `top` is about `y = -113`. Vertical delta versus the cursor is `dy = -500.6px` (the chart height). `dx = 0`.
- `.deck-widgets-root` is `position: static`, height 0, sitting 500px below the canvas.
- Tooltip inline transform is `translate(352px, -250.6px)`: local x matches the pick point; local y is the pick point minus the chart height.
- `StyledMapContainer` is `overflow: hidden`, so the shifted tooltip is also clipped and is not visible on the chart.

That debug script is not in this workspace (it lived under gitignored `work-tmp/debug/`). Recreate it in Phase 3 if it is gone; the e2e chart below is the same scenario.

## Root cause

`@deck.gl/react@9.4.0` (`modules/react/src/deckgl.ts` on tag `v9.4.0`) renders:

```text
#deckgl-wrapper          position:absolute; left:0; top:0; width:100%; height:100%
  .deck-events-root      style width/height 100% (canvas + Mapbox children)
  .deck-widgets-root     class only, no style
```

`extract-styles.ts` puts `position: absolute` on `#deckgl-wrapper`. `.deck-widgets-root` is an unstyled sibling after the full-height events root, so it lays out at the bottom of the chart with height 0.

`TooltipWidget.onHover` in `@deck.gl/core@9.4.0` (`modules/core/src/lib/tooltip-widget.ts`) does:

```ts
const canvasBounds = this.widgetManager?.getCanvasBounds(info.viewport)
const x = info.x + (canvasBounds?.x || 0)
const y = info.y + (canvasBounds?.y || 0)
el.style.transform = `translate(${x}px, ${y}px)`
```

`WidgetManager.getCanvasBounds` (`modules/core/src/lib/widget-manager.ts`) subtracts `.deck-widgets-root`'s `getBoundingClientRect()` from the canvas position (`canvasContext.getPosition()` when a canvas context exists, otherwise the canvas rect). That subtraction is about `-chartHeight` in y.

The tooltip node (class `deck-tooltip`, `position: absolute; top: 0; left: 0`) is inside that root. The root is `position: static`, so the tooltip's containing block is `#deckgl-wrapper` at the top of the chart. Translating by `pickY - chartHeight` places the tooltip one chart-height above the cursor.

Streamlit already wraps `<DeckGL>` in a positioned box:

- `StyledDeckGlChart`: `position: relative` (`frontend/lib/src/components/elements/DeckGlJsonChart/styled-components.ts`)
- `StyledMapContainer`: `position: absolute; inset: 0; overflow: hidden` (same file)
- `<DeckGL>` is rendered only inside `StyledMapContainer` (`DeckGlJsonChart.tsx`). No `style`, `width`, or `height` is passed, so deck.gl's default wrapper styles apply.

`useDeckGl.tsx` `createTooltip` only interpolates `tooltip.text` / `tooltip.html`. It does not set coordinates. Leave it alone.

## Upstream regression assessment and why downgrading deck.gl is not the best fix

This is an upstream deck.gl regression, feasible to fix locally. Do not wait on a publish, and do not downgrade.

| | |
| --- | --- |
| Worked | Streamlit 1.64.0, `@deck.gl/*` `^9.3.11`, lockfile `9.3.11`. Tooltip used `info.x` / `info.y` only. |
| Broken | Streamlit 1.65.0 and current `develop`. `frontend/lib/package.json` ranges are `^9.4.0`. `frontend/yarn.lock` resolves every `@deck.gl/*` package to `9.4.0`. There is no `@deck.gl` entry under the `resolutions` key in `frontend/package.json`; the pin is the lockfile. |
| Introduced by | Dependabot PR https://github.com/streamlit/streamlit/pull/16924 |
| Upstream bug | https://github.com/visgl/deck.gl/issues/10723 |
| Upstream fix | https://github.com/visgl/deck.gl/pull/10724, merged 2026-09-30, merge commit `c55cce0656a6ddb36fd0f489e5336c7e3b25b54b` |
| npm | Latest `@deck.gl/react` and `@deck.gl/core` are still `9.4.0`. `9.4.1` is not published. |
| Unrelated | https://github.com/streamlit/streamlit/pull/17086 |

Do not downgrade to 9.3.11. 9.4 has real fixes and features (including the canvas-relative widget positioning from deck.gl PR 10491, which is the change that started subtracting the widget-root rect). A partial pin of only `@deck.gl/core` or only `@deck.gl/react` breaks peer ranges: `@deck.gl/react@9.4.0` peers `@deck.gl/core` and `@deck.gl/widgets` at `~9.4.0`; `@deck.gl/widgets@9.4.0` peers `@deck.gl/core` at `~9.4.0`.

The local CSS below copies the part of #10724 that fixes Streamlit. It stays correct after 9.4.1 (see Risks).

### What to copy from PR 10724, and what to skip

#10724 changes `modules/react/src/deckgl.ts` in two ways:

1. Copy these properties onto `.deck-widgets-root`: `position: absolute; inset: 0; pointer-events: none`. Upstream sets them as inline styles so tooltips do not depend on the widget stylesheet. Streamlit should set the same three properties with Emotion on the descendant `.deck-widgets-root`.
2. Skip the new `.deck-root` wrapper (`position: relative; width: 100%; height: 100%`) and skip moving `containerRef` off `#deckgl-wrapper`. That node exists so canvas and widgets still share a box when the caller leaves the wrapper `position: static`, or when the wrapper has padding/border. Streamlit's `#deckgl-wrapper` is already `position: absolute` and fills `StyledMapContainer`. An absolutely positioned `.deck-widgets-root` uses that wrapper as its containing block, and `inset: 0` matches the canvas. Do not fork DeckGL's render tree and do not add a Streamlit-owned `.deck-root`.

Do not patch `TooltipWidget` math and do not add coordinate logic to `useDeckGl.tsx`.

## Relevant existing patterns

- Chart DOM: `DeckGlJsonChart.tsx` renders `<DeckGL getTooltip={createTooltip}>` inside `StyledMapContainer`, which is inside `StyledDeckGlChart` (`data-testid="stDeckGlJsonChart"`, class `stDeckGlJsonChart`).
- Mapbox zoom controls are React children of `<DeckGL>` (`StyledNavigationControlContainer`, test id `stDeckGlJsonChartZoomButton`). They live in `.deck-events-root`, not in `.deck-widgets-root`.
- `styled-components.ts` already uses Emotion object styles and `inset: 0`. A single descendant selector is justified here because the node is created by deck.gl. Do not use `data-testid` as a CSS selector. Do not set `!important`.
- Tooltip DOM from deck.gl: class `deck-tooltip`, `placement: 'fill'`, inline `position: absolute; top: 0; left: 0; pointer-events: none; display: none` until hover, then `display: block` and `transform: translate(xpx, ypx)`. The visible origin is the top-left of `.deck-tooltip`, which is the pick point.
- E2E: `e2e_playwright/st_pydeck_chart.py` is a selectbox of `*_subtest` functions. `st_pydeck_chart_test.py` `select_subtest()` picks one. Clicks go through `#view-default-view` with `force=True` (`e2e_playwright/shared/pydeck_utils.py` `get_click_handling_div` / `click_point`) because another div intercepts events in CI. Bounding-box waits exist in `e2e_playwright/help_tooltip_test.py` via `wait_until` and `locator.bounding_box()`. Pydeck snapshots are Chromium-only and flaky; do not add a snapshot for this bug.
- `DeckGlJsonChart.test.tsx` mocks `@deck.gl/react` `DeckGL` as a `div` (`data-testid="mockDeckGL"`) because jsdom has no WebGL. The mock does not render `.deck-widgets-root`.
- Public API: `lib/streamlit/elements/deck_gl_json_chart.py` documents that custom deck widgets and multi-view layouts are not supported. The built-in tooltip still comes from deck.gl's default `TooltipWidget`. Default chart height is 500.

## Files to create or modify

Modify:

- `frontend/lib/src/components/elements/DeckGlJsonChart/styled-components.ts`
- `e2e_playwright/st_pydeck_chart.py`
- `e2e_playwright/st_pydeck_chart_test.py`

Do not modify:

- `useDeckGl.tsx`, `DeckGlJsonChart.tsx` (no coordinate logic, no extra DOM wrapper)
- `frontend/lib/package.json`, `frontend/yarn.lock`, or any `@deck.gl` version
- `lib/`, `proto/`
- `DeckGlJsonChart.test.tsx` (see unit-test decision below)

No new files except the debug repro under `work-tmp/debug/` if Phase 1's script is missing.

## Implementation steps

1. In `StyledMapContainer` in `styled-components.ts`, add one descendant rule. Keep `position: "absolute"`, `inset: 0`, `borderRadius`, and `overflow: "hidden"` as they are.

```ts
// Deck positions tooltips by subtracting this root's box from the canvas.
// The root must cover the map, or that subtraction shifts the tooltip by
// the chart height. pointer-events stays none so the overlay does not take
// pans and picks; deck controls that need clicks set pointer-events on
// their own elements.
".deck-widgets-root": {
  position: "absolute",
  inset: 0,
  pointerEvents: "none",
},
```

The comment describes why the overlay exists. Do not mention the 9.4 regression, PR numbers, or "previously".

2. Do not add `.deck-root`. Do not change `overflow: "hidden"`. Edge tooltips can still be clipped by the chart box; that is separate from the one-height offset.

3. Add `tooltip_position_subtest` to `e2e_playwright/st_pydeck_chart.py` (it is picked up automatically by the `*_subtest` selectbox). One pickable point at the view center, no basemap (avoids tile load), explicit height so the pre-fix delta is obviously the chart height:

```python
def tooltip_position_subtest():
    st.pydeck_chart(
        pdk.Deck(
            map_provider=None,
            tooltip={"text": "Test point"},
            initial_view_state=pdk.ViewState(
                latitude=37.76,
                longitude=-122.4,
                zoom=12,
                pitch=0,
                bearing=0,
            ),
            layers=[
                pdk.Layer(
                    "ScatterplotLayer",
                    data=pd.DataFrame({"lat": [37.76], "lon": [-122.4]}),
                    get_position="[lon, lat]",
                    get_fill_color=[200, 30, 0, 220],
                    get_radius=40,
                    radius_min_pixels=40,
                    pickable=True,
                ),
            ],
        ),
        height=500,
    )
```

`radius_min_pixels=40` and `pitch=0` make the view-center pixel hit the point.

4. Add one test to `e2e_playwright/st_pydeck_chart_test.py` (not a new test module). Use `select_subtest`, then hover `#view-default-view` inside that chart the same way clicks are targeted (`force=True`). Do not snapshot.

Assertion that fails before the fix and passes after (pre-fix `dy` is about `-500`):

- Before hover, `.deck-tooltip` is not visible (`display` is `none`).
- Hover the center of `#view-default-view`.
- `.deck-tooltip` becomes visible and its text is `Test point`.
- Read `getBoundingClientRect()` for the view and for `.deck-tooltip` (Playwright `bounding_box()`, or one `evaluate` if the tooltip is still clipped). Let `(cursor_x, cursor_y)` be the view box origin plus the hover position.
- Pass when `abs(tooltip.left - cursor_x) < 16` and `abs(tooltip.top - cursor_y) < 16`.
- That fails on current `develop`, where `dy` is approximately `-view_height` (500px) and `dx` is about 0. Also assert `abs(dy + view_height) > view_height / 2` is **not** the passing condition; the passing condition is the 16px window. The half-height check can be a comment in the test so a future reader sees the pre-fix failure mode. Do not accept a tooltip that merely intersects the chart.
- Companion check in the same test: `document.elementFromPoint` near a corner of the view (inset about 20px, away from the 40px point) is not `.deck-widgets-root`. That catches an overlay that steals pans and picks. Mapbox zoom is not on this chart (`map_provider=None`).

`select_subtest` already waits for attach plus 10s. Keep that. Scope locators to the chart from `select_subtest`, not the whole page.

5. Verify manually: `make frontend-fast` is required before e2e because frontend logic changed. Then:

```bash
make run-e2e-test e2e_playwright/st_pydeck_chart_test.py::test_pydeck_tooltip_tracks_cursor
```

(use the real test function name). Recreate `work-tmp/debug/pydeck_tooltip_repro.py` if needed and rerun `make debug work-tmp/debug/pydeck_tooltip_repro.py`. Hover the point and confirm in the page: tooltip text at the cursor, `dy` within a few pixels of 0 rather than `-500`, `.deck-widgets-root` computed `position` is `absolute` and its box matches the canvas (not height 0 at the bottom).

## Test strategy

### Unit

Skip a frontend unit test.

`DeckGlJsonChart.test.tsx` replaces `DeckGL` with a mock that never mounts `.deck-widgets-root` or a canvas. jsdom cannot run WebGL picking, so it cannot produce the one-chart-height hover offset. A `toHaveStyle` check on a hand-inserted `.deck-widgets-root` only restates the CSS and still passes if deck.gl renames the node or the coordinate math stays wrong. There is no Python behavior to test. `createTooltip` already has unit coverage in `useDeckGl.test.tsx` and is not part of this bug.

### E2E

One scenario in the existing pydeck chart test, as specified above. It is the repro: pickable point, tooltip text, hover at the known point, origin within 16px of the cursor. The pre-fix failure is `dy ≈ -chart height` with `dx ≈ 0`.

Do not add fullscreen or `height=250` as extra e2e cases. Those are QA. Do not add a screenshot.

### Manual verification

Rerun the debug repro after `make frontend-fast` (or `make debug`, which serves the Vite app). Confirm the tooltip sits on the cursor for the 500px chart.

## Whether Phase 4 QA is warranted

YES. Tooltip placement is user-visible.

QA cases beyond the e2e:

- Default height (500) and a non-default pixel height (for example `height=250` or the existing height-parameter charts). The bad offset scales with the chart height, so both must sit on the cursor.
- `height="stretch"` inside a tall container.
- Fullscreen (`ElementFullscreenContext` / the chart toolbar). The same overlay has to track the expanded box.
- Pan and hover still pick. Mapbox zoom in/out still clicks on a chart that shows the basemap (`StyledNavigationControlContainer` is in `.deck-events-root`).
- Tooltip hides when the pointer leaves the point.
- A point near the corner may still be clipped by `overflow: hidden` and `border-radius`. That is acceptable. Do not "fix" it by setting overflow visible.

## Risks

**Idempotency with deck.gl 9.4.1.** When #10724 ships, `.deck-widgets-root` gets the same three properties as inline styles, and a `.deck-root` (`position: relative; width: 100%; height: 100%`) wraps the canvas and the widget root. Inline styles beat the Emotion class, and the values match, so the computed overlay does not change and the tooltip is not shifted twice. `getCanvasBounds` still subtracts the widget-root rect from the canvas; both boxes then coincide, so the offset stays ~0. Do not use `!important`, which could fight a later inline override. After 9.4.1 is published and locked, this rule can be deleted as redundant; until then it is the fix. Re-check once, when bumping deck.gl, that hover `dy` is still ~0.

**pointer-events.** `pointer-events: none` on the root is required. Without it, the overlay covers the canvas and steals hover, pick, and pan. `pointer-events` is inherited, but descendants that set `pointer-events: auto` (or `all`) still receive hits. The tooltip's own inline style is already `pointer-events: none`. `@deck.gl/widgets` `stylesheet.css` sets `pointer-events: auto` on widget buttons, the geocoder, popup markers, and splitter handles, and `pointer-events: all` on the timeline and range. Streamlit does not support those widgets in the public `st.pydeck_chart` API, and it does not import that stylesheet. Mapbox zoom buttons are outside `.deck-widgets-root` and must keep working because hits pass through the overlay.

**Other deck widgets, not only tooltips.** `WidgetManager` also positions corner and fill containers from the same root and the same `getCanvasBounds` offset. Covering the root with `inset: 0` gives that root a non-zero `clientWidth` / `clientHeight`, which fill containers use. Leaving the root at height 0 would keep those containers collapsed. The CSS is the same rule upstream applies for every widget, not a tooltip-only translate hack.

**Clipping.** `overflow: hidden` on `StyledMapContainer` stays. It clips a tooltip that extends past the chart edge. It is what hid the broken tooltip entirely. Do not remove it as part of this fix.
