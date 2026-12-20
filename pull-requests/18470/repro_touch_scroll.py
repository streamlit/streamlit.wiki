"""Check Vega tooltips during touch scrolls in mobile Chromium (PR #18470).

Runs real touch input through the Chrome DevTools Protocol against a running
`repro_app.py` and prints whether the shared Vega tooltip is still visible:

- swipe_from_chart: a scroll swipe that starts on the chart. Before the fix
  the tooltip stays visible; after it, the tooltip is hidden.
- press_then_lift: a short press with a tiny finger movement. The tooltip
  stays visible after the finger lifts, both before and after the fix.
- press_then_scroll_elsewhere: a scroll swipe that starts outside the chart
  after that press. After the fix the tooltip is hidden.

Usage (from the streamlit repo root, app running on <url>):
    uv run python repro_touch_scroll.py <url> [stMetricChart|stVegaLiteChart]
"""

import json
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

URL = sys.argv[1]
CHART_TEST_ID = sys.argv[2] if len(sys.argv) > 2 else "stMetricChart"
OUT_DIR = Path(__file__).parent

TOOLTIP_STATE = """
() => {
  const el = document.getElementById("vg-tooltip-element")
  if (!el) return {exists: false}
  const r = el.getBoundingClientRect()
  return {
    exists: true,
    visible: el.classList.contains("visible"),
    top: Math.round(r.top),
    text: el.textContent,
  }
}
"""

SCROLL_OFFSET = """
() => {
  const main = document.querySelector('[data-testid="stMain"]')
  return Math.round((main ? main.scrollTop : 0) + window.scrollY)
}
"""


def touch(cdp, kind: str, x: float = 0, y: float = 0) -> None:
    points = [] if kind == "touchEnd" else [{"x": x, "y": y}]
    cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})


def swipe(page: Page, cdp, x: float, y0: float, y1: float) -> None:
    touch(cdp, "touchStart", x, y0)
    for i in range(1, 11):
        touch(cdp, "touchMove", x, y0 + (y1 - y0) * i / 10)
        page.wait_for_timeout(16)
    touch(cdp, "touchEnd")
    page.wait_for_timeout(500)


def chart_center(page: Page, x_ratio: float) -> tuple[float, float]:
    chart = page.get_by_test_id(CHART_TEST_ID).first
    chart.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    box = chart.bounding_box()
    return box["x"] + box["width"] * x_ratio, box["y"] + box["height"] * 0.5


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(**p.devices["Pixel 7"])
        page = context.new_page()
        page.goto(URL)
        page.get_by_test_id(CHART_TEST_ID).first.locator("svg").wait_for()
        cdp = context.new_cdp_session(page)
        height = page.viewport_size["height"]
        results: dict = {}

        x, y = chart_center(page, 0.3)
        before = page.evaluate(SCROLL_OFFSET)
        swipe(page, cdp, x, y, y - 200)
        results["swipe_from_chart"] = {
            "scrolled_by": page.evaluate(SCROLL_OFFSET) - before,
            "tooltip": page.evaluate(TOOLTIP_STATE),
        }
        page.screenshot(path=OUT_DIR / f"{CHART_TEST_ID}-swipe-from-chart.png")

        x, y = chart_center(page, 0.6)
        touch(cdp, "touchStart", x, y)
        touch(cdp, "touchMove", x + 2, y)
        touch(cdp, "touchEnd")
        page.wait_for_timeout(400)
        results["press_then_lift"] = {"tooltip": page.evaluate(TOOLTIP_STATE)}

        before = page.evaluate(SCROLL_OFFSET)
        swipe(page, cdp, 20, height * 0.9, height * 0.5)
        results["press_then_scroll_elsewhere"] = {
            "scrolled_by": page.evaluate(SCROLL_OFFSET) - before,
            "tooltip": page.evaluate(TOOLTIP_STATE),
        }

        print(json.dumps(results, indent=2))
        browser.close()


main()
