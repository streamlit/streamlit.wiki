# Validation and decisions for #17396

Follow-ups from [the #17392 follow-up list](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/17392/follow-ups.md): items 1, 2, 3, 5, 9, 10 (checked only), and 12. Item 4 (toolbar clipping) is left for a separate PR because it changes toolbar placement for every element that has one. Items 6, 7, 8, and 11 need design, spec, or release-note work.

## Measurements: develop vs this branch

Measured with Playwright against `make debug` in Chromium, Firefox, and WebKit. All three browsers report the same values after the change.

| Scenario | develop | Branch |
| --- | --- | --- |
| Stretch form, 5 inputs, in a 250px container | 218px box, inputs cross the border | 492px, wraps its inputs, parent scrolls |
| Stretch bordered card, 12 lines, in a 250px row | 218px, lines cross the border | 515px, wraps its lines |
| Stretch card that fits a 250px container | 218px | 218px (unchanged) |
| Stretch card with a stretch chart in a 300px container | card 268px, chart 236px | unchanged |
| Title plus stretch chart in a 300px bordered container | fits | fits (chart 206px) |
| Stretch KPI cards (metric plus stretch chart) in a 300px row | cards 268px | unchanged (charts 144px) |
| Same KPI cards in a content-height row | charts 0px (Chromium, Firefox), 40px (WebKit) | charts 350px |
| Stretch line chart at the top level / alone in a row | 0px | 350px |
| Stretch line chart next to a button | 40px | 350px |
| Stretch chart next to a tall card, then the card shrinks | row stuck at 432px | row returns to 350px |
| Stretch Plotly chart next to a button | 40px | 450px |
| Content-width stretch line chart (row, top level, fixed parent) | 0x0 | 400x350, 400x350, 400x218 |
| `st.line_chart(width="content", height=200)` | 0x0 | 400x200 |
| Stretch graphviz next to a button | 16px wide | natural size (124x251) |
| Stretch graphviz at the top level | 0px | natural size |
| Text area in a `vertical_alignment="distribute"` row | 349px box around a 92px textarea | field hugs the textarea |
| Stretch tabs in a 300px container | capped, scroll inside the panel | unchanged |

## E2E comparison

Generated darwin baselines on `develop` for ~20 layout-related E2E files (~370 tests, Chromium), then re-ran them on the branch build. The only snapshot difference was a map in `st_layouts_container_various_elements` whose tiles had not finished loading in the baseline. The new assertions in `st_layouts_container_alignment_test.py` fail on `develop` and pass on the branch.

## Decisions

- **Stretch chart fallback height.** The chart docstrings say stretch height is "the height of its content or the height of the parent container, whichever is larger". For a chart, the content height is its default height. So a stretch chart next to a short sibling uses its default height (making the row taller), and it still matches taller siblings.
- **No fallback in a container with a definite height.** In a pixel-height container, or a stretch container that fills one, a fallback height would keep the chart from shrinking to fit its siblings (a title plus a stretch chart would make a fixed-height card scroll), and it would grow stretch containers that size to their content. `FlexContext.hasDefiniteHeight` tracks this. In those containers, a stretch chart with overflowing siblings collapses to 0px, as it does in Firefox and WebKit on develop.
- **Size containment for charts.** `contain: size` with `contain-intrinsic-height` keeps the rendered chart from feeding back into its parent's height (the shrink-back bug), and provides the fallback height. Vega's container switches from `inline-block` to `block`, because an inline-block still exposes the chart's baseline to the surrounding line box.
- **Content-width Vega charts.** Containment drops the content width too, so a single-view content-width chart uses its spec width (or the default chart width) as `contain-intrinsic-width`. With Streamlit's `fit` autosizing, that is exactly how wide the chart renders. Facet, repeat, and concat charts keep their previous sizing.
- **Flex basis instead of `min-height: min-content`.** The prototype in the follow-up list used `min-height: min-content`, but Firefox and WebKit treat it as `auto` in the block axis. In a vertical parent, stretch blocks use `height: auto; flex: 0 1 100%` instead. Without a percentage height, a flex item's automatic minimum size is its content height, and its flexed size still counts as definite for nested stretch children.
- **Text area in `distribute` rows.** Letting the textarea grow with the row was rejected, because auto-expand measures `scrollHeight` and would lock the row at its stretched height. The text area container only fills its element container for stretch height.
- **Item 10.** `horizontal_alignment="distribute"` in vertical containers only differs from `"left"` for content-width images, whose invisible hover frame gets wider. The image itself stays at the left edge, so the docstring is accurate.
