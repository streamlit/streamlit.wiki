# Vega tooltips stuck during touch scroll: investigation notes

Notes for [#18470](https://github.com/streamlit/streamlit/pull/18470).

## Symptom

On a phone, the tooltip of an `st.metric` sparkline stays on screen at the same viewport position while the page scrolls, and it doesn't close. The same happens for Vega-Lite charts (`st.line_chart`, `st.altair_chart`, `st.vega_lite_chart`) and the dataframe column statistics histogram, because they all share one tooltip element, `#vg-tooltip-element`.

| Before: the "7" tooltip from the line sparkline is left over the bar sparkline after a swipe | After: hidden |
| --- | --- |
| ![before](before-swipe-tooltip-stuck.png) | ![after](after-swipe-tooltip-hidden.png) |

Direct links: [before](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/18470/before-swipe-tooltip-stuck.png), [after](https://issues.streamlit.app/agent_wiki_explorer?file=pull-requests/18470/after-swipe-tooltip-hidden.png).

## Root cause

- vega-scenegraph shows the tooltip on `pointermove` (`TooltipShowEvent`) but hides it only on `mouseout` (`TooltipHideEvent`). The SVG renderer, which Streamlit uses for these charts, listens for exactly these two events.
- vega/vega#3909 changed the hide event back to `mouseout` on purpose. With `pointerout`, a tapped tooltip disappeared as soon as the finger lifted (vega/vega#3893, still open).
- When a touch turns into a scroll, the browser fires `pointercancel`, `pointerout`, and `pointerleave`, but no mouse events. So nothing hides the tooltip, and its `position: fixed` keeps it frozen in the viewport.
- The canvas renderer treats `pointerout` as `mouseout`, so canvas charts (more than 2,000 marks) already hide correctly.

Event sequence recorded on the sparkline for a swipe that starts on it (mobile Chromium):

```
pointerdown(touch), touchstart, pointermove(touch), pointercancel(touch),
pointerout(touch), pointerleave(touch), touchend
```

## Fix and design choice

`useHideVegaTooltipOnTouchScroll` removes the `visible` class from `#vg-tooltip-element` on any `pointercancel` in the document (capture phase).

- **`pointercancel` instead of `scroll`:** `pointercancel` fires at the start of every touch scroll or pinch zoom, whether it starts on the chart or anywhere else. It doesn't fire for wheel or programmatic scrolls. A `scroll` listener would also hide the tooltip on desktop, where post-scroll hover updates already handle it. It would also make e2e tests flaky: they hover a chart right after `scroll_into_view_if_needed()`, and the queued scroll event can arrive after the hover's `pointermove`.
- **Tap-to-read is kept:** a press and lift on a chart still shows the value and leaves it open, as upstream intends. Tapping elsewhere still hides it through the compatibility `mouseout`.

## Reproduce

1. Run the app: `uv run streamlit run repro_app.py`.
2. Run `uv run python repro_touch_scroll.py http://localhost:8501/` for the sparkline, or add `stVegaLiteChart` as a second argument for `st.line_chart`.

The script uses Playwright's Pixel 7 emulation in Chromium and sends real touch swipes through the Chrome DevTools Protocol. Before the fix, `swipe_from_chart.tooltip.visible` is `true` after the page scrolled about 270 px; after the fix it is `false`.

Playwright's iPhone emulation runs desktop WebKit, which updates hover after a scroll, so its results don't match a real iPhone. The fix wasn't checked on a physical device.
